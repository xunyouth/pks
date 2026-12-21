"""포트폴리오 발표자료 전용 라이트 톤 차트를 만든다.

출력: reports/deck_build/figures_light/*.png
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

OUT = ROOT / "reports" / "deck_build" / "figures_light"
DATA = ROOT / "data" / "processed"

PAPER = "#F6F3EE"
INK = "#141416"
MUTED = "#6B6B70"
GRID = "#DAD5CB"
RED = "#E50914"
GRAY = "#B9B2A6"
LIGHT = "#FFFFFF"

plt.rcParams.update({
    "font.family": "Malgun Gothic",
    "font.size": 12,
    "figure.facecolor": PAPER,
    "axes.facecolor": PAPER,
    "savefig.facecolor": PAPER,
    "text.color": INK,
    "axes.labelcolor": MUTED,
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
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.grid(axis="x", visible=False)
    if xlabel:
        ax.set_xlabel(xlabel, color=MUTED, fontsize=12, labelpad=8)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=12, labelpad=8)
    if ylim:
        ax.set_ylim(*ylim)


def save(fig, name: str) -> None:
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", facecolor=PAPER)
    plt.close(fig)
    print("FIG:", name)


def rank_figure() -> None:
    df = pd.read_csv(DATA / "top10_global_labeled.csv")
    rank = df.groupby("weekly_rank")["stay"].mean()
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.plot(rank.index, rank.values, color=RED, linewidth=2.4, marker="o",
            markersize=6, markerfacecolor=LIGHT, markeredgecolor=RED)
    for x, y in rank.items():
        ax.text(x, y + 0.035, f"{y:.0%}", ha="center", va="bottom",
                color=INK, fontsize=10)
    finish(ax, "이번 주 순위", "다음 주 잔류율", (0, 1.05))
    ax.set_xticks(range(1, 11))
    save(fig, "stay_rank.png")


def model_data() -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    df = pd.read_csv(DATA / "top10_global_enriched.csv", parse_dates=["week"])
    bundle = joblib.load(ROOT / "models" / "stay_rf_v3_calibrated.joblib")
    X = build_matrix(df, bundle)
    cal = predict_prob(bundle, X)
    y = df["stay"].to_numpy()
    valid = (df["week"] > pd.Timestamp("2025-12-28")).to_numpy()
    return df, cal, y, valid, cal


def band_figure() -> None:
    df, cal, y, valid, _ = model_data()
    p, yv = cal[valid], y[valid]
    names = ["위험\n< 30%", "경계\n30~70%", "안정\n≥ 70%"]
    edges = [0.0, 0.3, 0.7, 1.01]
    shares, actual = [], []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        shares.append(m.mean())
        actual.append(yv[m].mean())
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = np.arange(3)
    b1 = ax.bar(x - 0.18, shares, width=0.34, color=GRAY, label="비중")
    b2 = ax.bar(x + 0.18, actual, width=0.34, color=RED, label="실제 잔류율")
    for bars, color in ((b1, MUTED), (b2, INK)):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.02,
                    f"{b.get_height():.1%}", ha="center", va="bottom",
                    color=color, fontsize=10)
    ax.set_xticks(x, names)
    ax.legend(loc="upper left", frameon=False, fontsize=10)
    finish(ax, "", "", (0, 1.02))
    save(fig, "bands.png")


def kpop_figure() -> None:
    df, cal, _, _, _ = model_data()
    mask = df["show_title"].eq("KPop Demon Hunters").to_numpy()
    k = df.loc[mask, ["week", "stay"]].copy()
    k["prob"] = cal[mask]
    k = k.sort_values("week")
    fig, ax = plt.subplots(figsize=(8.0, 3.4))
    ax.plot(k["week"], k["prob"], color=RED, linewidth=1.8)
    stay = k["stay"].eq(1)
    ax.scatter(k.loc[stay, "week"], k.loc[stay, "prob"], color=RED, s=18, zorder=3)
    ax.scatter(k.loc[~stay, "week"], k.loc[~stay, "prob"], color=INK, s=34,
               marker="x", zorder=4)
    ax.axhline(0.5, color=MUTED, linestyle="--", linewidth=1)
    last = k.iloc[-1]
    ax.annotate(f"{last['prob']:.1%}", (last["week"], last["prob"]),
                xytext=(6, 8), textcoords="offset points", color=RED, fontsize=12,
                fontweight="bold")
    finish(ax, "", "잔류 확률", (0, 1.05))
    save(fig, "kpop.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rank_figure()
    band_figure()
    kpop_figure()
    print("완료:", OUT)


if __name__ == "__main__":
    main()
