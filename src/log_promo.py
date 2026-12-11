"""배정 CSV에서 모의 리허설용 프로모션 로그를 만든다.

실행:
    python -m src.log_promo --week 2026-11-29
    python -m src.log_promo --week 2026-11-29 --note "모의 리허설"

입력: data/processed/promo_assignment_<날짜>.csv
결과: data/processed/promo_log_<날짜>.csv

실제 집행 전에는 cost=0, compliant=False로 두고 notes에 모의 리허설임을 남긴다.
실제 파일럿에서는 집행 후 compliant·cost를 갱신하고 Supabase promo_log에 올린다.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"

LOG_COLS = ["assignment_id", "week", "category", "key", "country", "arm",
            "placement", "assigned_at", "cost", "compliant", "model_version",
            "prob", "notes"]
REQUIRED = ["assignment_id", "week", "category", "key", "country", "arm",
            "placement", "assigned_at", "model_version", "prob"]


def build_log(assignment: pd.DataFrame, note: str) -> pd.DataFrame:
    """배정 계획을 로그 스키마 모양으로 바꾼다."""
    missing = [c for c in REQUIRED if c not in assignment.columns]
    if missing:
        raise SystemExit(f"배정 CSV에 필요한 열이 없다: {missing}")

    log = assignment.copy()
    log["cost"] = 0.0
    log["compliant"] = False
    log["notes"] = note

    key = ["week", "category", "key", "country", "placement"]
    dup = int(log.duplicated(key).sum())
    if dup:
        raise SystemExit(f"로그 유일키 중복이 {dup}건 있다: {key}")

    return log[LOG_COLS].sort_values(["week", "country", "category", "key"]).reset_index(drop=True)


def main(week: str, note: str) -> Path:
    target = pd.Timestamp(week)
    assignment_path = PROCESSED / f"promo_assignment_{target.date()}.csv"
    if not assignment_path.exists():
        raise SystemExit(
            f"배정 CSV가 없다: {assignment_path}\n"
            f"먼저 `python -m src.assign --week {target.date()} --seed 42`를 실행한다.")

    assignment = pd.read_csv(assignment_path, encoding="utf-8-sig")
    log = build_log(assignment, note=note)

    out = PROCESSED / f"promo_log_{target.date()}.csv"
    log.to_csv(out, index=False, encoding="utf-8-sig")

    counts = log["arm"].value_counts()
    print(f"{target.date()} 로그 {len(log)}행 -> {out}")
    print(f"  treatment {int(counts.get('treatment', 0))} / control {int(counts.get('control', 0))}")
    print(f"  집행 전제: cost=0, compliant=False, notes='{note}'")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="배정 CSV에서 모의 프로모션 로그 생성")
    parser.add_argument("--week", required=True, help="배정 주 YYYY-MM-DD")
    parser.add_argument("--note", default="모의 리허설(집행 없음)",
                        help="로그 비고 (기본: 모의 리허설)")
    args = parser.parse_args()
    main(args.week, args.note)
