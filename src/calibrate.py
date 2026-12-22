"""v3 모델의 확률 보정과 임계값을 검증하고 운영 bundle을 만든다.

실행:
    python -m src.calibrate

산출물:
    models/stay_rf_v3_calibrated.joblib
    reports/model/model_calibration.md
    reports/figures/calibration_v3.png
    reports/figures/threshold_cost_v3.png
    reports/figures/probability_bands_v3.png

방법:
- 학습 2023-06-18~2025-12-28, 검증 2026-01-04 이후 (시간 순서, 원본 최신 주까지)
- 학습 구간 안에서 TimeSeriesSplit(5) OOF 예측으로 Platt 보정기를 적합
- 검증 구간에서 보정 전후 Brier·LogLoss·ECE와 구간별 실제 잔류율을 비교
"""
from __future__ import annotations

from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (brier_score_loss, f1_score, log_loss,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import TimeSeriesSplit

from src.features import build_enriched_data, build_matrix, load_raw_data

ROOT = Path(__file__).resolve().parents[1]
TRAIN_END = pd.Timestamp("2025-12-28")
RF_PARAMS = dict(n_estimators=500, min_samples_leaf=3, max_features="sqrt",
                 random_state=42, n_jobs=-1)
BAND_EDGES = [0.0, 0.3, 0.7, 1.01]
BAND_NAMES = ["위험(<0.3)", "경계(0.3~0.7)", "안정(>0.7)"]
SOURCE_MODEL = ROOT / "models" / "stay_rf_v3.joblib"
OUT_MODEL = ROOT / "models" / "stay_rf_v3_calibrated.joblib"
REPORT = ROOT / "reports" / "model" / "model_calibration.md"


def load_data() -> pd.DataFrame:
    """원본에서 v3 고도화 데이터를 다시 만들어 검증 재현성을 보장한다."""
    g_raw, c_raw = load_raw_data(ROOT / "data" / "raw")
    df = build_enriched_data(g_raw, c_raw, drop_last_week=True)
    df = df.sort_values(["week", "category", "weekly_rank"]).reset_index(drop=True)
    assert len(df) >= 7240, f"분석 행 수가 부족하다: {len(df)}"
    assert df["week"].min() == pd.Timestamp("2023-06-18")
    assert df["stay"].isin([0, 1]).all()
    return df


def ece(prob: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    """Expected Calibration Error. 구간별 |예측평균-실제비율|의 가중합."""
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(prob, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(prob[m].mean() - y[m].mean())
    return float(total)


def metric_row(name: str, y: np.ndarray, prob: np.ndarray) -> dict:
    pred = (prob >= 0.5).astype(int)
    return {
        "모델": name,
        "ROC-AUC": roc_auc_score(y, prob),
        "Brier": brier_score_loss(y, prob),
        "LogLoss": log_loss(y, prob),
        "ECE": ece(prob, y),
        "정밀도": precision_score(y, pred, zero_division=0),
        "재현율": recall_score(y, pred, zero_division=0),
        "F1": f1_score(y, pred, zero_division=0),
    }


def reliability(prob: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    edges = np.arange(0, 1.01, 0.1)
    idx = np.clip(np.digitize(prob, edges[1:-1]), 0, len(edges) - 2)
    rows = []
    for b in range(len(edges) - 1):
        m = idx == b
        rows.append({
            "확률 구간": f"{edges[b]:.1f}~{edges[b + 1]:.1f}",
            "행 수": int(m.sum()),
            "예측 평균": prob[m].mean() if m.any() else np.nan,
            "실제 잔류율": y[m].mean() if m.any() else np.nan,
        })
    return pd.DataFrame(rows)


def band_table(prob: np.ndarray, y: np.ndarray) -> pd.DataFrame:
    rows = []
    for lo, hi, name in zip(BAND_EDGES[:-1], BAND_EDGES[1:], BAND_NAMES):
        m = (prob >= lo) & (prob < hi)
        rows.append({
            "구간": name,
            "행 수": int(m.sum()),
            "비중": m.mean(),
            "실제 잔류율": y[m].mean() if m.any() else np.nan,
        })
    return pd.DataFrame(rows)


def best_thresholds(prob: np.ndarray, y: np.ndarray,
                    weights: tuple[int, ...] = (1, 2, 3)) -> pd.DataFrame:
    """비용 = FP + w × FN 일 때 비용 최소 임계값. w = 기회손실/낭비."""
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    rows = []
    for w in weights:
        best = None
        for t in grid:
            pred = (prob >= t).astype(int)
            fp = int(((pred == 1) & (y == 0)).sum())
            fn = int(((pred == 0) & (y == 1)).sum())
            cost = fp + w * fn
            if best is None or cost < best["비용"]:
                best = {"임계값": float(t), "FP": fp, "FN": fn, "비용": cost}
        pred = (prob >= best["임계값"]).astype(int)
        best.update({
            "비용비(FP:FN)": f"1:{w}",
            "정밀도": precision_score(y, pred, zero_division=0),
            "재현율": recall_score(y, pred, zero_division=0),
            "F1": f1_score(y, pred, zero_division=0),
        })
        rows.append(best)
    return pd.DataFrame(rows)[["비용비(FP:FN)", "임계값", "FP", "FN", "비용",
                               "정밀도", "재현율", "F1"]]


def fit_platt_oof(df: pd.DataFrame, X: np.ndarray, y: np.ndarray,
                  train_mask: np.ndarray) -> tuple[LogisticRegression, np.ndarray]:
    """학습 구간 안에서 시간 순서 OOF 예측을 만들고 Platt 보정기를 적합한다."""
    X_train, y_train = X[train_mask], y[train_mask]
    weeks = df.loc[train_mask, "week"].reset_index(drop=True)
    order = np.argsort(weeks.to_numpy(), kind="stable")
    X_train, y_train = X_train[order], y_train[order]

    oof = np.full(len(y_train), np.nan)
    for train_idx, valid_idx in TimeSeriesSplit(n_splits=5).split(X_train):
        m = RandomForestClassifier(**RF_PARAMS).fit(X_train[train_idx], y_train[train_idx])
        oof[valid_idx] = m.predict_proba(X_train[valid_idx])[:, 1]

    mask = ~np.isnan(oof)
    calibrator = LogisticRegression(max_iter=1000)
    calibrator.fit(oof[mask].reshape(-1, 1), y_train[mask])
    return calibrator, oof


def figure_calibration(raw: np.ndarray, calibrated: np.ndarray, y: np.ndarray) -> None:
    edges = np.arange(0, 1.01, 0.1)
    fig, ax = plt.subplots(figsize=(6, 5))
    for prob, name, color in [(raw, "보정 전", "lightsteelblue"),
                              (calibrated, "Platt 보정", "seagreen")]:
        idx = np.clip(np.digitize(prob, edges[1:-1]), 0, len(edges) - 2)
        xs, ys = [], []
        for b in range(len(edges) - 1):
            m = idx == b
            if m.any():
                xs.append(prob[m].mean())
                ys.append(y[m].mean())
        ax.plot(xs, ys, marker="o", label=name, color=color)
    ax.plot([0, 1], [0, 1], "--", color="gray", linewidth=1, label="완벽 보정")
    ax.set_xlabel("예측 잔류 확률")
    ax.set_ylabel("실제 잔류율")
    ax.set_title("v3 검증 2026: 확률 보정 곡선")
    ax.legend(loc="upper left")
    plt.tight_layout()
    fig.savefig(ROOT / "reports" / "figures" / "calibration_v3.png", dpi=150)
    plt.close(fig)


def figure_threshold(prob: np.ndarray, y: np.ndarray) -> None:
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    fig, ax = plt.subplots(figsize=(6, 5))
    for w, color in [(1, "steelblue"), (2, "goldenrod"), (3, "indianred")]:
        costs = []
        for t in grid:
            pred = (prob >= t).astype(int)
            fp = ((pred == 1) & (y == 0)).sum()
            fn = ((pred == 0) & (y == 1)).sum()
            costs.append((fp + w * fn) / len(y))
        ax.plot(grid, costs, label=f"FN 비용 {w}배", color=color)
    ax.set_xlabel("잔류 판정 임계값")
    ax.set_ylabel("행당 기대 비용 (FP=1)")
    ax.set_title("v3 보정 확률: 임계값별 기대 비용")
    ax.legend()
    plt.tight_layout()
    fig.savefig(ROOT / "reports" / "figures" / "threshold_cost_v3.png", dpi=150)
    plt.close(fig)


def figure_bands(bands: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    x = np.arange(len(bands))
    ax.bar(x - 0.2, bands["비중"], width=0.4, label="비중", color="lightsteelblue")
    ax.bar(x + 0.2, bands["실제 잔류율"], width=0.4, label="실제 잔류율", color="seagreen")
    ax.set_xticks(x, bands["구간"])
    ax.set_ylim(0, 1)
    ax.set_title("v3 보정 확률 구간별 비중과 실제 잔류율 (검증 2026)")
    ax.legend()
    plt.tight_layout()
    fig.savefig(ROOT / "reports" / "figures" / "probability_bands_v3.png", dpi=150)
    plt.close(fig)


def figure_kpop(df: pd.DataFrame, prob: np.ndarray) -> None:
    """대표 사례를 운영 모델(v3+Platt) 확률로 다시 그린다."""
    m = df["show_title"].eq("KPop Demon Hunters")
    k = df.loc[m, ["week", "stay"]].copy()
    k["prob"] = prob[m.to_numpy()]
    k = k.sort_values("week")

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(k["week"], k["prob"], color="steelblue", linewidth=1.5, label="잔류 확률")
    stay = k["stay"].eq(1)
    ax.scatter(k.loc[stay, "week"], k.loc[stay, "prob"], color="seagreen", s=18,
               zorder=3, label="실제 잔류(1)")
    ax.scatter(k.loc[~stay, "week"], k.loc[~stay, "prob"], color="indianred", s=32,
               zorder=4, label="실제 이탈(0)")
    ax.axhline(0.5, color="gray", linestyle="--", linewidth=1)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("잔류 확률")
    ax.set_title("KPop Demon Hunters: v3 보정 잔류 확률과 실제 결과")
    ax.legend(loc="upper right")
    plt.tight_layout()
    fig.savefig(ROOT / "reports" / "figures" / "kpop_case_v3.png", dpi=150)
    plt.close(fig)


def md_table(df: pd.DataFrame, formatters: dict | None = None) -> str:
    """의존성 없는 마크다운 표. formatters는 열별 format 문자열."""
    formatters = formatters or {}
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |",
             "|" + "|".join("---" for _ in cols) + "|"]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if c in formatters:
                cells.append(format(v, formatters[c]))
            elif isinstance(v, (float, np.floating)):
                cells.append(f"{v:.4f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(raw_metrics: pd.DataFrame, cal_metrics: pd.DataFrame,
                 rel: pd.DataFrame, bands: pd.DataFrame,
                 thresholds: pd.DataFrame, oof_auc: float,
                 n_rows: int, start: pd.Timestamp, end: pd.Timestamp,
                 valid_start: pd.Timestamp, valid_end: pd.Timestamp,
                 n_valid: int) -> None:
    risk = bands.iloc[0]
    edge = bands.iloc[1]
    stable = bands.iloc[2]
    best = thresholds.set_index("비용비(FP:FN)")
    lines = [
        "# v3 모델 확률 보정·임계값 리포트",
        "",
        f"- 데이터: Netflix Top 10 공식 TSV, 분석 기간 {start:%Y-%m-%d}~{end:%Y-%m-%d} ({n_rows:,}행)",
        f"- 검증: 시간 순서 분할 — 학습 ≤{TRAIN_END:%Y-%m-%d}, 검증 {valid_start:%Y-%m-%d}~{valid_end:%Y-%m-%d} ({n_valid:,}행)",
        "- 운영 모델: `rf_v3_calibrated` = v3 랜덤포레스트 + Platt 보정",
        "- 재현: `python -m src.calibrate`",
        "",
        "## 1. 결론",
        "",
        f"- v3 원확률은 ECE {raw_metrics.loc[0, 'ECE']:.4f}로 낮은 편이지만, Platt 보정 후 "
        f"ECE {cal_metrics.loc[0, 'ECE']:.4f}, Brier {cal_metrics.loc[0, 'Brier']:.4f}로 개선됐다. "
        f"ROC-AUC는 {cal_metrics.loc[0, 'ROC-AUC']:.4f}로 유지된다(단조 변환이므로 순위 불변).",
        f"- 보정 후 구간: 위험 {int(risk['행 수'])}행({risk['비중']:.1%}, 실제 잔류 {risk['실제 잔류율']:.1%}) / "
        f"경계 {int(edge['행 수'])}행({edge['비중']:.1%}, 실제 잔류 {edge['실제 잔류율']:.1%}) / "
        f"안정 {int(stable['행 수'])}행({stable['비중']:.1%}, 실제 잔류 {stable['실제 잔류율']:.1%}).",
        f"- 비용 최소 임계값: FP:FN=1:1 → {best.loc['1:1', '임계값']:.2f}(≈0.5), "
        f"1:2 → {best.loc['1:2', '임계값']:.2f}, 1:3 → {best.loc['1:3', '임계값']:.2f}. "
        "기본 0.5를 유지하고, 놓침이 더 비싼 캠페인은 0.35~0.4, 아주 비싼 경우 0.3을 쓴다.",
        "- 배치와 모니터링은 이 보정 모델을 쓴다. 대시보드 계산기(v1)는 전주 정보가 없어 그대로 둔다.",
        "",
        "## 2. 보정 전후 성능 (검증 2026)",
        "",
        md_table(pd.concat([raw_metrics, cal_metrics], ignore_index=True),
                 {"ROC-AUC": ".4f", "Brier": ".4f", "LogLoss": ".4f", "ECE": ".4f",
                  "정밀도": ".4f", "재현율": ".4f", "F1": ".4f"}),
        "",
        f"- 학습 구간 OOF AUC 평균: {oof_auc:.4f} (TimeSeriesSplit 5폴드, Platt 적합용)",
        "- 보정기는 학습 구간 안에서만 적합해 검증 2026 정보를 쓰지 않는다.",
        "",
        "![확률 보정 곡선](../figures/calibration_v3.png)",
        "",
        "## 3. 보정 확률의 신뢰도",
        "",
        md_table(rel, {"행 수": ".0f", "예측 평균": ".3f", "실제 잔류율": ".3f"}),
        "",
        "## 4. 확률 구간별 실제 잔류율",
        "",
        md_table(bands, {"행 수": ".0f", "비중": ".1%", "실제 잔류율": ".1%"}),
        "",
        "![구간별 실제 잔류율](../figures/probability_bands_v3.png)",
        "",
        "## 5. 임계값과 비용",
        "",
        "- 비용 = FP + w × FN. FP는 프로모션 낭비, FN은 놓친 잔류 기회다. w는 기회손실/낭비 비율.",
        "- `잔류 판정`은 p ≥ 임계값이면 잔류로 본다는 뜻이다. 프로모션 대상 선정은 별도로 경계 구간을 쓴다.",
        "",
        md_table(thresholds, {"임계값": ".2f", "FP": ".0f", "FN": ".0f", "비용": ".0f",
                              "정밀도": ".3f", "재현율": ".3f", "F1": ".3f"}),
        "",
        "![임계값별 기대 비용](../figures/threshold_cost_v3.png)",
        "",
        "## 6. 운영 반영",
        "",
        "- `models/stay_rf_v3_calibrated.joblib`에 모델·보정기·변수 구성을 함께 저장한다.",
        "- `python -m src.score_latest`가 이 bundle을 읽어 보정 확률과 구간을 CSV·Supabase에 쓴다.",
        "- 확률 구간 경계(0.3/0.7)는 유지한다. 보정 후에도 경계 구간의 실제 잔류율이 가장 불확실하다.",
        "- 주간 모니터링: `python -m src.monitor`가 데이터 품질, 전주 대비 급락, 구간 악화를 점검한다.",
        "",
        "## 7. 한계",
        "",
        "- 보정기는 학습 구간 OOF 예측으로 적합했고, 최종 모델은 같은 구간 전체로 학습했다. "
        "분포 차이가 작아 검증 2026에서 개선이 확인됐지만, 시장이 크게 바뀌면 재보정이 필요하다.",
        "- 이 확률은 개입 없는 자연 잔류 확률이다. 프로모션의 인과 효과가 아니다.",
        "- 검증 2026 한 창에서만 평가했다. 다음 사이클에서 2027 상반기 창을 추가해 재확인한다.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False

    df = load_data()
    bundle = joblib.load(SOURCE_MODEL)
    X = build_matrix(df, bundle)
    y = df["stay"].to_numpy()
    train_mask = (df["week"] <= TRAIN_END).to_numpy()
    valid_mask = ~train_mask

    raw_prob = bundle["model"].predict_proba(X[valid_mask])[:, 1]
    calibrator, oof = fit_platt_oof(df, X, y, train_mask)
    cal_prob = calibrator.predict_proba(raw_prob.reshape(-1, 1))[:, 1]
    y_valid = y[valid_mask]

    raw_metrics = pd.DataFrame([metric_row("v3 원확률", y_valid, raw_prob)])
    cal_metrics = pd.DataFrame([metric_row("v3 + Platt", y_valid, cal_prob)])
    rel = reliability(cal_prob, y_valid)
    bands = band_table(cal_prob, y_valid)
    thresholds = best_thresholds(cal_prob, y_valid)

    oof_mask = ~np.isnan(oof)
    oof_auc = roc_auc_score(y[train_mask][oof_mask], oof[oof_mask])

    figure_calibration(raw_prob, cal_prob, y_valid)
    figure_threshold(cal_prob, y_valid)
    figure_bands(bands)
    full_prob = calibrator.predict_proba(
        bundle["model"].predict_proba(X)[:, 1].reshape(-1, 1))[:, 1]
    figure_kpop(df, full_prob)

    out_bundle = dict(bundle)
    out_bundle.update({
        "calibrator": calibrator,
        "calibration": {
            "method": "platt",
            "fit": "TimeSeriesSplit(5) OOF on training",
            "n": int(oof_mask.sum()),
            "oof_auc": float(oof_auc),
        },
        "version": "rf_v3_calibrated",
        "train_end": TRAIN_END,
    })
    joblib.dump(out_bundle, OUT_MODEL)

    valid_weeks = df.loc[valid_mask, "week"]
    write_report(raw_metrics, cal_metrics, rel, bands, thresholds, oof_auc,
                 len(df), df["week"].min(), df["week"].max(),
                 valid_weeks.min(), valid_weeks.max(), len(valid_weeks))

    print(f"저장: {OUT_MODEL}")
    print(f"저장: {REPORT}")
    print("\n검증 2026 보정 전후:")
    print(pd.concat([raw_metrics, cal_metrics], ignore_index=True)
          .set_index("모델")[["ROC-AUC", "Brier", "LogLoss", "ECE"]].round(4).to_string())
    print("\n보정 후 구간:")
    print(bands.round(3).to_string(index=False))
    print("\n비용 최소 임계값:")
    print(thresholds.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
