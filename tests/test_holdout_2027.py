"""2027 홀드아웃 사전 등록 로직 테스트. 실제 2027 데이터는 필요 없다."""
import pandas as pd

from src.holdout_2027 import (AUC_FLOOR, ECE_CEIL, TEST_END, TEST_START,
                              expected_weeks, judge, window_status)


def test_expected_weeks_are_26_sundays():
    weeks = expected_weeks()
    assert len(weeks) == 26
    assert weeks[0] == TEST_START
    assert weeks[-1] == TEST_END
    assert all(w.day_of_week == 6 for w in weeks)
    assert all((b - a).days == 7 for a, b in zip(weeks, weeks[1:]))


def test_window_status_lists_missing_weeks():
    missing, ready = window_status(expected_weeks()[:-1])
    assert not ready
    assert missing == [TEST_END]

    missing, ready = window_status(expected_weeks() + [pd.Timestamp("2026-12-27")])
    assert ready
    assert missing == []


def test_judge_uses_preregistered_criteria():
    assert judge(AUC_FLOOR, ECE_CEIL) == ("통과", [])
    verdict, reasons = judge(AUC_FLOOR - 0.0001, 0.03)
    assert verdict == "미달"
    assert any("ROC-AUC" in r for r in reasons)
    verdict, reasons = judge(0.90, ECE_CEIL + 0.0001)
    assert verdict == "미달"
    assert any("ECE" in r for r in reasons)
