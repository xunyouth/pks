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

ROLE = "마케팅 담당자"

PUZZLE_CARDS = [
    {
        "num": "1",
        "title": "누가 (대상)",
        "desc": "결과를 보고 결정할 사람",
        "sub": "(마케팅 담당자)",
        "bg": "#eaf4fd",
        "border": "#bfdcf5",
        "accent": "#1d4ed8",
        "muted": "#496886",
    },
    {
        "num": "2",
        "title": "무슨 고민 (현상)",
        "desc": "해결하고 싶은 문제",
        "sub": "(한정된 프로모션 자원)",
        "bg": "#fdf0f2",
        "border": "#f6c9d2",
        "accent": "#be123c",
        "muted": "#8a5560",
    },
    {
        "num": "3",
        "title": "뭘 비교할까 (데이터)",
        "desc": "표에서 볼 세로줄 2~3개",
        "sub": "(순위·조회수·국가 수)",
        "bg": "#f2ecfd",
        "border": "#d9c9f7",
        "accent": "#6d28d9",
        "muted": "#6b5a86",
    },
    {
        "num": "4",
        "title": "어떤 결정 (목표)",
        "desc": "분석 후 바꿀 행동",
        "sub": "(경계 작품 프로모션 집중)",
        "bg": "#e9f8f1",
        "border": "#bcecd8",
        "accent": "#047857",
        "muted": "#426d5e",
    },
]

BUILDER_STEPS = [
    {
        "key": "scope",
        "title": "질문 범위 정하기",
        "options": [
            {
                "id": "full",
                "label": "넷플릭스 전체 작품의 제목·순위·시간을 전부 분석하기",
                "fragment": "넷플릭스 전체 작품의 제목·순위·시간을 전부 분석하고",
                "good": False,
                "pros": "빠짐없이 살펴볼 수 있습니다.",
                "cons": "범위가 너무 넓어 질문이 흐려지고, 분석 기간과 지표를 정하기 어렵습니다.",
                "feedback": "범위가 넓어 질문이 흐려집니다. 기간·카테고리·작품 수 중 하나로 좁히면 데이터로 답할 수 있습니다.",
            },
            {
                "id": "focus",
                "label": "이번 주 Top 10 작품의 다음 주 잔류 확률을 예측하기",
                "fragment": "이번 주 Top 10 작품의 다음 주 잔류 확률을 예측하기 위해",
                "good": True,
                "pros": "결정에 바로 쓸 수 있는 확률을 한 가지로 좁혀 데이터로 답할 수 있습니다.",
                "cons": "잔류 확률만으로는 프로모션의 인과 효과를 알 수 없습니다.",
                "feedback": "예측 대상이 한 가지로 분명합니다. 다만 이 확률은 개입 없는 자연 잔류 확률이므로 프로모션 효과로 해석하지 마세요.",
            },
        ],
    },
    {
        "key": "criteria",
        "title": "표에서 비교할 기준 고르기",
        "options": [
            {
                "id": "group",
                "label": "순위·조회수·Top 10 국가 수와 잔류 여부의 관계 비교",
                "fragment": "순위·조회수·Top 10 국가 수와 잔류 여부의 관계를 비교하여",
                "good": True,
                "pros": "모델에 실제로 넣는 변수라 분석 결과와 결정을 바로 연결할 수 있습니다.",
                "cons": "세 변수끼리 상관이 높아 각각의 독립 효과를 구분하기 어렵습니다.",
                "feedback": "모델 변수와 기준이 일치합니다. 변수끼리 상관이 높으니 대표 변수만 남기는 것도 고려하세요.",
            },
            {
                "id": "title_len",
                "label": "작품 제목 글자 수와 순위의 관계 찾아보기",
                "fragment": "작품 제목 글자 수와 순위의 관계를 찾아보고",
                "good": False,
                "pros": "데이터를 바로 셀 수 있어 계산이 간단합니다.",
                "cons": "제목 길이는 순위와 직접 연결되지 않아 결정으로 이어지기 어렵습니다.",
                "feedback": "제목 글자 수는 순위와 직접 연결되지 않아 분석 후 결정으로 이어지기 어렵습니다. 순위·조회수·국가 수 같은 지표가 더 낫습니다.",
            },
        ],
    },
    {
        "key": "decision",
        "title": "최종 의사결정 정하기",
        "options": [
            {
                "id": "budget",
                "label": "잔류 확률 0.3~0.7인 작품을 홈 노출·SNS 프로모션 1순위로 올리기",
                "fragment": "잔류 확률 0.3~0.7인 작품을 홈 노출·SNS 프로모션 1순위로 올리기로 결정한다.",
                "good": True,
                "pros": "분석 결과를 이번 주 프로모션 대상 선별이라는 실제 행동으로 연결합니다.",
                "cons": "프로모션 개입 이력이 없어 이 결정의 효과(인과)는 아직 검증되지 않았습니다.",
                "feedback": "결정이 구체적입니다. 다만 이 확률은 개입 없는 자연 잔류 확률이므로, 효과는 소규모 A/B 테스트로 확인하세요.",
            },
            {
                "id": "decorate",
                "label": "인기 순위 Top 10 표면 예쁘게 꾸며서 공유하기",
                "fragment": "인기 순위 Top 10 표를 예쁘게 꾸며 공유하기로 결정한다.",
                "good": False,
                "pros": "결과를 외부에 알리기 쉽습니다.",
                "cons": "분석 후 바뀌는 행동이 아니라 보고 방식에 가깝습니다.",
                "feedback": "표 꾸미기는 분석 후 바뀌는 행동이 아닙니다. 홈 노출·SNS 프로모션처럼 실제로 바꿀 결정을 적으세요.",
            },
        ],
    },
]

