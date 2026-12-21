"""배정 CSV에서 모의 리허설용 로그를 만들거나, 실제 집행 로그를 올린다.

실행:
    python -m src.log_promo --week 2026-11-29
    python -m src.log_promo --week 2026-11-29 --note "모의 리허설"
    python -m src.log_promo --week 2026-12-20 --csv data/processed/promo_log_2026-12-20.csv --upload

입력: data/processed/promo_assignment_<날짜>.csv
결과: data/processed/promo_log_<날짜>.csv

실제 집행 전에는 cost=0, compliant=False로 두고 notes에 모의 리허설임을 남긴다.
실제 파일럿에서는 집행 후 CSV의 compliant·cost를 갱신한 뒤 `--csv ... --upload`로 올린다.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.assign import PLACEMENTS
from src.store import upload_promo_log

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"

LOG_COLS = ["assignment_id", "week", "category", "key", "country", "arm",
            "placement", "assigned_at", "cost", "compliant", "model_version",
            "prob", "notes"]
REQUIRED = ["assignment_id", "week", "category", "key", "country", "arm",
            "placement", "assigned_at", "model_version", "prob"]


def validate_log(log: pd.DataFrame) -> None:
    """업로드 전에 arm·placement·cost·prob·유일키를 확인한다."""
    missing = [c for c in REQUIRED + ["cost", "compliant"] if c not in log.columns]
    if missing:
        raise SystemExit(f"로그 CSV에 필요한 열이 없다: {missing}")
    if not set(log["arm"].astype(str)).issubset({"treatment", "control"}):
        raise SystemExit("arm 값은 treatment/control만 허용한다.")
    if not set(log["placement"].astype(str)).issubset(set(PLACEMENTS)):
        raise SystemExit(f"placement 값은 {PLACEMENTS}만 허용한다.")
    weeks = pd.to_datetime(log["week"], errors="coerce")
    if weeks.isna().any() or (weeks.dt.day_of_week != 6).any():
        raise SystemExit("week는 일요일 날짜여야 한다.")
    if pd.to_datetime(log["assigned_at"], errors="coerce").isna().any():
        raise SystemExit("assigned_at을 날짜·시간으로 읽을 수 없다.")
    cost = pd.to_numeric(log["cost"], errors="coerce")
    prob = pd.to_numeric(log["prob"], errors="coerce")
    if cost.isna().any() or (cost < 0).any():
        raise SystemExit("cost는 0 이상의 숫자여야 한다.")
    if prob.isna().any() or (~prob.between(0, 1)).any():
        raise SystemExit("prob는 0~1 숫자여야 한다.")
    if log["assignment_id"].astype(str).duplicated().any():
        raise SystemExit("assignment_id가 중복되었다.")
    key = ["week", "category", "key", "country", "placement"]
    dup = int(log.duplicated(key).sum())
    if dup:
        raise SystemExit(f"로그 유일키 중복이 {dup}건 있다: {key}")


def build_log(assignment: pd.DataFrame, note: str) -> pd.DataFrame:
    """배정 계획을 로그 스키마 모양으로 바꾼다."""
    missing = [c for c in REQUIRED if c not in assignment.columns]
    if missing:
        raise SystemExit(f"배정 CSV에 필요한 열이 없다: {missing}")

    log = assignment.copy()
    log["cost"] = 0.0
    log["compliant"] = False
    log["notes"] = note
    log = log[LOG_COLS].sort_values(["week", "country", "category", "key"]).reset_index(drop=True)
    validate_log(log)
    return log


def main(week: str, note: str, csv_path: Path | None = None,
         upload: bool = False, force: bool = False,
         out_path: Path | None = None) -> Path:
    target = pd.Timestamp(week)
    if upload and not csv_path:
        raise SystemExit("실제 로그 업로드는 --csv <경로>와 함께 실행한다. 모의 로그는 올리지 않는다.")
    if csv_path:
        if not csv_path.exists():
            raise SystemExit(f"로그 CSV가 없다: {csv_path}")
        log = pd.read_csv(csv_path, encoding="utf-8-sig")
        validate_log(log)
        if set(pd.to_datetime(log["week"]).dt.date) != {target.date()}:
            raise SystemExit(f"로그 CSV의 week가 --week {target.date()}와 다르다.")
        out = csv_path
    else:
        assignment_path = PROCESSED / f"promo_assignment_{target.date()}.csv"
        if not assignment_path.exists():
            raise SystemExit(
                f"배정 CSV가 없다: {assignment_path}\n"
                f"먼저 `python -m src.assign --week {target.date()} --seed 42`를 실행한다.")
        assignment = pd.read_csv(assignment_path, encoding="utf-8-sig")
        log = build_log(assignment, note=note)
        out = Path(out_path) if out_path else PROCESSED / f"promo_log_{target.date()}.csv"
        if out.exists() and not force:
            raise SystemExit(
                f"로그 CSV가 이미 있다: {out}\n"
                "집행 후 갱신한 로그를 덮어쓰지 않는다. 새로 만들려면 --force를 붙인다.")
        log.to_csv(out, index=False, encoding="utf-8-sig")

    counts = log["arm"].value_counts()
    print(f"{target.date()} 로그 {len(log)}행 -> {out}")
    print(f"  treatment {int(counts.get('treatment', 0))} / control {int(counts.get('control', 0))}")
    if not csv_path:
        print(f"  집행 전제: cost=0, compliant=False, notes='{note}'")
    if upload:
        upload_promo_log(log)
        print("  Supabase promo_log 업로드 완료")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="배정 CSV에서 모의 프로모션 로그 생성")
    parser.add_argument("--week", required=True, help="배정 주 YYYY-MM-DD")
    parser.add_argument("--note", default="모의 리허설(집행 없음)",
                        help="로그 비고 (기본: 모의 리허설)")
    parser.add_argument("--csv", type=Path, default=None,
                        help="집행 후 갱신한 로그 CSV (없으면 배정 CSV에서 새로 만든다)")
    parser.add_argument("--upload", action="store_true",
                        help="Supabase promo_log에 upsert (service 키 필요, --csv 필수)")
    parser.add_argument("--force", action="store_true",
                        help="기존 로그 CSV를 덮어쓴다(실험 중에는 쓰지 않는다)")
    parser.add_argument("--out", type=Path, default=None,
                        help="출력 경로 (기본: data/processed/promo_log_<주>.csv)")
    args = parser.parse_args()
    main(args.week, args.note, args.csv, args.upload, args.force, args.out)
