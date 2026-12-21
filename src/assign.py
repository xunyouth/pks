"""경계 후보를 작품×국가 단위로 1:1 무작위 배정한다.

실행:
    python -m src.assign                         # 최신 promo_targets CSV
    python -m src.assign --week 2026-12-06
    python -m src.assign --week 2026-12-06 --seed 42

입력:
    data/processed/promo_targets_<날짜>.csv
    data/raw/all-weeks-countries.tsv

산출물:
    data/processed/promo_assignment_<날짜>.csv

배정은 작품·카테고리·확률 구간으로 층화한다. 주당 경계 후보가 10개 안팎이라
국가별 정확한 1:1은 불가능하므로, 작품 안에서 국가를 절반씩 나누고 국가는
분석에서 통제한다. 이 파일은 배정 계획이며, 집행 결과(compliant·cost)는
`references/promo_log_schema.md`의 로그에 남긴다.
"""
from __future__ import annotations

import argparse
import random
import re
from pathlib import Path

import pandas as pd

from src.features import add_canonical_key, normalize_text

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
PROB_BINS = [0.3, 0.4, 0.5, 0.6, 0.7]
PROB_LABELS = ["0.3~0.4", "0.4~0.5", "0.5~0.6", "0.6~0.7"]
PLACEMENTS = ["home_slot", "local_push", "global_sns", "home_slot+local_push"]
DEFAULT_PLACEMENT = "home_slot+local_push"


def latest_targets_path() -> Path:
    weeks = []
    for path in PROCESSED.glob("promo_targets_*.csv"):
        m = re.fullmatch(r"promo_targets_(\d{4}-\d{2}-\d{2})\.csv", path.name)
        if m:
            weeks.append(pd.Timestamp(m.group(1)))
    if not weeks:
        raise SystemExit("후보 CSV가 없다. 먼저 `python -m src.targets`를 실행한다.")
    return PROCESSED / f"promo_targets_{max(weeks).date()}.csv"


def load_targets(path: Path) -> pd.DataFrame:
    if not path.exists():
        m = re.fullmatch(r"promo_targets_(\d{4}-\d{2}-\d{2})\.csv", path.name)
        hint = f"\n먼저 `python -m src.targets --week {m.group(1)}`를 실행한다." if m else ""
        raise SystemExit(f"후보 CSV가 없다: {path}{hint}")
    df = pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False)
    df["week"] = pd.to_datetime(df["week"])
    df["season_title"] = df["season_title"].astype(str).replace("N/A", "")
    df["key"] = df["season_title"].where(df["season_title"].ne(""), df["show_title"])
    df["key_norm"] = normalize_text(df["key"])
    df["cat2"] = df["category"].str.split(" ").str[0]
    df["prob_bin"] = pd.cut(df["prob"], bins=PROB_BINS, labels=PROB_LABELS,
                            include_lowest=True).astype(str)
    return df


def load_country_pairs(week: pd.Timestamp) -> pd.DataFrame:
    path = RAW / "all-weeks-countries.tsv"
    if not path.exists():
        raise SystemExit(f"국가 원본이 없다: {path}")
    c = pd.read_csv(path, sep="\t")
    c["week"] = pd.to_datetime(c["week"])
    c = c[c["week"] == week].copy()
    if c.empty:
        raise SystemExit(f"{week.date()} 주 국가 파일이 없다.")
    c = add_canonical_key(c)
    pairs = (c[["week", "cat2", "key_norm", "country_iso2"]]
             .rename(columns={"country_iso2": "country"})
             .dropna(subset=["key_norm", "country"])
             .drop_duplicates(["week", "cat2", "key_norm", "country"]))
    return pairs


