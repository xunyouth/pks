"""쉬운 발표자료용 신호등 색 구간 차트."""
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

OUT = ROOT / "reports" / "deck_build" / "figures_light" / "bands_traffic.png"
DATA = ROOT / "data" / "processed"

PAPER = "#F6F3EE"
INK = "#141416"
MUTED = "#6B6B70"
GRID = "#DAD5CB"
GRAY = "#B9B2A6"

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
})


def main() -> None:
    df = pd.read_csv(DATA / "top10_global_enriched.csv", parse_dates=["week"])
    bundle = joblib.load(ROOT / "models" / "stay_rf_v3_calibrated.joblib")
    X = build_matrix(df, bundle)
    cal = predict_prob(bundle, X)
    y = df["stay"].to_numpy()
    valid = (df["week"] > pd.Timestamp("2025-12-28")).to_numpy()
    p, yv = cal[valid], y[valid]
    edges = [0.0, 0.3, 0.7, 1.01]
    shares, actual = [], []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        shares.append(m.mean())
        actual.append(yv[m].mean())

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = np.arange(3)
    b1 = ax.bar(x - 0.18, shares, width=0.34, color=GRAY, label="비중")
    b2 = ax.bar(x + 0.18, actual, width=0.34,
                color=["#B23A3A", "#D9A400", "#2F6B43"], label="실제 잔류율")
    for bars, color in ((b1, MUTED), (b2, INK)):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.02,
                    f"{b.get_height():.0%}", ha="center", va="bottom",
                    color=color, fontsize=10)
    ax.set_xticks(x, ["위험\n< 30%", "경계\n30~70%", "안정\n≥ 70%"])
    ax.legend(loc="upper left", frameon=False, fontsize=10)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(GRID)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(0, 1.02)
    fig.savefig(OUT, dpi=200, bbox_inches="tight", facecolor=PAPER)
    plt.close(fig)
    print("FIG:", OUT)


if __name__ == "__main__":
    main()
