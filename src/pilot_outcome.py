"""배정별 국가 단위 잔류 결과(stay_country)를 계산한다.

실행:
    python -m src.pilot_outcome --week 2026-11-29

입력:
    data/processed/promo_assignment_<날짜>.csv
    data/raw/all-weeks-countries.tsv

결과:
    data/processed/pilot_outcomes_<날짜>.csv

결과 정의:
    배정 주 W의 작품이 W+7일 같은 국가 Top 10에 같은 cat2·key_norm으로
    있으면 1, 없으면 0. 다음 주 국가 파일 자체가 없으면 결측으로 둔다.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.features import add_canonical_key, normalize_text

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"


def load_country_rows() -> pd.DataFrame:
    """국가 Top 10에서 (주, 국가, cat2, key_norm) 유일 조합을 만든다."""
    path = RAW / "all-weeks-countries.tsv"
    if not path.exists():
        raise SystemExit(f"국가 원본이 없다: {path}")

    c = pd.read_csv(path, sep="\t")
    c["week"] = pd.to_datetime(c["week"])
    c = add_canonical_key(c)
    c = (c[["week", "country_iso2", "cat2", "key_norm"]]
         .dropna(subset=["country_iso2", "cat2", "key_norm"])
         .drop_duplicates())
    return c


def compute_outcomes(assignments: pd.DataFrame, countries: pd.DataFrame) -> pd.DataFrame:
    """배정 행마다 다음 주 같은 국가의 잔류 여부를 붙인다."""
    a = assignments.copy()
    a["week"] = pd.to_datetime(a["week"])
    a["cat2"] = a["category"].str.split(" ").str[0]
    a["outcome_week"] = a["week"] + pd.Timedelta(days=7)
    if "key_norm" not in a.columns:
        a["key_norm"] = normalize_text(a["key"])

    nxt = countries.rename(columns={"week": "outcome_week"})
    nxt["stay_country"] = 1
    merged = a.merge(
        nxt[["outcome_week", "country_iso2", "cat2", "key_norm", "stay_country"]],
        left_on=["outcome_week", "country", "cat2", "key_norm"],
        right_on=["outcome_week", "country_iso2", "cat2", "key_norm"],
        how="left",
    ).drop(columns=["country_iso2"])

    country_weeks = (countries[["week", "country_iso2"]]
                     .drop_duplicates()
                     .rename(columns={"week": "outcome_week",
                                      "country_iso2": "country"}))
    country_weeks["country_week_present"] = True
    merged = merged.merge(country_weeks, on=["outcome_week", "country"], how="left")

    merged["status"] = np.where(
        merged["country_week_present"].fillna(False), "ok", "missing_country_week")
    merged["stay_country"] = merged["stay_country"].fillna(0).astype(int)
    merged.loc[merged["status"] != "ok", "stay_country"] = pd.NA
    merged["stay_country"] = merged["stay_country"].astype("Int64")

    cols = ["assignment_id", "week", "outcome_week", "category", "key", "key_norm",
            "country", "arm", "placement", "prob", "model_version",
            "stay_country", "status"]
    out = merged[cols].sort_values(["week", "country", "category", "key"]).reset_index(drop=True)

    if out["assignment_id"].duplicated().any():
        raise SystemExit("결과에 assignment_id 중복이 생겼다. 조인 키를 확인한다.")
    if len(out) != len(assignments):
        raise SystemExit(f"행 수가 배정({len(assignments)})과 결과({len(out)})가 다르다.")
    return out


def main(week: str, assignment_path: Path | None = None) -> Path:
    target = pd.Timestamp(week)
    path = assignment_path or PROCESSED / f"promo_assignment_{target.date()}.csv"
    if not path.exists():
        raise SystemExit(
            f"배정 CSV가 없다: {path}\n"
            f"먼저 `python -m src.assign --week {target.date()} --seed 42`를 실행한다.")

    assignments = pd.read_csv(path, encoding="utf-8-sig")
    if pd.to_datetime(assignments["week"]).nunique() != 1:
        raise SystemExit("배정 CSV에 여러 주가 섞여 있다. 주별 파일을 따로 쓴다.")

    countries = load_country_rows()
    out = compute_outcomes(assignments, countries)

    out_path = PROCESSED / f"pilot_outcomes_{target.date()}.csv"
    out.to_csv(out_path, index=False, encoding="utf-8-sig")

    status = out["status"].value_counts()
    ok = out[out["status"] == "ok"]
    print(f"{target.date()} 국가별 결과 {len(out)}행 -> {out_path}")
    print(f"  결측 {int(status.get('missing_country_week', 0))}행 / "
          f"관측 {len(ok)}행, 잔류율 {ok['stay_country'].mean():.1%}")
    print(f"  outcome week 최대 {out['outcome_week'].max().date()}")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="배정별 국가 단위 잔류 결과 계산")
    parser.add_argument("--week", required=True, help="배정 주 YYYY-MM-DD")
    parser.add_argument("--assignment", default=None, help="배정 CSV 경로 (기본: 주별 파일)")
    args = parser.parse_args()
    main(args.week, Path(args.assignment) if args.assignment else None)
