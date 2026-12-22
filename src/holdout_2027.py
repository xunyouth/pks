"""2027 상반기 독립 홀드아웃 평가.

실행:
    python -m src.holdout_2027           # 사전 등록 시험 1회 실행
    python -m src.holdout_2027 --force   # 공개한 결과의 재현·형식 수정용

산출물:
    reports/model/holdout_2027.md
    data/processed/holdout_2027_metrics.csv

사전 등록:
    references/holdout_2027_protocol.md (2026-12-17 동결)

종료 코드:
    0 통과, 1 미달, 2 실행 불가(기간 미완·모델 변경·표본 부족·결과 존재)
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

from src.calibrate import ece
from src.drift import bootstrap_ci
from src.features import build_enriched_data, build_matrix, load_raw_data
from src.modeling import band_of, predict_prob
from src.monitor import md_table

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
FROZEN_MODEL = ROOT / "models" / "frozen" / "stay_rf_v3_calibrated_2026-12-17.joblib"
FALLBACK_MODEL = ROOT / "models" / "stay_rf_v3_calibrated.joblib"
MODEL_SHA256 = "28efa485ed1583d2646714290922fc6c05e427ff5bc4c6bd00e4f2b90a09f0fa"

TEST_START = pd.Timestamp("2027-01-03")
TEST_END = pd.Timestamp("2027-06-27")
MIN_ROWS = 800
BASELINE_AUC = 0.8926
AUC_FLOOR = round(BASELINE_AUC - 0.02, 4)  # 0.8726
ECE_CEIL = 0.05
BAND_ORDER = ("안정", "경계", "위험")

REPORT = REPORTS / "model" / "holdout_2027.md"
METRICS_CSV = PROCESSED / "holdout_2027_metrics.csv"


def fail(message: str) -> None:
    """실행 불가 사유를 남기고 종료 코드 2로 끝낸다."""
    print(message)
    raise SystemExit(2)


def sha256_file(path: Path) -> str:
    """파일 바이트 전체의 SHA256. 모델 동결 여부를 확인한다."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_model() -> tuple[Path, str]:
    """동결 모델 경로와 설명. 해시가 다르면 시험을 진행하지 않는다."""
    for path, label in ((FROZEN_MODEL, "동결 사본"),
                        (FALLBACK_MODEL, "현재 운영 파일")):
        if not path.exists():
            continue
        if sha256_file(path) == MODEL_SHA256:
            return path, label
        if path == FROZEN_MODEL:
            fail(f"동결 사본의 SHA256이 기록과 다르다: {path}\n"
                 "`references/holdout_2027_protocol.md` §2를 확인한다.")
    fail("동결 모델과 SHA256이 같은 파일이 없다. "
         "`models/frozen/stay_rf_v3_calibrated_2026-12-17.joblib` 또는 "
         "해시가 같은 운영 파일이 필요하다.")


def expected_weeks(start: pd.Timestamp = TEST_START,
                   end: pd.Timestamp = TEST_END) -> list[pd.Timestamp]:
    """사전 등록한 시험 주 목록(일요일, 7일 간격)."""
    return list(pd.date_range(start=start, end=end, freq="7D"))


def window_status(weeks) -> tuple[list[pd.Timestamp], bool]:
    """빠진 시험 주와 시험 기간 완료 여부."""
    present = {pd.Timestamp(w).normalize() for w in weeks}
    missing = [w for w in expected_weeks() if w not in present]
    return missing, not missing


def load_test_data() -> tuple[pd.DataFrame, str]:
    """원본 TSV에서 정답이 확정된 2027 상반기 행만 만든다."""
    required = [RAW_DIR / "all-weeks-global.tsv", RAW_DIR / "all-weeks-countries.tsv"]
    missing_files = [p.name for p in required if not p.exists()]
    if missing_files:
        fail(f"원본 TSV가 없다: {', '.join(missing_files)}. `python -m src.fetch_raw`를 먼저 실행한다.")

    g_raw, c_raw = load_raw_data(RAW_DIR)
    df = build_enriched_data(g_raw, c_raw, drop_last_week=True)
    df["week"] = pd.to_datetime(df["week"])

    missing, ready = window_status(df["week"].unique())
    if not ready:
        latest = df["week"].max().date()
        shown = ", ".join(str(w.date()) for w in missing[:3])
        more = f" 외 {len(missing) - 3}주" if len(missing) > 3 else ""
        fail(f"시험 기간이 아직 끝나지 않았다. 빠진 주 {len(missing)}개({shown}{more}), "
             f"최신 정답 주 {latest}.\n"
             "2027-06-27 주의 정답이 확정되는 2027-07-04 주 원본이 들어온 뒤 실행한다.")

    test = df[(df["week"] >= TEST_START) & (df["week"] <= TEST_END)].copy()
    if len(test) < MIN_ROWS:
        fail(f"시험 표본이 {len(test)}행으로 최소 {MIN_ROWS}행에 못 미친다. 판정하지 않는다.")
    test = test.sort_values(["week", "category", "weekly_rank"]).reset_index(drop=True)
    return test, "원본 TSV 재계산"


