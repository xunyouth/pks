"""파이프라인 회귀 테스트. 데이터·모델 파일이 없는 환경에서는 해당 항목을 건너뛴다.

실행:
    python -m pytest
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.drift import (BAND_REF, MIN_ROWS, bootstrap_ci, build_eval, judge,
                       metrics)
from src.features import add_key, add_stay_label
from src.modeling import band_of

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
LABELED = PROCESSED / "top10_global_labeled.csv"
DASHBOARD_WEEK = pd.Timestamp("2026-12-20")


def test_band_boundaries():
    assert band_of(0.0) == "위험"
    assert band_of(0.2999) == "위험"
    assert band_of(0.3) == "경계"
    assert band_of(0.6999) == "경계"
    assert band_of(0.7) == "안정"
    assert band_of(1.0) == "안정"


def test_add_key_falls_back_to_show_title():
    df = pd.DataFrame({"show_title": ["A", "B", "C"],
                       "season_title": ["S1", "N/A", np.nan],
                       "category": ["TV (English)"] * 3})
    out = add_key(df)
    assert out["key"].tolist() == ["S1", "B", "C"]
    assert out["cat2"].eq("TV").all()


def test_add_stay_label_matches_next_week():
    df = pd.DataFrame({
        "week": pd.to_datetime(["2026-01-04", "2026-01-11", "2026-01-04", "2026-01-11"]),
        "category": ["Films (English)"] * 4,
        "key": ["A", "A", "B", "C"],
    })
    out = add_stay_label(df).set_index(["week", "key"])["stay"]
    assert out.loc[(pd.Timestamp("2026-01-04"), "A")] == 1
    assert out.loc[(pd.Timestamp("2026-01-04"), "B")] == 0
    assert out.loc[(pd.Timestamp("2026-01-11"), "A")] == 0


def test_metrics_perfect_predictions():
    y = pd.Series([0, 0, 1, 1])
    prob = pd.Series([0.0, 0.0, 1.0, 1.0])
    m = metrics(y, prob)
    assert m["행 수"] == 4
    assert m["ROC-AUC"] == 1.0
    assert m["Brier"] == 0.0
    assert m["ECE"] == 0.0
    assert m["정확도"] == 1.0


def test_metrics_single_class_skips_auc():
    m = metrics(pd.Series([1, 1, 1]), pd.Series([0.6, 0.7, 0.9]))
    assert np.isnan(m["ROC-AUC"])
    assert not np.isnan(m["Brier"])


def test_judge_holds_below_min_rows():
    verdict, _ = judge({"행 수": MIN_ROWS - 1, "ROC-AUC": 0.5, "ECE": 0.9})
    assert verdict == "보류"


def test_judge_marks_breach_without_ci_as_caution():
    good = {"행 수": MIN_ROWS, "ROC-AUC": 0.90, "ECE": 0.03}
    assert judge(good)[0] == "정상"
    assert judge({**good, "ROC-AUC": 0.80})[0] == "주의"
    assert judge({**good, "ECE": 0.06})[0] == "주의"


def test_judge_confirms_breach_when_ci_excludes_limit():
    good = {"행 수": MIN_ROWS, "ROC-AUC": 0.90, "ECE": 0.03}
    bad_ci = {"ROC-AUC": (0.80, 0.84), "ECE": (0.06, 0.09)}
    assert judge({**good, "ROC-AUC": 0.80}, bad_ci)[0] == "악화"
    assert judge({**good, "ECE": 0.06}, bad_ci)[0] == "악화"
    edge_ci = {"ROC-AUC": (0.88, 0.93), "ECE": (0.04, 0.06)}
    assert judge({**good, "ECE": 0.051}, edge_ci)[0] == "주의"


def test_bootstrap_ci_shape_and_range():
    df = pd.DataFrame({
        "week": pd.to_datetime(["2026-01-04"] * 4 + ["2026-01-11"] * 4),
        "stay": [0, 0, 1, 1, 0, 1, 1, 1],
        "prob": [0.1, 0.2, 0.8, 0.9, 0.2, 0.6, 0.7, 0.8],
    })
    ci = bootstrap_ci(df, reps=50, seed=42)
    for key in ("ROC-AUC", "ECE", "Brier"):
        lo, hi = ci[key]
        assert 0 <= lo <= hi <= 1
    assert ci == bootstrap_ci(df, reps=50, seed=42)  # seed 고정으로 재현된다


@pytest.mark.skipif(not LABELED.exists(), reason="정답 데이터가 없다")
def test_labeled_data_invariants():
    df = pd.read_csv(LABELED, encoding="utf-8-sig", parse_dates=["week"])
    assert len(df) == 7240
    assert df["week"].min() == pd.Timestamp("2023-06-18")
    assert df["week"].max() == pd.Timestamp("2026-11-29")
    assert round(float(df["stay"].mean()), 4) == 0.5617


@pytest.mark.skipif(not (PROCESSED / "stay_scores_2026-12-13.csv").exists(),
                    reason="최신 채점 파일이 없다")
def test_latest_scores_have_40_rows():
    df = pd.read_csv(PROCESSED / "stay_scores_2026-12-13.csv", encoding="utf-8-sig")
    assert len(df) == 40
    assert df["band"].isin(["안정", "경계", "위험"]).all()
    assert df["prob"].between(0, 1).all()
    assert set(df.groupby("category").size()) == {10}
    assert "pred_rank" in df.columns
    assert df["pred_rank"].notna().all()
    assert df["pred_rank"].between(1, 10).all()


@pytest.mark.skipif(not LABELED.exists(), reason="정답 데이터가 없다")
def test_build_eval_joins_labels():
    df, target, missing, source = build_eval()
    assert target == DASHBOARD_WEEK
    assert source in ("원본 TSV 재계산", "저장된 top10_global_labeled.csv")
    assert len(df) % 40 == 0 and len(df) >= 40
    assert set(df["stay"].unique()) <= {0, 1}
    assert not df.duplicated(["week", "category", "key"]).any()
    assert df["band"].isin(list(BAND_REF)).all()


class _Resp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


def _fake_store(monkeypatch, score_rows, run_row):
    import src.store as store

    def fake_get(url, params=None, headers=None, timeout=None):
        return _Resp(run_row if url.endswith(store.RUNS_TABLE) else score_rows)

    monkeypatch.setattr(store, "read_config", lambda: ("http://example", "key"))
    monkeypatch.setattr(store.requests, "get", fake_get)
    return store


def test_verify_week_flags_row_mismatch(monkeypatch):
    expected = pd.DataFrame({"band": ["안정", "경계", "위험"]})
    stored = [{"band": "안정", "model_version": "v3"},
              {"band": "경계", "model_version": "v3"}]
    store = _fake_store(monkeypatch, stored, [{"row_count": 2, "model_version": "v3"}])
    result = store.verify_week("2026-01-04", expected, "v3")
    assert any("행 수 불일치" in p for p in result["problems"])


def test_verify_week_passes_when_upload_matches(monkeypatch):
    expected = pd.DataFrame({"band": ["안정", "경계", "위험"]})
    stored = [{"band": "안정", "model_version": "v3"},
              {"band": "경계", "model_version": "v3"},
              {"band": "위험", "model_version": "v3"}]
    store = _fake_store(monkeypatch, stored, [{"row_count": 3, "model_version": "v3"}])
    result = store.verify_week("2026-01-04", expected, "v3")
    assert result["problems"] == []
    assert result["rows"] == 3