BUILDER_CSS = """
<style>
.puzzle-card {
    min-height: 132px;
    padding: 0.9rem 0.8rem;
    border: 1.5px solid var(--border);
    border-radius: 16px;
    background: var(--bg);
    text-align: center;
}
.puzzle-card .num {
    width: 30px;
    height: 30px;
    margin: 0 auto 0.35rem;
    border-radius: 50%;
    background: #ffffff;
    color: var(--accent);
    font-size: 0.9rem;
    font-weight: 800;
    line-height: 30px;
}
.puzzle-card .title {
    color: var(--accent);
    font-size: 0.95rem;
    font-weight: 700;
}
.puzzle-card .desc {
    margin-top: 0.35rem;
    color: var(--muted);
    font-size: 0.8rem;
    line-height: 1.55;
}
.puzzle-card .sub {
    opacity: 0.9;
}

.st-key-builder_card_scope,
.st-key-builder_card_criteria,
.st-key-builder_card_decision {
    margin-bottom: 0.7rem;
    padding: 1rem 1.05rem 0.9rem;
    border: 1px solid #eee7fb;
    border-radius: 18px;
    background: #fbfaff;
}

.st-key-builder_card_scope [role="radiogroup"],
.st-key-builder_card_criteria [role="radiogroup"],
.st-key-builder_card_decision [role="radiogroup"] {
    gap: 0.45rem;
}

.st-key-builder_card_scope [role="radiogroup"] > div,
.st-key-builder_card_criteria [role="radiogroup"] > div,
.st-key-builder_card_decision [role="radiogroup"] > div {
    width: 100%;
}

.st-key-builder_card_scope [role="radiogroup"] label,
.st-key-builder_card_criteria [role="radiogroup"] label,
.st-key-builder_card_decision [role="radiogroup"] label {
    width: 100%;
    align-items: flex-start;
    padding: 0.7rem 0.85rem;
    border: 1px solid #e8e3f2;
    border-radius: 12px;
    background: #ffffff;
    cursor: pointer;
    transition: background 120ms ease, border-color 120ms ease;
}

.st-key-builder_card_scope [role="radiogroup"] label:hover,
.st-key-builder_card_criteria [role="radiogroup"] label:hover,
.st-key-builder_card_decision [role="radiogroup"] label:hover {
    border-color: #c4b5fd;
    background: #fdfbff;
}

.st-key-builder_card_scope [role="radiogroup"] label:has(input:checked),
.st-key-builder_card_criteria [role="radiogroup"] label:has(input:checked),
.st-key-builder_card_decision [role="radiogroup"] label:has(input:checked) {
    border-color: #7c3aed;
    background: #f6f0ff;
    box-shadow: inset 0 0 0 1px #7c3aed;
}

.st-key-builder_assembled {
    padding: 1rem 1.1rem 0.9rem;
    border: 2px solid #7c3aed;
    border-radius: 18px;
    background: #faf7ff;
}
</style>
"""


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


def reset_builder():
    for step in BUILDER_STEPS:
        st.session_state[f"builder_{step['key']}"] = None


