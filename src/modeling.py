"""모델 확률 계산과 구간 판정을 한 곳에서 처리한다."""
from __future__ import annotations

import numpy as np

BAND_LABELS = ("위험", "경계", "안정")


def band_of(prob: float) -> str:
    """< 0.3 위험, 0.3~0.7 경계, >= 0.7 안정."""
    if prob < 0.3:
        return "위험"
    if prob < 0.7:
        return "경계"
    return "안정"


def predict_prob(bundle: dict, matrix: np.ndarray) -> np.ndarray:
    """bundle의 모델과 보정기(Platt)를 차례로 적용해 잔류 확률을 낸다."""
    prob = bundle["model"].predict_proba(matrix)[:, 1]
    calibrator = bundle.get("calibrator")
    if calibrator is not None:
        prob = calibrator.predict_proba(prob.reshape(-1, 1))[:, 1]
    return prob


def model_version(bundle: dict) -> str:
    """저장된 bundle의 버전 문자열. 없으면 unknown."""
    return str(bundle.get("version", "unknown"))
