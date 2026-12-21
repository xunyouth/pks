"""발표자료 전용 차트를 다크·레드 톤으로 다시 그린다.

리포트 PDF의 그림은 그대로 두고, 덱에서만 쓰는 변형을 만든다.
출력: reports/deck_build/figures_deck/*.png
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.features import build_matrix
from src.modeling import predict_prob

OUT = ROOT / "reports" / "deck_build" / "figures_deck"
DATA = ROOT / "data" / "processed"

BG = "#0B0B0D"
PANEL = "#121216"
GRID = "#26262B"
TEXT = "#C9CDD2"
MUTED = "#9AA0A6"
FAINT = "#6E7378"
RED = "#E50914"
LIGHT = "#F3F3F4"
DIM = "#3A3A42"

plt.rcParams.update({
    "font.family": "Malgun Gothic",
    "font.size": 12,
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "savefig.facecolor": BG,
    "text.color": TEXT,
    "axes.labelcolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.edgecolor": GRID,
    "grid.color": GRID,
    "axes.grid": True,
    "axes.axisbelow": True,
    "axes.unicode_minus": False,
})


def finish(ax, xlabel: str = "", ylabel: str = "", ylim: tuple | None = None) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.8, alpha=0.8)
    ax.grid(axis="x", visible=False)
    if xlabel:
        ax.set_xlabel(xlabel, color=MUTED, fontsize=12, labelpad=8)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=12, labelpad=8)
    if ylim:
        ax.set_ylim(*ylim)


def save(fig, name: str) -> None:
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor=BG)
    plt.close(fig)
    print("FIG:", name)


def bar_labels(ax, bars, fmt="{:.1%}", color=TEXT, size=10, dy=0.02) -> None:
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + dy, fmt.format(h),
                ha="center", va="bottom", color=color, fontsize=size)


def eda_figures() -> None:
    df = pd.read_csv(DATA / "top10_global_labeled.csv", parse_dates=["week"])
    attrs = pd.read_csv(DATA / "title_attributes.csv")

    # 남음/떠남
    fig, ax = plt.subplots(figsize=(5.4, 4.0))
    counts = df["stay"].value_counts().sort_index()
    bars = ax.bar(["남음", "떠남"], [counts[1], counts[0]], color=[RED, DIM], width=0.55)
    for b, v in zip(bars, [counts[1], counts[0]]):
        ax.text(b.get_x() + b.get_width() / 2, v + 60,
                f"{v:,}\n{v / len(df):.1%}", ha="center", va="bottom",
                color=TEXT, fontsize=11, linespacing=1.4)
    finish(ax, ylabel="행 수", ylim=(0, 4700))
    ax.set_xticks([0, 1], ["남음", "떠남"])
    save(fig, "stay_distribution.png")

    # 순위별
    rank = df.groupby("weekly_rank")["stay"].mean()
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.plot(rank.index, rank.values, color=RED, linewidth=2.4, marker="o",
            markersize=6, markerfacecolor=LIGHT, markeredgecolor=BG)
    for x, y in rank.items():
        ax.text(x, y + 0.035, f"{y:.0%}", ha="center", va="bottom",
                color=TEXT, fontsize=10)
    finish(ax, "이번 주 순위", "다음 주 잔류율", (0, 1.05))
    ax.set_xticks(range(1, 11))
    save(fig, "stay_rank.png")

    # 국가 수
    bins = [-0.1, 10, 20, 30, 40, 50, 60, 94]
    labels = ["1~10", "11~20", "21~30", "31~40", "41~50", "51~60", "61+"]
    grp = df.groupby(pd.cut(df["n_countries"], bins=bins, labels=labels))["stay"].mean()
    colors = [DIM] * (len(grp) - 1) + [RED]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.bar(grp.index.astype(str), grp.values, color=colors, width=0.62)
    bar_labels(ax, bars)
    finish(ax, "Top 10 국가 수", "다음 주 잔류율", (0, 1.05))
    save(fig, "stay_countries.png")

    # 누적 주수
    cbins = [0, 1, 3, 7, 15, 999]
    clabels = ["1주", "2~3주", "4~7주", "8~15주", "16주+"]
    cgrp = df.groupby(pd.cut(df["cumulative_weeks_in_top_10"], bins=cbins,
                             labels=clabels, include_lowest=True))["stay"].mean()
    colors = [DIM] * (len(cgrp) - 1) + [RED]
    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    bars = ax.bar(cgrp.index.astype(str), cgrp.values, color=colors, width=0.62)
    bar_labels(ax, bars)
    finish(ax, "누적 Top 10 주수", "다음 주 잔류율", (0, 1.05))
    save(fig, "stay_cumulative.png")

    # 작품 종류
    order = ["Films (English)", "Films (Non-English)", "TV (English)", "TV (Non-English)"]
    grp = attrs.groupby("category")["stay_rate"].mean().reindex(order)
    colors = [DIM, DIM, DIM, RED]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    bars = ax.barh(range(len(grp)), grp.values, color=colors, height=0.58)
    ax.set_yticks(range(len(grp)), ["영어 영화", "비영어 영화", "영어 TV", "비영어 TV"])
    for b, v in zip(bars, grp.values):
        ax.text(v + 0.01, b.get_y() + b.get_height() / 2, f"{v:.1%}",
                va="center", color=TEXT, fontsize=11)
    finish(ax, "작품 평균 잔류율", "", None)
    ax.set_xlim(0, 0.55)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8, alpha=0.8)
    save(fig, "title_category.png")

    # 상관
    cols = ["weekly_rank", "weekly_views", "weekly_hours_viewed",
            "n_countries", "cumulative_weeks_in_top_10", "stay"]
    names = ["순위", "조회수", "시청시간", "국가 수", "누적 주수", "잔류"]
    corr = df[cols].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(7.0, 5.4))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "deck", ["#3A3A42", PANEL, RED])
    im = ax.imshow(corr, cmap=cmap, vmin=-1, vmax=1)
    ax.set_xticks(range(len(names)), names, rotation=35, ha="right")
    ax.set_yticks(range(len(names)), names)
    for i in range(len(names)):
        for j in range(len(names)):
            v = corr.iloc[i, j]
            ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                    color=LIGHT if abs(v) > 0.45 else MUTED, fontsize=10)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    save(fig, "corr.png")


def model_figures() -> None:
    df = pd.read_csv(DATA / "top10_global_enriched.csv", parse_dates=["week"])
    assert len(df) == 7240, len(df)
    bundle = joblib.load(ROOT / "models" / "stay_rf_v3_calibrated.joblib")
    X = build_matrix(df, bundle)
    raw = bundle["model"].predict_proba(X)[:, 1]
    cal = predict_prob(bundle, X)
    y = df["stay"].to_numpy()
    train = (df["week"] <= pd.Timestamp("2025-12-28")).to_numpy()
    valid = ~train
    yv, rawv, calv = y[valid], raw[valid], cal[valid]

    # 확률 보정 곡선
    edges = np.arange(0, 1.01, 0.1)
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    for prob, name, color, ls in [(rawv, "보정 전", MUTED, "--"),
                                  (calv, "Platt 보정", RED, "-")]:
        idx = np.clip(np.digitize(prob, edges[1:-1]), 0, len(edges) - 2)
        xs, ys = [], []
        for b in range(len(edges) - 1):
            m = idx == b
            if m.any():
                xs.append(prob[m].mean())
                ys.append(yv[m].mean())
        ax.plot(xs, ys, marker="o", markersize=5, label=name, color=color,
                linestyle=ls, linewidth=2)
    ax.plot([0, 1], [0, 1], ":", color=FAINT, linewidth=1.2, label="완벽 보정")
    ax.legend(loc="upper left", frameon=False, fontsize=10)
    finish(ax, "예측 잔류 확률", "실제 잔류율", (0, 1.02))
    save(fig, "calibration.png")

    # 구간
    band_names = ["위험\n< 30%", "경계\n30~70%", "안정\n≥ 70%"]
    edges2 = [0.0, 0.3, 0.7, 1.01]
    shares, actual = [], []
    for lo, hi in zip(edges2[:-1], edges2[1:]):
        m = (calv >= lo) & (calv < hi)
        shares.append(m.mean())
        actual.append(yv[m].mean())
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = np.arange(3)
    b1 = ax.bar(x - 0.18, shares, width=0.34, color=DIM, label="비중")
    b2 = ax.bar(x + 0.18, actual, width=0.34, color=RED, label="실제 잔류율")
    bar_labels(ax, b1, color=MUTED)
    bar_labels(ax, b2, color=LIGHT)
    ax.set_xticks(x, band_names)
    ax.legend(loc="upper left", frameon=False, fontsize=10)
    finish(ax, "", "", (0, 1.02))
    save(fig, "bands.png")

    # 임계값 비용
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    for w, color, ls in [(1, MUTED, "--"), (2, LIGHT, "-"), (3, RED, "-")]:
        costs = []
        for t in grid:
            pred = (calv >= t).astype(int)
            fp = ((pred == 1) & (yv == 0)).sum()
            fn = ((pred == 0) & (yv == 1)).sum()
            costs.append((fp + w * fn) / len(yv))
        ax.plot(grid, costs, color=color, linestyle=ls, linewidth=2,
                label=f"놓침 비용 {w}배")
    ax.legend(frameon=False, fontsize=10)
    finish(ax, "잔류 판정 임계값", "행당 기대 비용 (낭비=1)", (0.15, 0.75))
    save(fig, "threshold.png")

    # 변수 중요도
    names = list(bundle["num_cols"]) + list(bundle["dummy_cols"]) + [
        f"cum_{lab}" for lab in bundle["cum_labels"][1:]]
    imp = pd.Series(bundle["model"].feature_importances_, index=names).sort_values()
    imp = imp.tail(15)
    ko = {
        "weekly_rank": "이번 주 순위", "log_views": "조회수(로그)",
        "n_countries": "Top 10 국가 수", "rank_prev_fill": "전주 순위",
        "rank_delta": "순위 변화", "log_views_ratio": "조회수 변화율",
        "log_streak": "연속 주수", "best_country_rank": "최고 국가 순위",
        "median_country_rank": "중앙 국가 순위", "std_country_rank": "국가 순위 편차",
        "share_top3": "상위 3개국 비중", "share_top5": "상위 5개국 비중",
        "n_countries_rank1": "1위 국가 수", "n_countries_prev": "전주 국가 수",
        "best_country_rank_prev": "전주 최고 국가 순위",
        "median_country_rank_prev": "전주 중앙 국가 순위",
        "weeks_since_prev": "전주와의 간격", "true_cum_weeks": "누적 주수",
        "best_rank_before": "이전 최고 순위", "prior_stay_rate": "과거 잔류율",
        "entry_no": "진입 차수", "season_no": "시즌 번호",
        "is_limited": "리미티드 시리즈", "is_multi_part": "다부작",
        "is_raw": "Raw", "month": "월", "week_of_year": "주차",
        "runtime_clean": "작품 길이", "Films (Non-English)": "비영어 영화",
        "TV (English)": "영어 TV", "TV (Non-English)": "비영어 TV",
    }
    labels = [ko.get(n, n.replace("cum_", "누적 ")) for n in imp.index]
    colors = [RED if n in ("weekly_rank", "n_countries", "log_views") else DIM
              for n in imp.index]
    fig, ax = plt.subplots(figsize=(6.6, 5.5))
    bars = ax.barh(range(len(imp)), imp.values, color=colors, height=0.62)
    ax.set_yticks(range(len(imp)), labels, fontsize=10)
    for b, v in zip(bars, imp.values):
        ax.text(v + imp.max() * 0.012, b.get_y() + b.get_height() / 2,
                f"{v:.2f}", va="center", color=MUTED, fontsize=9)
    finish(ax, "변수 중요도", "", None)
    ax.set_xlim(0, imp.max() * 1.14)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8, alpha=0.8)
    save(fig, "rf_importance.png")

    # 순위 MAE
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    bars = ax.bar(["현재 순위 유지", "HistGB"], [2.27, 1.53], color=[DIM, RED], width=0.5)
    for b, v, sub in zip(bars, [2.27, 1.53], ["±1 이내 44.1%", "±1 이내 58.5%"]):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.06, f"{v:.2f}\n{sub}",
                ha="center", va="bottom", color=TEXT, fontsize=11, linespacing=1.4)
    finish(ax, "", "평균 순위 오차 (낮을수록 좋음)", (0, 3.0))
    save(fig, "rank_mae.png")

    # 2단계 모델 비교
    fig, ax = plt.subplots(figsize=(6.4, 4.2))
    names = ["단순 계산", "HistGB", "랜덤포레스트"]
    vals = [0.8664, 0.8704, 0.8769]
    bars = ax.bar(names, vals, color=[DIM, MUTED, RED], width=0.52)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.0015, f"{v:.4f}",
                ha="center", va="bottom", color=TEXT, fontsize=11)
    finish(ax, "", "2026 시험 AUC", (0.86, 0.882))
    save(fig, "model_compare.png")

    # KPop 사례
    mask = df["show_title"].eq("KPop Demon Hunters").to_numpy()
    k = df.loc[mask, ["week", "stay"]].copy()
    k["prob"] = cal[mask]
    k = k.sort_values("week")
    fig, ax = plt.subplots(figsize=(10.0, 4.0))
    ax.plot(k["week"], k["prob"], color=RED, linewidth=1.8, label="잔류 확률")
    stay = k["stay"].eq(1)
    ax.scatter(k.loc[stay, "week"], k.loc[stay, "prob"], color=LIGHT, s=22,
               zorder=3, label="실제 잔류")
    ax.scatter(k.loc[~stay, "week"], k.loc[~stay, "prob"], color=RED, s=46,
               marker="x", zorder=4, label="실제 이탈")
    ax.axhline(0.5, color=FAINT, linestyle="--", linewidth=1)
    last = k.iloc[-1]
    ax.annotate(f"{last['prob']:.1%}", (last["week"], last["prob"]),
                xytext=(6, 8), textcoords="offset points", color=RED, fontsize=12,
                fontweight="bold")
    ax.legend(loc="upper right", frameon=False, fontsize=10)
    finish(ax, "", "잔류 확률", (0, 1.05))
    save(fig, "kpop.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    eda_figures()
    model_figures()
    print("완료:", OUT)


if __name__ == "__main__":
    main()