def puzzle_card_html(card):
    return (
        f"<div class='puzzle-card' style='--bg:{card['bg']};--border:{card['border']};"
        f"--accent:{card['accent']};--muted:{card['muted']};'>"
        f"<div class='num'>{card['num']}</div>"
        f"<div class='title'>{card['title']}</div>"
        f"<div class='desc'>{card['desc']}<br><span class='sub'>{card['sub']}</span></div>"
        "</div>"
    )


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
    st.caption("데이터: Netflix Top 10 (2026-12-09 다운로드) · 모델: `models/stay_logistic.joblib` · "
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


def render_builder_tab():
    st.subheader("🧩 누구나 따라 쓰는 '문제정의의 4칸 공식'")
    st.caption("아래 4개의 퍼즐 블록만 채우면 어떤 프로젝트든 탄탄한 문제정의가 완성됩니다.")

    st.html(BUILDER_CSS)
    for row in (PUZZLE_CARDS[:2], PUZZLE_CARDS[2:]):
        cols = st.columns(2, gap="small")
        for col, card in zip(cols, row):
            with col:
                st.html(puzzle_card_html(card))

    st.caption("이제 아래 3단계에서 우리 프로젝트에 맞는 선택지를 고르세요. 각 단계의 [?] 버튼을 누르면 장·단점을 볼 수 있습니다.")

    chosen = {}
    for idx, step in enumerate(BUILDER_STEPS, start=1):
        with st.container(key=f"builder_card_{step['key']}"):
            head, help_col = st.columns([5, 1], vertical_alignment="center")
            with head:
                st.markdown(f"**:violet[{idx}단계]** · **{step['title']}**")
            with help_col:
                with st.container(horizontal_alignment="right"):
                    with st.popover(
                        "",
                        icon=":material/help:",
                        help=f"{step['title']} 선택지의 장·단점 보기",
                        type="tertiary",
                    ):
                        st.markdown(f"**{idx}단계 · {step['title']}**")
                        for opt in step["options"]:
                            st.markdown(f"**{opt['label']}**")
                            st.markdown(f"- 장점: {opt['pros']}")
                            st.markdown(f"- 단점: {opt['cons']}")

            chosen[step["key"]] = st.radio(
                step["title"],
                [opt["label"] for opt in step["options"]],
                index=None,
                key=f"builder_{step['key']}",
                label_visibility="collapsed",
                width="stretch",
            )

    picks = {
        step["key"]: next(
            (opt for opt in step["options"] if opt["label"] == chosen[step["key"]]),
            None,
        )
        for step in BUILDER_STEPS
    }
    complete = all(picks[step["key"]] is not None for step in BUILDER_STEPS)

    with st.container(key="builder_assembled"):
        if complete:
            st.markdown("**🎉 3단계 완료! 맞춤형 피드백을 확인하세요**")
            sentence = (
                f"{ROLE}가 {picks['scope']['fragment']} "
                f"{picks['criteria']['fragment']} {picks['decision']['fragment']}"
            )
            st.code(sentence, language=None, wrap_lines=True)
            st.caption("문장을 복사하려면 코드 블록 오른쪽 위의 복사 아이콘을 누르세요.")
        else:
            st.markdown("**🎉 3단계를 모두 고르면 맞춤형 피드백이 표시됩니다**")
            st.markdown(
                f"**{ROLE}**가 **[1단계: 질문 범위]** "
                "**[2단계: 비교 기준]** **[3단계: 최종 의사결정]**"
            )
        st.button("조립 초기화", icon=":material/restart_alt:", on_click=reset_builder)

    if complete:
        all_good = all(picks[step["key"]]["good"] for step in BUILDER_STEPS)
        st.markdown("#### 맞춤형 피드백")
        if all_good:
            st.success("세 선택이 모두 탄탄합니다. 대상·질문 범위·비교 기준·최종 결정이 한 문장으로 연결됐습니다.")
        else:
            st.warning("문장은 완성됐지만 다듬을 지점이 있습니다. 아래 피드백을 반영해 다시 골라 보세요.")

        for idx, step in enumerate(BUILDER_STEPS, start=1):
            opt = picks[step["key"]]
            if opt["good"]:
                st.markdown(f"✅ **{idx}단계 · 좋아요** — {opt['feedback']}")
            else:
                st.markdown(f"💡 **{idx}단계 · 다듬기** — {opt['feedback']}")

        combo = (
            picks["scope"]["id"],
            picks["criteria"]["id"],
            picks["decision"]["id"],
        )
        if combo == ("focus", "group", "budget"):
            st.info("이 조합은 이 대시보드의 분석 결과와 바로 연결됩니다. "
                    "순위·조회수·Top 10 국가 수가 잔류를 가르는 주력 신호였고, "
                    "경계(0.3~0.7) 구간의 실제 잔류율은 41.5%로 프로모션 개입 여지가 가장 컸습니다.")


st.set_page_config(page_title="넷플릭스 Top 10 잔류 예측", page_icon="🎬", layout="centered")

st.title("🎬 넷플릭스 Top 10 잔류 예측")
st.caption("이번 주 글로벌 Top 10 작품이 다음 주에도 같은 카테고리 Top 10에 남을 확률 "
           "(로지스틱 회귀, 검증 AUC 0.834)")

tab_pred, tab_weekly, tab_builder = st.tabs(
    ["🎬 잔류 예측", "📊 주간 채점", "🧩 문제정의 조립기"],
    key="main_tabs",
    on_change="rerun",
)
if tab_pred.open:
    render_prediction_tab()
if tab_weekly.open:
    render_weekly_tab()
if tab_builder.open:
    render_builder_tab()
