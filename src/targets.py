"""경계(0.3~0.7) 작품에서 프로모션 후보 목록을 만든다.

실행:
    python -m src.targets                    # 최신 채점 CSV
    python -m src.targets --week 2026-12-06  # 특정 주
    python -m src.targets --top 5            # 콘솔에 상위 5개만 표시

산출물:
    data/processed/promo_targets_<날짜>.csv

정렬 기준은 0.5에 가까운 순(가장 불확실한 작품)이다. 잔류 확률이
낮을수록 개입 여지가 크다는 뜻은 아니므로, 확률 자체는 참고값으로 둔다.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
LOW, HIGH = 0.3, 0.7


def select_targets(scores: pd.DataFrame, low: float = LOW, high: float = HIGH,
                   top: int | None = None) -> pd.DataFrame:
    """경계 구간 작품을 0.5에 가까운 순으로 고른다."""
    df = scores[(scores["prob"] >= low) & (scores["prob"] < high)].copy()
    df["season_title"] = df["season_title"].fillna("").astype(str).replace("N/A", "")
    df["distance_to_0_5"] = (df["prob"] - 0.5).abs()
    df = df.sort_values(["distance_to_0_5", "prob", "category", "weekly_rank"],
                        ascending=[True, True, True, True]).reset_index(drop=True)
    df["priority"] = range(1, len(df) + 1)
    if top is not None:
        df = df.head(top).copy()

    cols = ["week", "priority", "category", "weekly_rank", "show_title", "season_title",
            "prob", "band", "n_countries", "weekly_views", "distance_to_0_5"]
    if "model_version" in df.columns:
        cols.append("model_version")
    return df[cols]


def score_path(week: pd.Timestamp) -> Path:
    return PROCESSED / f"stay_scores_{week.date()}.csv"


def latest_score_path() -> Path:
    weeks = []
    for path in PROCESSED.glob("stay_scores_*.csv"):
        m = re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", path.name)
        if m:
            weeks.append(pd.Timestamp(m.group(1)))
    if not weeks:
        raise SystemExit("채점 CSV가 없다. 먼저 `python -m src.score_latest`를 실행한다.")
    return score_path(max(weeks))


def write_targets(scores: pd.DataFrame, top: int | None = None) -> Path:
    """후보 목록을 CSV로 저장하고 경로를 돌려준다. 경계가 없으면 헤더만 저장한다."""
    targets = select_targets(scores, top=top)
    week = pd.Timestamp(scores["week"].iloc[0]).date()
    path = PROCESSED / f"promo_targets_{week}.csv"
    targets.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def load_scores(path: Path) -> pd.DataFrame:
    if not path.exists():
        m = re.fullmatch(r"stay_scores_(\d{4}-\d{2}-\d{2})\.csv", path.name)
        hint = f"\n먼저 `python -m src.score_latest --week {m.group(1)}`를 실행한다." if m else ""
        raise SystemExit(f"채점 CSV가 없다: {path}{hint}")
    df = pd.read_csv(path, encoding="utf-8-sig")
    df["week"] = pd.to_datetime(df["week"])
    return df


def main(week: str | None = None, scores_path: str | None = None,
         top: int | None = None) -> Path:
    if scores_path:
        path = Path(scores_path)
    elif week:
        path = score_path(pd.Timestamp(week))
    else:
        path = latest_score_path()

    scores = load_scores(path)
    all_targets = select_targets(scores)
    targets = all_targets.head(top) if top else all_targets
    out = write_targets(scores)
    week_label = pd.Timestamp(scores["week"].iloc[0]).date()

    print(f"{week_label} 프로모션 후보 {len(all_targets)}개 -> {out}")
    if targets.empty:
        print("  경계(0.3~0.7) 작품 없음")
    else:
        if top:
            print(f"  콘솔 표시: 상위 {len(targets)}개")
        for _, r in targets.iterrows():
            print(f"  {r['priority']}순위 {r['category']} {int(r['weekly_rank'])}위 "
                  f"{r['show_title']} ({r['prob']:.1%})")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="경계 구간 프로모션 후보 목록")
    parser.add_argument("--week", default=None, help="YYYY-MM-DD (기본: 최신 CSV)")
    parser.add_argument("--scores", default=None, help="채점 CSV 경로")
    parser.add_argument("--top", type=int, default=None, help="콘솔에 표시할 상위 N개 (저장 파일은 전체)")
    args = parser.parse_args()
    main(args.week, args.scores, args.top)
