"""넷플릭스 Top 10 잔류 예측 대시보드.

실행: streamlit run app/app.py
"""
import json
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

st.set_page_config(
    page_title="넷플릭스 Top 10 잔류 예측",
    page_icon=":material/movie:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 로컬(Windows)은 맑은 고딕, 배포 서버(Linux)는 packages.txt로 설치한 나눔고딕을 쓴다.
_available = {f.name for f in fm.fontManager.ttflist}
for _font in ("Malgun Gothic", "NanumGothic", "AppleGothic"):
    if _font in _available:
        plt.rcParams["font.family"] = _font
        break
plt.rcParams.update({
    "axes.unicode_minus": False,
    "figure.facecolor": "#181818",
    "axes.facecolor": "#181818",
    "savefig.facecolor": "#181818",
    "text.color": "#FFFFFF",
    "axes.labelcolor": "#B3B3B3",
    "xtick.color": "#B3B3B3",
    "ytick.color": "#B3B3B3",
})

CATEGORIES = ["Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)"]
CATEGORY_LABELS = {
    "Films (English)": "영화(영어)",
    "Films (Non-English)": "영화(비영어)",
    "TV (English)": "드라마(영어)",
    "TV (Non-English)": "드라마(비영어)",
}

BANDS = {
    "위험": (":material/error:", "red", "이탈 예상 — 프로모션 효율이 낮습니다. 자원을 신작·경계 구간으로 옮기세요."),
    "경계": (":material/warning:", "orange", "프로모션 집중 구간 — 홈 노출·SNS 프로모션 1순위 후보입니다."),
    "안정": (":material/check_circle:", "green", "개입 불필요 — 자연 유지가 기대됩니다. 자원을 다른 작품에 쓰세요."),
}
BAND_COLORS = {"위험(<0.3)": "#E50914", "경계(0.3~0.7)": "#E87C03", "안정(>0.7)": "#46D369"}


def style_axes(fig, ax):
    """차트를 Netflix 다크 캔버스(#181818)에 맞춘다."""
    fig.patch.set_facecolor("#181818")
    ax.set_facecolor("#181818")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for name in ("left", "bottom"):
        ax.spines[name].set_color("#404040")
    ax.tick_params(colors="#B3B3B3", labelsize=9)
    ax.xaxis.label.set_color("#B3B3B3")
    ax.yaxis.label.set_color("#B3B3B3")
    ax.grid(axis="y", color="#2F2F2F", linewidth=0.8)
    ax.set_axisbelow(True)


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
def latest_scored_week() -> str:
    """data/processed에 있는 최신 채점 주(파일명 기준)."""
    weeks = [p.stem.removeprefix("stay_scores_")
             for p in (ROOT / "data" / "processed").glob("stay_scores_*.csv")]
    return max(weeks) if weeks else ""


@st.cache_data
def load_title_details() -> dict:
    """대시보드가 모아 둔 TMDB 상세(포스터 주소 포함)."""
    path = ROOT / "references" / "title_details.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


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


def parse_items(raw: str | None) -> list[dict]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    items = []
    for item in data:
        if not isinstance(item, dict):
            continue
        category = item.get("category")
        if category not in CATEGORIES:
            continue
        try:
            rank = int(item.get("rank", 5))
            countries = int(item.get("countries", 0))
            views = int(float(item.get("views", 0)))
        except (TypeError, ValueError):
            continue
        items.append({
            "title": str(item.get("title", "")),
            "category": category,
            "rank": max(1, min(10, rank)),
            "countries": max(0, min(94, countries)),
            "views": max(100_000, min(100_000_000, views)),
        })
    return items


def render_prediction_tab():
    qp = st.query_params
    items = parse_items(qp.get("items"))
    first = items[0] if items else {}
    title_details = load_title_details()

    def poster_of(title: str, category: str) -> str:
        return str((title_details.get(f"{title}||{category}") or {}).get("poster") or "")

    def qp_int(name: str, default: int, lo: int, hi: int) -> int:
        try:
            value = int(float(qp.get(name, default)))
        except (TypeError, ValueError):
            value = default
        return max(lo, min(hi, value))

    category_default = qp.get("category") or first.get("category", CATEGORIES[0])
    if category_default not in CATEGORIES:
        category_default = CATEGORIES[0]
    picked_title = qp.get("title") or first.get("title", "")
    rank_default = qp_int("rank", int(first.get("rank", 5)), 1, 10)
    countries_default = qp_int("countries", int(first.get("countries", 30)), 0, 94)
    views_default = qp_int("views", int(first.get("views", 5_000_000)), 100_000, 100_000_000)

    def apply_values(source: dict) -> None:
        """계산기 위젯 값을 링크·선택 작품에 맞춘다(위젯 생성 전에 호출)."""
        st.session_state["category"] = source.get("category", CATEGORIES[0])
        st.session_state["rank"] = int(source.get("rank", 5))
        st.session_state["n_countries"] = int(source.get("countries", 30))
        st.session_state["views"] = int(source.get("views", 5_000_000))

    # 대시보드에서 넘어온 링크가 바뀌면 입력값도 새 링크 기준으로 맞춘다.
    signature = (qp.get("title"), qp.get("items"), qp.get("category"))
    if st.session_state.get("predict_source") != signature:
        st.session_state["predict_source"] = signature
        apply_values({"category": category_default, "rank": rank_default,
                      "countries": countries_default, "views": views_default})
    for key, value in (("category", category_default), ("rank", rank_default),
                       ("n_countries", countries_default), ("views", views_default)):
        st.session_state.setdefault(key, value)

    if items:
        rows = []
        for item in items:
            prob = predict_prob(item["rank"], item["views"], item["countries"], item["category"])
            rows.append({
                "포스터": poster_of(item["title"], item["category"]) or None,
                "작품": item["title"],
                "카테고리": CATEGORY_LABELS[item["category"]],
                "순위": item["rank"],
                "잔류 확률": prob,
                "구간": band_of(prob),
            })
        st.subheader(f"대시보드 선정 {len(items)}개 일괄 계산", icon=":material/checklist:")
        st.caption("정적 대시보드에서 선정한 작품을 v1 로지스틱으로 다시 계산했습니다. v3 주간 확률과 다를 수 있습니다.")
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            column_config={
                "포스터": st.column_config.ImageColumn("포스터", width="small"),
                "작품": st.column_config.TextColumn("작품"),
                "카테고리": st.column_config.TextColumn("카테고리"),
                "순위": st.column_config.NumberColumn("순위", format="%d"),
                "잔류 확률": st.column_config.ProgressColumn(
                    "잔류 확률", min_value=0.0, max_value=1.0, format="percent"),
                "구간": st.column_config.TextColumn("구간"),
            },
            alt=f"대시보드에서 선정한 {len(items)}개 작품의 v1 잔류 확률",
        )
        st.divider()

    selected_item = first
    if len(items) > 1:
        labels = [f"{item['title']} · {CATEGORY_LABELS[item['category']]}" for item in items]
        choice = st.selectbox(
            "계산할 작품",
            labels,
            key="picked_item",
            help="대시보드에서 선정한 작품 중 하나를 골라 아래 계산기에 채웁니다.",
        )
        selected_item = items[labels.index(choice)]
        if st.session_state.get("picked_item_applied") != choice:
            st.session_state["picked_item_applied"] = choice
            apply_values(selected_item)

    input_col, result_col = st.columns([1.05, 1], gap="large")

    with input_col:
        with st.container(border=True, height="stretch"):
            st.subheader("작품 조건", icon=":material/tune:")
            st.caption("카테고리와 이번 주 성과를 입력하면 다음 주 잔류 확률을 계산합니다.")
            chosen_title = selected_item.get("title") or picked_title
            chosen_category = selected_item.get("category") or qp.get("category") or ""
            if chosen_title:
                label = f"대시보드에서 선정한 {len(items)}개 중 선택" if items else "대시보드에서 선택"
                cat_label = CATEGORY_LABELS.get(chosen_category, "")
                suffix = f" · {cat_label}" if cat_label else ""
                text = f"{label}: **{chosen_title}**{suffix}"
                poster_url = poster_of(chosen_title, chosen_category)
                if poster_url:
                    pic, info_col = st.columns([1, 4], vertical_alignment="center")
                    pic.image(poster_url, width=84)
                    info_col.caption(text)
                else:
                    st.caption(text)
            category = st.segmented_control(
                "카테고리",
                CATEGORIES,
                required=True,
                format_func=lambda value: CATEGORY_LABELS[value],
                help="영화/시리즈와 영어/비영어 조합입니다.",
                width="stretch",
                wrap=True,
                key="category",
            ) or CATEGORIES[0]

            rank_col, country_col = st.columns(2)
            with rank_col:
                rank = st.slider("이번 주 순위", 1, 10, key="rank")
            with country_col:
                n_countries = st.slider("Top 10 국가 수", 0, 94, key="n_countries")

            views = st.number_input(
                "주간 조회수 (회)",
                min_value=100_000,
                max_value=100_000_000,
                step=500_000,
                format="%d",
                key="views",
            )
            st.caption(f"약 {views / 10_000:.0f}만 회")

    prob = predict_prob(rank, views, n_countries, category)
    band = band_of(prob)
    icon, color, action = BANDS[band]

    with result_col:
        with st.container(border=True, height="stretch"):
            st.subheader("예측 결과", icon=":material/insights:")
            result_col1, result_col2 = st.columns(2)
            result_col1.metric("잔류 확률", f"{prob:.1%}")
            result_col2.metric("구간", band)
            st.badge(f"{band} 구간", icon=icon, color=color)
            st.markdown(action)
            st.caption("이 확률은 개입 없는 자연 잔류 확률입니다. 계산기(v1 로지스틱) 기준이라 "
                       "주간 채점(v3) 확률과 다를 수 있습니다.")

    st.space("medium")
    with st.container(border=True):
        st.subheader("검증 2026: 확률 구간별 실제 잔류율", icon=":material/bar_chart:")
        st.caption("계산기 모델(v1 로지스틱) 기준 검증 1,920행의 구간별 실제 잔류율입니다.")
        df, table = validation_with_prob()
        fig, ax = plt.subplots(figsize=(10, 3.4))
        ax.bar(table.index, table["mean"], color=[BAND_COLORS[i] for i in table.index], width=0.6)
        for i, (v, n) in enumerate(zip(table["mean"], table["count"])):
            ax.text(i, v + 0.02, f"{v:.1%}\n({n:,}행)", ha="center", va="bottom",
                    fontsize=9, color="#FFFFFF")
        ax.set_ylim(0, 1.08)
        ax.set_ylabel("실제 잔류율")
        style_axes(fig, ax)
        fig.tight_layout()
        st.pyplot(fig, alt="검증 2026에서 위험 구간은 23%, 경계 41%, 안정 89%가 실제로 잔류했다")
        plt.close(fig)

    with st.expander("순위별 잔류율 보기", icon=":material/show_chart:"):
        rate = df.groupby("weekly_rank")["stay"].mean()
        fig2, ax2 = plt.subplots(figsize=(10, 3.2))
        ax2.plot(rate.index, rate.values, marker="o", color="#E50914",
                 linewidth=2, markersize=4)
        ax2.set_xticks(range(1, 11))
        ax2.set_xlabel("이번 주 순위")
        ax2.set_ylabel("잔류율")
        ax2.set_ylim(0, 1.05)
        for x, y in zip(rate.index, rate.values):
            ax2.text(x, y + 0.03, f"{y:.0%}", ha="center", fontsize=8, color="#B3B3B3")
        style_axes(fig2, ax2)
        fig2.tight_layout()
        st.pyplot(fig2, alt="1위 잔류율은 약 98%이고 10위로 갈수록 20%까지 내려간다")
        plt.close(fig2)

    data_week = latest_scored_week()
    when = f"기준 {data_week} 주" if data_week else "최신 데이터"
    st.caption(f"데이터: Netflix Top 10 · {when} · 모델: `models/stay_logistic.joblib` · "
               "예측은 카테고리 평균 패턴 기준이라 팬덤형 작품은 과소평가될 수 있습니다(4.0 KPop 사례).")