def evaluate(df: pd.DataFrame, bundle: dict) -> pd.DataFrame:
    """동결 bundle로 확률과 구간을 계산해 평가용 표를 만든다."""
    matrix = build_matrix(df, bundle)
    prob = predict_prob(bundle, matrix)
    out = df.copy()
    out["prob"] = prob
    out["stay"] = out["stay"].astype(int)
    out["band"] = [band_of(p) for p in prob]
    return out


def overall_metrics(df: pd.DataFrame) -> dict:
    """한 묶음의 분류·보정 지표. 한 클래스뿐이면 AUC는 계산하지 않는다."""
    y = df["stay"].to_numpy(dtype=int)
    prob = df["prob"].to_numpy(dtype=float)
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
        row = {"주": week.date()}
        row.update(overall_metrics(g))
        rows.append(row)
    return pd.DataFrame(rows)


def band_metrics(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for label in BAND_ORDER:
        g = df[df["band"] == label]
        rows.append({
            "구간": label, "행 수": int(len(g)),
            "실제 잔류율": float(g["stay"].mean()) if len(g) else np.nan,
        })
    return pd.DataFrame(rows)


def judge(auc: float, ece_value: float) -> tuple[str, list[str]]:
    """사전 등록 기준(AUC >= 0.8726, ECE <= 0.05)으로 판정한다."""
    if np.isnan(auc):
        return "판정 불가", ["AUC를 계산할 수 없다. 두 클래스가 모두 있는지 확인한다."]
    reasons = []
    if auc < AUC_FLOOR:
        reasons.append(f"ROC-AUC {auc:.4f} < 기준 {AUC_FLOOR:.4f}")
    if ece_value > ECE_CEIL:
        reasons.append(f"ECE {ece_value:.4f} > 기준 {ECE_CEIL:.2f}")
    return ("통과" if not reasons else "미달"), reasons


def band_order_ok(bands: pd.DataFrame) -> bool | None:
    """안정 > 경계 > 위험 순서가 유지되는지. 빈 구간이 있으면 확인 불가(None)."""
    rates = dict(zip(bands["구간"], bands["실제 잔류율"]))
    if any(pd.isna(rates.get(label)) for label in BAND_ORDER):
        return None
    return bool(rates["안정"] > rates["경계"] > rates["위험"])


def _fmt(value: float, spec: str = ".4f") -> str:
    return "-" if pd.isna(value) else format(value, spec)


def _ci_text(ci: dict[str, tuple[float, float]], key: str) -> str:
    lo, hi = ci.get(key, (np.nan, np.nan))
    return "-" if np.isnan(lo) else f"{lo:.4f}~{hi:.4f}"


def write_report(df: pd.DataFrame, overall: dict, weekly: pd.DataFrame,
                 bands: pd.DataFrame, ci: dict[str, tuple[float, float]],
                 verdict: str, reasons: list[str], order_ok: bool | None,
                 model_path: Path, model_note: str, source: str
                 ) -> tuple[Path, Path]:
    first, last = df["week"].min().date(), df["week"].max().date()
    checked = pd.DataFrame([
        {"지표": "ROC-AUC", "값": _fmt(overall["ROC-AUC"]),
         "95% CI": _ci_text(ci, "ROC-AUC"), "사전 기준": f">= {AUC_FLOOR:.4f}"},
        {"지표": "ECE", "값": _fmt(overall["ECE"]),
         "95% CI": _ci_text(ci, "ECE"), "사전 기준": f"<= {ECE_CEIL:.2f}"},
        {"지표": "Brier", "값": _fmt(overall["Brier"]),
         "95% CI": _ci_text(ci, "Brier"), "사전 기준": "참고"},
        {"지표": "정확도", "값": _fmt(overall["정확도"], ".1%"),
         "95% CI": "-", "사전 기준": "참고"},
    ])
    band_note = {True: "유지", False: "흐트러짐", None: "확인 불가"}[order_ok]
    lines = [
        "# 2027 상반기 독립 홀드아웃 결과",
        "",
        "- 사전 등록: `references/holdout_2027_protocol.md` (2026-12-17 동결)",
        f"- 동결 모델: `{model_path.relative_to(ROOT).as_posix()}` ({model_note})",
        f"- 모델 SHA256: `{MODEL_SHA256}`",
        f"- 시험 구간: {first} ~ {last} ({df['week'].nunique()}주, {len(df)}행)",
        f"- 정답 출처: {source}",
        f"- 실행일: {pd.Timestamp.today().date()}",
        "",
        f"## 1. 판정: {verdict}",
        "",
    ]
    if reasons:
        lines += [f"- {r}" for r in reasons]
    else:
        lines.append("- 사전 등록 기준을 모두 충족했다.")
    lines += [
        f"- 구간 순서(안정 > 경계 > 위험): {band_note}",
        "",
        "## 2. 전체 지표",
        "",
        md_table(checked),
        "",
        f"- 실제 잔류율: {_fmt(overall['실제 잔류율'], '.1%')}",
        "- 판정은 사전 등록대로 점 추정으로 한다. 95% CI는 주 단위 블록 부트스트랩 200회"
        "(seed 42) 결과이며 참고값이다.",
        "",
        "## 3. 구간별 실제 잔류율",
        "",
        md_table(bands, {"실제 잔류율": ".1%"}),
        "",
        "## 4. 주별 지표",
        "",
        md_table(weekly, {"실제 잔류율": ".1%", "ROC-AUC": ".3f", "Brier": ".3f",
                          "ECE": ".3f", "정확도": ".1%"}),
        "",
        "## 5. 해석과 한계",
        "",
        "- 이 시험은 2026-12-17에 동결한 모델과 규칙으로 한 번만 실행한 결과다.",
        "- 확률은 개입 없는 자연 잔류 확률이며 프로모션 인과 효과와는 별개다.",
        "- 한 창의 결과이므로 모든 미래 구간의 성능을 보장하지 않는다.",
        "- 미달이면 `python -m src.calibrate` 재보정 또는 모델 재검토로 넘긴다. "
        "같은 2027 상반기 창을 다시 시험해 개선 근거로 쓰지 않는다.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    weekly.to_csv(METRICS_CSV, index=False, encoding="utf-8-sig")
    return REPORT, METRICS_CSV


def main(force: bool = False) -> tuple[Path, str]:
    if REPORT.exists() and not force:
        fail(f"{REPORT.name}가 이미 있다. 사전 등록 결과는 덮어쓰지 않는다.\n"
             "형식·오류를 고쳐 다시 만들 때만 `--force`를 쓴다.")
    model_path, model_note = resolve_model()
    df, source = load_test_data()
    bundle = joblib.load(model_path)
    if bundle.get("calibrator") is None:
        fail("동결 모델에 Platt 보정기가 없다. bundle 구성을 확인한다.")

    scored = evaluate(df, bundle)
    overall = overall_metrics(scored)
    weekly = weekly_metrics(scored)
    bands = band_metrics(scored)
    ci = bootstrap_ci(scored)
    verdict, reasons = judge(overall["ROC-AUC"], overall["ECE"])
    if verdict == "판정 불가":
        fail(" / ".join(reasons))
    report, csv_path = write_report(scored, overall, weekly, bands, ci,
                                    verdict, reasons, band_order_ok(bands),
                                    model_path, model_note, source)

    print(f"{TEST_START.date()}~{TEST_END.date()} 독립 홀드아웃 "
          f"({scored['week'].nunique()}주, {len(scored)}행)")
    print(f"  모델: {model_path.name} ({model_note})")
    print(f"  ROC-AUC {_fmt(overall['ROC-AUC'])} (95% CI {_ci_text(ci, 'ROC-AUC')}) "
          f"/ ECE {_fmt(overall['ECE'])} (95% CI {_ci_text(ci, 'ECE')})")
    print(f"  판정: {verdict}")
    for r in reasons:
        print(f"  - {r}")
    print(f"  리포트: {report}")
    print(f"  주별 지표: {csv_path}")
    return report, verdict


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="2027 상반기 독립 홀드아웃 평가")
    parser.add_argument("--force", action="store_true",
                        help="이미 만든 결과 리포트를 덮어쓴다(재현·형식 수정용)")
    args = parser.parse_args()
    _, result = main(force=args.force)
    raise SystemExit(0 if result == "통과" else 1)
