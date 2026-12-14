"""넷플릭스 Top 10 잔류 예측 대시보드.

실행: streamlit run app/app.py
"""
import sys
from pathlib import Path

import joblib
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.store import StoreError, StoreNotConfigured, fetch_scores  # noqa: E402

# 로컬(Windows)은 맑은 고딕, 배포 서버(Linux)는 packages.txt로 설치한 나눔고딕을 쓴다.
_available = {f.name for f in fm.fontManager.ttflist}
for _font in ("Malgun Gothic", "NanumGothic", "AppleGothic"):
    if _font in _available:
        plt.rcParams["font.family"] = _font
        break
plt.rcParams["axes.unicode_minus"] = False

CATEGORIES = ["Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)"]

BANDS = {
    "위험": ("🔴", "이탈 예상 — 프로모션 효율이 낮습니다. 자원을 신작·경계 구간으로 옮기세요."),
    "경계": ("🟡", "프로모션 집중 구간 — 홈 노출·SNS 프로모션 1순위 후보입니다."),
    "안정": ("🔵", "개입 불필요 — 자연 유지가 기대됩니다. 자원을 다른 작품에 쓰세요."),
}
BAND_COLORS = {"위험(<0.3)": "indianred", "경계(0.3~0.7)": "goldenrod", "안정(>0.7)": "steelblue"}


def band_of(prob):
    if prob < 0.3:
        return "위험"
    if prob < 0.7:
        return "경계"
    return "안정"


@st.cache_resource
def load_bundle():
    return joblib.load(ROOT / "models" / "stay_logistic.joblib")


@st.cache_data(ttl="5m")
def load_weekly_scores():
    try:
        url = st.secrets.get("SUPABASE_URL")
        key = st.secrets.get("SUPABASE_ANON_KEY")
    except Exception:
        url, key = None, None
    return fetch_scores(url, key)


@st.cache_data
def load_data():
    df = pd.read_csv(ROOT / "data" / "processed" / "top10_global_labeled.csv")
    df["week"] = pd.to_datetime(df["week"])
    df["log_views"] = np.log1p(df["weekly_views"])
    return df


@st.cache_data
def validation_with_prob():
    bundle = load_bundle()
    model, scaler = bundle["model"], bundle["scaler"]
    num_cols, dummy_cols = bundle["num_cols"], bundle["dummy_cols"]

    df = load_data()
    Xn = scaler.transform(df[num_cols])
    dum = pd.get_dummies(df["category"], drop_first=True).reindex(
        columns=dummy_cols, fill_value=0)
    df["prob"] = model.predict_proba(np.hstack([Xn, dum.to_numpy()]))[:, 1]

    valid = df[df["week"] > bundle["train_end"]].copy()
    bands = pd.cut(valid["prob"], bins=[0, 0.3, 0.7, 1.0],
                   labels=["위험(<0.3)", "경계(0.3~0.7)", "안정(>0.7)"])
    table = valid.groupby(bands, observed=True)["stay"].agg(["count", "mean"])
    table["share"] = table["count"] / len(valid)
    return df, table


def predict_prob(rank, views, n_countries, category):
    bundle = load_bundle()
    model, scaler = bundle["model"], bundle["scaler"]
    num_cols, dummy_cols = bundle["num_cols"], bundle["dummy_cols"]

    row = pd.DataFrame([{"weekly_rank": rank, "log_views": np.log1p(views),
                         "n_countries": n_countries, "category": category}])
    Xn = scaler.transform(row[num_cols])
    dum = pd.get_dummies(row["category"], drop_first=True).reindex(
        columns=dummy_cols, fill_value=0)
    return float(model.predict_proba(np.hstack([Xn, dum.to_numpy()]))[:, 1][0])


