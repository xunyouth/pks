"""주간 채점 확률의 시간 경과 성능(드리프트)을 정답이 확정된 주로 점검한다.

실행:
    python -m src.drift                    # 최신 채점 주, 정답 확정 최근 12주
    python -m src.drift --weeks 8          # 최근 8주만
    python -m src.drift --week 2026-12-13  # 특정 주까지
    python -m src.drift --stored           # 저장된 정답 CSV 강제 사용
    python -m src.drift --strict           # 운영 기준 위반 시 종료 코드 1

산출물:
    reports/model/drift_<기준 주>.md
    data/processed/drift_metrics_<기준 주>.csv

종료 코드:
    0 정상, 1 --strict에서 운영 기준 위반, 2 평가할 주가 없음

기준값:
    AUC 하한 = 검증 2026 AUC 0.8926 - 0.02, ECE 하한 = 0.05
    (reports/planning/next_cycle_plan.md §2 운영 성공 기준, reports/model/model_calibration.md)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

from src.calibrate import ece
from src.features import add_key, build_enriched_data, load_raw_data
from src.monitor import available_weeks, md_table, score_path

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
LABELED = PROCESSED / "top10_global_labeled.csv"

BASELINE = {"ROC-AUC": 0.8926, "ECE": 0.0263}  # 검증 2026, 보정 모델
LIMITS = {"ROC-AUC": 0.02, "ECE": 0.05}        # 하락 허용폭 / 절대 상한
MIN_ROWS = 200                                  # 이보다 적으면 판정을 보류한다
BOOT_REPS = 200                                 # 주 단위 블록 부트스트랩 반복
SEED = 42
BAND_REF = {"안정": 0.899, "경계": 0.415, "위험": 0.114}  # holdout_2026.md 시험 2026


def load_labels(stored: bool = False) -> tuple[pd.DataFrame, str]:
    """정답(stay)이 붙은 주별 데이터와 출처 이름.

    원본 TSV가 있으면 최신 주까지 다시 계산한다(저장된 CSV보다 한 주 앞선다).
    원본이 없거나 stored면 저장된 정답 CSV를 쓴다.
    """
    cols = ["week", "category", "show_title", "season_title", "key", "stay"]
    raw_dir = ROOT / "data" / "raw"
    has_raw = (raw_dir / "all-weeks-global.tsv").exists() and (
        raw_dir / "all-weeks-countries.tsv").exists()
    if has_raw and not stored:
        g_raw, c_raw = load_raw_data(raw_dir)
        df = build_enriched_data(g_raw, c_raw, drop_last_week=True)
        df["week"] = pd.to_datetime(df["week"])
        return df[cols].copy(), "원본 TSV 재계산"
    df = pd.read_csv(LABELED, encoding="utf-8-sig", usecols=cols, parse_dates=["week"])
    return df, f"저장된 {LABELED.name}"


def read_scores(path: Path) -> pd.DataFrame:
    """채점 CSV를 읽는다. 시즌 표기의 빈 값은 그대로 두어 key가 작품명으로 떨어지게 한다."""
    df = pd.read_csv(path, encoding="utf-8-sig")
    df["week"] = pd.to_datetime(df["week"])
    return df


def build_eval(week: str | None = None, weeks: int = 12,
               stored: bool = False) -> tuple[pd.DataFrame, pd.Timestamp,
                                               list[pd.Timestamp], str]:
    """채점 CSV와 정답을 붙여 평가용 데이터를 만든다.

    정답은 한 주 늦게 확정되므로 최신 채점 주는 아직 평가할 수 없다.
    그런 주는 missing으로 돌려 리포트에 남긴다.
    """
    scored = [w for w in available_weeks() if week is None or w <= pd.Timestamp(week)]
    if not scored:
        raise SystemExit("채점 CSV가 없다. 먼저 `python -m src.score_latest`를 실행한다.")
    target = scored[-1]

    scores = pd.concat([read_scores(score_path(w)) for w in scored], ignore_index=True)
    scores = add_key(scores)[["week", "category", "key", "show_title", "season_title",
                              "prob", "band", "model_version"]]

    labels, source = load_labels(stored)
    # 작품 식별은 표기 원문 key로 맞춘다. key_norm은 이력 계산용이라 여기서 쓰지 않는다.
    eval_df = scores.merge(labels[["week", "category", "key", "stay"]],
                           on=["week", "category", "key"], how="inner",
                           validate="one_to_one")
    if eval_df.empty:
        raise SystemExit("정답이 확정된 채점 주가 없다. 다음 주 원본이 들어온 뒤 다시 실행한다.")

    missing = sorted(set(scores["week"]) - set(eval_df["week"]))
    keep_weeks = sorted(eval_df["week"].unique())[-weeks:]
    eval_df = eval_df[eval_df["week"].isin(keep_weeks)].copy()
    eval_df["stay"] = eval_df["stay"].astype(int)
    return (eval_df.sort_values(["week", "category"]).reset_index(drop=True),
            target, missing, source)


def metrics(y: pd.Series, prob: pd.Series) -> dict:
    """한 묶음의 분류·보정 지표. 한 클래스뿐이면 AUC는 계산하지 않는다."""
    y = np.asarray(y, dtype=int)
    prob = np.asarray(prob, dtype=float)
    out = {"행 수": int(len(y)), "실제 잔류율": float(y.mean()) if len(y) else np.nan,
           "ROC-AUC": np.nan, "Brier": np.nan, "ECE": np.nan, "정확도": np.nan}
    if len(y) == 0:
        return out
    if len(np.unique(y)) > 1:
        out["ROC-AUC"] = float(roc_auc_score(y, prob))
    out["Brier"] = float(brier_score_loss(y, prob))
    out["ECE"] = float(ece(prob, y))
    out["정확도"] = float(((prob >= 0.5).astype(int) == y).mean())
    return out


def weekly_metrics(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for week, g in df.groupby("week", sort=True):
        row = {"주": week.date(), "모델": ", ".join(sorted(g["model_version"].unique()))}
        row.update(metrics(g["stay"], g["prob"]))
        rows.append(row)
    return pd.DataFrame(rows)


def band_metrics(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label, ref in BAND_REF.items():
        g = df[df["band"] == label]
        actual = float(g["stay"].mean()) if len(g) else np.nan
        rows.append({
            "구간": label, "행 수": int(len(g)), "실제 잔류율": actual,
            "검증 2026": ref, "차이": actual - ref if len(g) else np.nan,
        })
    order = {"안정": 0, "경계": 1, "위험": 2}
    return pd.DataFrame(rows).sort_values("구간", key=lambda s: s.map(order))


def bootstrap_ci(df: pd.DataFrame, reps: int = BOOT_REPS,
                 seed: int = SEED) -> dict[str, tuple[float, float]]:
    """주 단위 블록 부트스트랩 95% CI. 같은 주 안의 상관을 깨지 않는다."""
    weeks = sorted(df["week"].unique())
    if len(weeks) < 2:
        return {}
    groups = {w: g for w, g in df.groupby("week")}
    rng = np.random.default_rng(seed)
    aucs, eces, briers = [], [], []
    for _ in range(reps):
        pick = rng.integers(0, len(weeks), size=len(weeks))
        sample = pd.concat([groups[weeks[i]] for i in pick], ignore_index=True)
        y = sample["stay"].to_numpy(dtype=int)
        prob = sample["prob"].to_numpy(dtype=float)
        if len(np.unique(y)) > 1:
            aucs.append(float(roc_auc_score(y, prob)))
        eces.append(float(ece(prob, y)))
        briers.append(float(brier_score_loss(y, prob)))

    def interval(values: list[float]) -> tuple[float, float]:
        if not values:
            return (np.nan, np.nan)
        return (float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5)))

    return {"ROC-AUC": interval(aucs), "ECE": interval(eces), "Brier": interval(briers)}


def judge(overall: dict, ci: dict[str, tuple[float, float]] | None = None,
          min_rows: int = MIN_ROWS) -> tuple[str, list[str]]:
    """운영 기준 대비 판정. 표본이 적으면 보류, CI가 기준을 포함하면 주의."""
    if overall["행 수"] < min_rows:
        return "보류", [f"표본 {overall['행 수']}행 < 기준 {min_rows}행. 다음 주에 다시 판정한다."]
    auc_floor = BASELINE["ROC-AUC"] - LIMITS["ROC-AUC"]
    auc_breach = (not np.isnan(overall["ROC-AUC"])) and overall["ROC-AUC"] < auc_floor
    ece_breach = overall["ECE"] > LIMITS["ECE"]
    if not (auc_breach or ece_breach):
        return "정상", []

    ci = ci or {}
    auc_lo, auc_hi = ci.get("ROC-AUC", (np.nan, np.nan))
    ece_lo, ece_hi = ci.get("ECE", (np.nan, np.nan))
    issues = []
    if auc_breach:
        issues.append(f"ROC-AUC {overall['ROC-AUC']:.4f} < 하한 {auc_floor:.4f} "
                      f"(95% CI {_fmt(auc_lo)}~{_fmt(auc_hi)})")
    if ece_breach:
        issues.append(f"ECE {overall['ECE']:.4f} > 상한 {LIMITS['ECE']:.2f} "
                      f"(95% CI {_fmt(ece_lo)}~{_fmt(ece_hi)})")
    certain = (auc_breach and not np.isnan(auc_hi) and auc_hi < auc_floor) or \
              (ece_breach and not np.isnan(ece_lo) and ece_lo > LIMITS["ECE"])
    if certain:
        return "악화", issues
    return "주의", issues + ["점 추정은 기준을 넘지만 95% CI가 기준을 포함한다. 다음 주와 함께 판단한다."]



def write_report(target: pd.Timestamp, df: pd.DataFrame, overall: dict,
                 weekly: pd.DataFrame, bands: pd.DataFrame,
                 verdict: str, issues: list[str],
                 missing: list[pd.Timestamp], source: str,
                 ci: dict[str, tuple[float, float]] | None = None) -> tuple[Path, Path]:
    ci = ci or {}
    first, last = df["week"].min().date(), df["week"].max().date()
    versions = ", ".join(sorted(df["model_version"].unique()))
    auc_floor = BASELINE["ROC-AUC"] - LIMITS["ROC-AUC"]
    checks = pd.DataFrame([
        {"지표": "ROC-AUC", "운영 기준": f">= {auc_floor:.4f}",
         "현재": _fmt(overall["ROC-AUC"]), "95% CI": _ci_text(ci, "ROC-AUC"),
         "판정": _pass(overall["ROC-AUC"], auc_floor, "min")},
        {"지표": "ECE", "운영 기준": f"<= {LIMITS['ECE']:.2f}",
         "현재": _fmt(overall["ECE"]), "95% CI": _ci_text(ci, "ECE"),
         "판정": _pass(overall["ECE"], LIMITS["ECE"], "max")},
        {"지표": "Brier", "운영 기준": "참고", "현재": _fmt(overall["Brier"]),
         "95% CI": _ci_text(ci, "Brier"), "판정": "-"},
        {"지표": "정확도", "운영 기준": "참고", "현재": _fmt(overall["정확도"], ".1%"),
         "95% CI": "-", "판정": "-"},
    ])
    missing_text = (
        "- 정답 미확정 주(다음 원본이 들어오면 평가): "
        + ", ".join(str(w.date()) for w in missing)
        if missing else "- 정답 미확정 주: 없음"
    )
    lines = [
        f"# 모델 드리프트 점검: {target.date()} 기준",
        "",
        f"- 평가 구간: {first} ~ {last} ({df['week'].nunique()}주, {len(df)}행)",
        f"- 모델: `{versions}`",
        f"- 정답 출처: {source}",
        "- 정답은 한 주 늦게 확정되므로, 최신 채점 주는 다음 점검에서 평가된다.",
        missing_text,
        "",
        "## 1. 운영 기준 대비",
        "",
        md_table(checks),
        "",
        f"- 기준값: 검증 2026 AUC {BASELINE['ROC-AUC']:.4f}, ECE {BASELINE['ECE']:.4f} "
        "(`reports/model/model_calibration.md`). 허용폭은 `reports/planning/next_cycle_plan.md` §2를 따른다.",
        f"- 95% CI는 주 단위 블록 부트스트랩 {BOOT_REPS}회(seed {SEED}) 결과다. "
        "주간 표본이 작아 CI가 넓다.",
        "",
        "## 2. 주별 지표",
        "",
        md_table(weekly, {"실제 잔류율": ".1%", "ROC-AUC": ".3f", "Brier": ".3f",
                          "ECE": ".3f", "정확도": ".1%"}),
        "",
        "- 주별 ECE는 40행 안팎이라 변동이 크다. 추세는 전체 판정으로 읽는다.",
        "",
        "## 3. 구간별 실제 잔류율",
        "",
        md_table(bands, {"실제 잔류율": ".1%", "검증 2026": ".1%", "차이": "+.1%"}),
        "",
        "- 검증 2026 참조값은 `reports/model/holdout_2026.md`의 시험 구간 결과다.",
        "",
        f"## 4. 판정: {verdict}",
        "",
    ]
    if issues:
        lines += [f"- {i}" for i in issues]
    else:
        lines.append("- 운영 기준을 넘은 지표가 없다.")
    lines += [
        "",
        "## 5. 다음 행동",
        "",
        "- 악화면 `python -m src.calibrate`로 재보정하고 ECE·AUC를 다시 확인한다.",
        "- 한 번의 위반은 표본 변동일 수 있으니 다음 주 점검과 함께 판단한다.",
        "- 보류면 표본이 쌓인 다음 주에 자동으로 다시 판정된다.",
        "- 확률은 개입 없는 자연 잔류 확률이며, 프로모션 인과 효과와는 별개다.",
    ]
    report = REPORTS / "model" / f"drift_{target.date()}.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    csv_path = PROCESSED / f"drift_metrics_{target.date()}.csv"
    weekly.to_csv(csv_path, index=False, encoding="utf-8-sig")
    return report, csv_path


def _fmt(value: float, spec: str = ".4f") -> str:
    return "-" if np.isnan(value) else format(value, spec)


def _ci_text(ci: dict[str, tuple[float, float]], key: str) -> str:
    lo, hi = ci.get(key, (np.nan, np.nan))
    return "-" if np.isnan(lo) else f"{lo:.4f}~{hi:.4f}"


def _pass(value: float, limit: float, mode: str) -> str:
    if np.isnan(value):
        return "계산 불가"
    ok = value >= limit if mode == "min" else value <= limit
    return "통과" if ok else "위반"


def main(week: str | None = None, weeks: int = 12, stored: bool = False,
         strict: bool = False) -> Path:
    df, target, missing, source = build_eval(week, weeks, stored)
    overall = metrics(df["stay"], df["prob"])
    weekly = weekly_metrics(df)
    bands = band_metrics(df)
    ci = bootstrap_ci(df)
    verdict, issues = judge(overall, ci)
    report, csv_path = write_report(target, df, overall, weekly, bands,
                                    verdict, issues, missing, source, ci)

    print(f"{target.date()} 기준 드리프트 ({len(df)}행, {df['week'].nunique()}주)")
    print(f"  ROC-AUC {_fmt(overall['ROC-AUC'], '.4f')} (95% CI {_ci_text(ci, 'ROC-AUC')}) "
          f"/ ECE {_fmt(overall['ECE'], '.4f')} (95% CI {_ci_text(ci, 'ECE')})")
    print(f"  Brier {_fmt(overall['Brier'], '.4f')}")
    print(f"  판정: {verdict}")
    for i in issues:
        print(f"  - {i}")
    print(f"  리포트: {report}")
    print(f"  주별 지표: {csv_path}")
    if strict and verdict in ("악화", "주의"):
        raise SystemExit(1)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="주간 모델 드리프트 점검")
    parser.add_argument("--week", default=None, help="기준 주 YYYY-MM-DD (기본: 최신 채점 주)")
    parser.add_argument("--weeks", type=int, default=12, help="평가할 최근 주 수 (기본 12)")
    parser.add_argument("--stored", action="store_true",
                        help="원본 대신 저장된 정답 CSV를 쓴다 (원본이 없을 때 기본)")
    parser.add_argument("--strict", action="store_true", help="운영 기준 위반 시 종료 코드 1")
    args = parser.parse_args()
    main(args.week, weeks=args.weeks, stored=args.stored, strict=args.strict)