def make_assignment(targets: pd.DataFrame, pairs: pd.DataFrame,
                    seed: int = 42, placement: str = DEFAULT_PLACEMENT) -> pd.DataFrame:
    """작품·카테고리·확률 구간 층화 1:1 배정.

    경계 후보가 주당 10개 안팎이라 국가별로 정확한 1:1을 맞출 수 없다.
    작품 안에서 국가를 절반씩 나눠 처치·대조를 비교하고, 국가는 분석에서
    고정효과로 통제한다.
    """
    if placement not in PLACEMENTS:
        raise SystemExit(f"placement 값이 올바르지 않습니다: {placement}")
    work = targets[["week", "category", "cat2", "key", "key_norm",
                    "show_title", "season_title", "prob", "model_version"]]
    rows = work.merge(pairs, on=["week", "cat2", "key_norm"], how="inner")
    if rows.empty:
        raise SystemExit("후보 작품이 국가 Top10 파일과 하나도 연결되지 않았다.")
    rows["prob_bin"] = pd.cut(rows["prob"], bins=PROB_BINS, labels=PROB_LABELS,
                              include_lowest=True).astype(str)

    rng = random.Random(seed)
    arms = []
    for _, idx in rows.groupby(["category", "key_norm", "prob_bin"], sort=False).groups.items():
        ids = list(idx)
        rng.shuffle(ids)
        if len(ids) == 1:
            arms.append((ids[0], "treatment" if rng.random() < 0.5 else "control"))
            continue
        n_treat = len(ids) // 2
        if len(ids) % 2 == 1 and rng.random() < 0.5:
            n_treat += 1
        arms.extend((i, "treatment") for i in ids[:n_treat])
        arms.extend((i, "control") for i in ids[n_treat:])
    arm_map = dict(arms)
    rows["arm"] = rows.index.map(arm_map)
    rows["placement"] = placement
    rows["assigned_at"] = pd.Timestamp.now().floor("s")
    rows["assignment_id"] = (
        rows["week"].dt.date.astype(str) + "|" + rows["country"] + "|"
        + rows["category"] + "|" + rows["key_norm"] + "|" + rows["placement"])
    rows = rows.sort_values(["country", "category", "prob_bin", "arm", "key_norm"])

    cols = ["assignment_id", "week", "category", "key", "key_norm", "country",
            "arm", "placement", "assigned_at", "prob", "model_version",
            "show_title", "season_title"]
    return rows[cols].reset_index(drop=True)


def main(week: str | None = None, targets_path: str | None = None,
         seed: int = 42, placement: str = DEFAULT_PLACEMENT,
         force: bool = False, out_path: Path | None = None) -> Path:
    if targets_path:
        path = Path(targets_path)
    elif week:
        path = PROCESSED / f"promo_targets_{pd.Timestamp(week).date()}.csv"
    else:
        path = latest_targets_path()

    targets = load_targets(path)
    if targets["week"].nunique() != 1:
        raise SystemExit("후보 CSV에 여러 주가 섞여 있다. 주별 파일을 따로 쓴다.")
    target_week = pd.Timestamp(targets["week"].iloc[0])
    pairs = load_country_pairs(target_week)
    assignment = make_assignment(targets, pairs, seed=seed, placement=placement)

    out = Path(out_path) if out_path else PROCESSED / f"promo_assignment_{target_week.date()}.csv"
    if out.exists() and not force:
        raise SystemExit(
            f"배정 CSV가 이미 있다: {out}\n"
            "기존 배정의 arm을 덮어쓰지 않는다. 새 배정이 필요하면 --force를 붙인다.")
    assignment.to_csv(out, index=False, encoding="utf-8-sig")

    counts = assignment["arm"].value_counts()
    print(f"{target_week.date()} 배정 {len(assignment)}행 -> {out}")
    print(f"  treatment {int(counts.get('treatment', 0))} / control {int(counts.get('control', 0))}")
    print(f"  작품 {assignment['key_norm'].nunique()}개 × 국가 {assignment['country'].nunique()}개 · {placement}")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="경계 후보 작품×국가 1:1 배정")
    parser.add_argument("--week", default=None, help="YYYY-MM-DD (기본: 최신 후보 CSV)")
    parser.add_argument("--targets", default=None, help="후보 CSV 경로")
    parser.add_argument("--seed", type=int, default=42, help="무작위 배정 시드")
    parser.add_argument("--placement", default=DEFAULT_PLACEMENT,
                        choices=PLACEMENTS)
    parser.add_argument("--force", action="store_true",
                        help="기존 배정 CSV를 덮어쓴다(실험 중에는 쓰지 않는다)")
    parser.add_argument("--out", type=Path, default=None,
                        help="출력 경로 (기본: data/processed/promo_assignment_<주>.csv)")
    args = parser.parse_args()
    main(args.week, args.targets, args.seed, args.placement, args.force, args.out)