def render_weekly_tab():
    st.subheader("주간 배치 채점 결과", icon=":material/table_chart:")
    st.caption("`python -m src.score_latest`가 Supabase에 올린 주차별 채점 결과입니다. "
               "모델은 v3 랜덤포레스트+보정이라 위 계산기(v1)와 확률이 다를 수 있습니다.")

    try:
        df = load_weekly_scores()
    except StoreNotConfigured:
        st.info("`.streamlit/secrets.toml`에 `SUPABASE_ANON_KEY`를 넣으면 이 탭에 주간 결과가 표시됩니다.",
                title="Supabase 읽기 키가 없습니다", icon=":material/key_off:")
        return
    except StoreError as exc:
        st.error(f"Supabase 조회에 실패했습니다: {exc}",
                 title="조회 실패", icon=":material/cloud_off:")
        return

    if df.empty:
        st.info("`python -m src.score_latest`를 실행해 첫 주를 올려 보세요.",
                title="업로드된 결과가 없습니다", icon=":material/inbox:")
        return

    weeks = sorted(df["week"].dt.date.unique(), reverse=True)
    picked = st.selectbox("주차", weeks, format_func=lambda d: d.strftime("%Y-%m-%d"),
                          key="weekly_week")
    cur = df[df["week"].dt.date == picked].copy()
    counts = cur["band"].value_counts()

    with st.grid(4):
        st.metric("작품 수", f"{len(cur)}개", border=True)
        st.metric("위험", f"{counts.get('위험', 0)}개", border=True)
        st.metric("경계", f"{counts.get('경계', 0)}개", border=True)
        st.metric("안정", f"{counts.get('안정', 0)}개", border=True)

    with st.container(horizontal=True):
        st.badge(f"모델 {cur['model_version'].iloc[0]}", color="gray")
        st.badge("자연 잔류 확률", color="gray")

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


st.badge("NETFLIX", color="red", icon=":material/play_circle:")
st.title("Top 10 잔류 예측")
st.caption("이번 주 글로벌 Top 10 작품이 다음 주에도 같은 카테고리 Top 10에 남을 확률을 예측합니다.")

with st.container(horizontal=True):
    st.badge("로지스틱 회귀 v1", color="gray")
    st.badge("검증 AUC 0.834", color="gray")
    st.badge("관측 기반", color="gray")

st.caption("두 탭의 모델이 다릅니다. 「잔류 예측」은 이번 주 순위·조회수·국가 수만 넣는 v1 계산기이고, "
           "「주간 채점」은 전주 이력까지 쓰는 v3 배치 결과를 읽습니다. 같은 작품이라도 확률이 다를 수 있습니다.")

st.space("small")
tab_pred, tab_weekly = st.tabs(
    [":material/movie: 잔류 예측", ":material/bar_chart: 주간 채점"],
    key="main_tabs",
    on_change="rerun",
)
if tab_pred.open:
    render_prediction_tab()
if tab_weekly.open:
    render_weekly_tab()