def render_prediction_tab():
    st.subheader("1. 작품 조건 입력")
    col1, col2, col3 = st.columns(3)
    with col1:
        category = st.selectbox("카테고리", CATEGORIES)
        rank = st.slider("이번 주 순위", 1, 10, 5)
    with col2:
        views = st.number_input("주간 조회수 (회)", min_value=100_000, max_value=100_000_000,
                                value=5_000_000, step=500_000, format="%d")
        st.caption(f"약 {views / 10_000:.0f}만 회")
    with col3:
        n_countries = st.slider("Top 10에 든 국가 수", 0, 94, 30)

    prob = predict_prob(rank, views, n_countries, category)
    band = band_of(prob)
    dot, action = BANDS[band]

    st.subheader("2. 예측 결과")
    c1, c2 = st.columns(2)
    c1.metric("잔류 확률", f"{prob:.1%}")
    c2.metric("구간", f"{dot} {band}")
    if band == "안정":
        st.success(action)
    elif band == "경계":
        st.warning(action)
    else:
        st.error(action)

    st.subheader("3. 검증 기간(2026) 구간별 실제 잔류율")
    df, table = validation_with_prob()
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.bar(table.index, table["mean"], color=[BAND_COLORS[i] for i in table.index])
    for i, (v, n) in enumerate(zip(table["mean"], table["count"])):
        ax.text(i, v + 0.02, f"{v:.1%}\n({n:,}행)", ha="center", fontsize=8)
    ax.set_ylim(0, 1)
    ax.set_ylabel("실제 잔류율")
    ax.set_title("확률 구간별 실제 잔류율")
    plt.tight_layout()
    st.pyplot(fig, alt="검증 2026에서 위험 구간은 23%, 경계 41%, 안정 89%가 실제로 잔류했다")
    plt.close(fig)

    with st.expander("순위별 잔류율 (전체 기간) 보기"):
        rate = df.groupby("weekly_rank")["stay"].mean()
        fig2, ax2 = plt.subplots(figsize=(6, 3))
        ax2.plot(rate.index, rate.values, marker="o")
        ax2.set_xticks(range(1, 11))
        ax2.set_xlabel("이번 주 순위")
        ax2.set_ylabel("잔류율")
        ax2.set_ylim(0, 1)
        for x, y in zip(rate.index, rate.values):
            ax2.text(x, y + 0.03, f"{y:.0%}", ha="center", fontsize=7)
        plt.tight_layout()
        st.pyplot(fig2, alt="1위 잔류율은 약 98%이고 10위로 갈수록 20%까지 내려간다")
        plt.close(fig2)

    st.divider()
    st.caption("데이터: Netflix Top 10 (2026-12-14 다운로드) · 모델: `models/stay_logistic.joblib` · "
               "예측은 카테고리 평균 패턴 기준이라 팬덤형 작품은 과소평가될 수 있습니다(4.0 KPop 사례).")


def render_weekly_tab():
    st.subheader("주간 배치 채점 결과")
    st.caption("`python -m src.score_latest`가 Supabase에 올린 주차별 채점 결과입니다.")

    try:
        df = load_weekly_scores()
    except StoreNotConfigured:
        st.info("Supabase 읽기 키가 없습니다. `.streamlit/secrets.toml`에 `SUPABASE_ANON_KEY`를 "
                "넣으면 이 탭에 주간 결과가 표시됩니다.")
        return
    except StoreError as exc:
        st.error(f"Supabase 조회에 실패했습니다: {exc}")
        return

    if df.empty:
        st.info("업로드된 주간 채점 결과가 없습니다. "
                "`python -m src.score_latest`를 실행해 첫 주를 올려 보세요.")
        return

    weeks = sorted(df["week"].dt.date.unique(), reverse=True)
    picked = st.selectbox("주차", weeks, format_func=lambda d: d.strftime("%Y-%m-%d"),
                          key="weekly_week")
    cur = df[df["week"].dt.date == picked].copy()
    counts = cur["band"].value_counts()

    with st.container(horizontal=True):
        st.metric("작품 수", f"{len(cur)}개", border=True)
        st.metric("🔴 위험", f"{counts.get('위험', 0)}개", border=True)
        st.metric("🟡 경계", f"{counts.get('경계', 0)}개", border=True)
        st.metric("🔵 안정", f"{counts.get('안정', 0)}개", border=True)

    st.caption(f"모델 `{cur['model_version'].iloc[0]}` · 이 확률은 개입 없는 자연 잔류 확률입니다.")

    table = cur[["category", "weekly_rank", "show_title", "season_title",
                 "n_countries", "weekly_views", "prob", "band"]].copy()
    table["season_title"] = table["season_title"].replace("", "-")
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "category": st.column_config.TextColumn("카테고리"),
            "weekly_rank": st.column_config.NumberColumn("순위", format="%d"),
            "show_title": st.column_config.TextColumn("작품"),
            "season_title": st.column_config.TextColumn("시즌"),
            "n_countries": st.column_config.NumberColumn("국가 수", format="%d"),
            "weekly_views": st.column_config.NumberColumn("주간 조회수", format="localized"),
            "prob": st.column_config.ProgressColumn(
                "잔류 확률", min_value=0.0, max_value=1.0, format="percent"),
            "band": st.column_config.TextColumn("구간"),
        },
        alt=f"{picked} 주 작품별 잔류 확률과 위험·경계·안정 구간",
    )

    csv = cur.drop(columns=["model_version"]).to_csv(index=False)
    st.download_button(
        "CSV 내려받기",
        data=csv.encode("utf-8-sig"),
        file_name=f"stay_scores_{picked}.csv",
        mime="text/csv",
        icon=":material/download:",
    )


st.set_page_config(page_title="넷플릭스 Top 10 잔류 예측", page_icon="🎬", layout="centered")

st.title("🎬 넷플릭스 Top 10 잔류 예측")
st.caption("이번 주 글로벌 Top 10 작품이 다음 주에도 같은 카테고리 Top 10에 남을 확률 "
           "(로지스틱 회귀, 검증 AUC 0.834)")

tab_pred, tab_weekly = st.tabs(
    ["🎬 잔류 예측", "📊 주간 채점"],
    key="main_tabs",
    on_change="rerun",
)
if tab_pred.open:
    render_prediction_tab()
if tab_weekly.open:
    render_weekly_tab()
