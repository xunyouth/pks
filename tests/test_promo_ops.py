import pandas as pd
import pytest

from src.assign import DEFAULT_PLACEMENT, PLACEMENTS, make_assignment
from src.log_promo import build_log, main as log_main, validate_log


def test_default_placement_is_bundle():
    assert DEFAULT_PLACEMENT == "home_slot+local_push"
    assert DEFAULT_PLACEMENT in PLACEMENTS


def test_make_assignment_uses_bundle_placement():
    week = pd.Timestamp("2026-12-20")
    targets = pd.DataFrame([
        {"week": week, "category": "TV (Non-English)", "cat2": "TV",
         "key": "Show A: Season 1", "key_norm": "show a season 1",
         "show_title": "Show A", "season_title": "Show A: Season 1",
         "prob": 0.45, "model_version": "rf_v3_calibrated"},
    ])
    pairs = pd.DataFrame({
        "week": [week] * 4,
        "cat2": ["TV"] * 4,
        "key_norm": ["show a season 1"] * 4,
        "country": ["KR", "JP", "US", "GB"],
    })
    out = make_assignment(targets, pairs, seed=42)
    assert len(out) == 4
    assert set(out["placement"]) == {DEFAULT_PLACEMENT}
    assert set(out["arm"]) == {"treatment", "control"}
    assert out["assignment_id"].is_unique


def test_log_validation_rejects_mock_and_bad_values():
    log = pd.DataFrame([
        {"assignment_id": "a1", "week": "2026-12-20",
         "category": "TV (Non-English)", "key": "Show A: Season 1",
         "country": "KR", "arm": "treatment", "placement": "home_slot+local_push",
         "assigned_at": "2026-12-22 09:00:00", "cost": 5000,
         "compliant": True, "model_version": "rf_v3_calibrated",
         "prob": 0.45, "notes": ""},
    ])
    validate_log(log)
    built = build_log(log.drop(columns=["cost", "compliant", "notes"]), note="모의")
    assert built.loc[0, "cost"] == 0
    assert built.loc[0, "compliant"] == False  # noqa: E712

    bad = log.copy()
    bad.loc[0, "cost"] = -1
    with pytest.raises(SystemExit):
        validate_log(bad)

    bad = log.copy()
    bad.loc[0, "placement"] = "unknown"
    with pytest.raises(SystemExit):
        validate_log(bad)

    bad = log.copy()
    bad.loc[0, "week"] = "2026-12-21"
    with pytest.raises(SystemExit):
        validate_log(bad)


def test_log_upload_requires_csv():
    with pytest.raises(SystemExit):
        log_main("2026-12-20", "연결 테스트", upload=True)
