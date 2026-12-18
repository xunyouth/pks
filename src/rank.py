"""다음 주 순위(잔류 시) 예측 모델을 읽고 계산한다.

운영 모델: `models/rank_hgb.joblib` (`notebooks/7.0-rank-prediction.ipynb`).
타깃이 "다음 주에도 Top 10에 남았을 때의 순위"라서, 배치·대시보드에서는
잔류 확률과 함께 참고값으로 보여 준다. 이탈 가능성은 v3 잔류 확률이 담당한다.
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features import build_matrix

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RANK_MODEL = ROOT / "models" / "rank_hgb.joblib"


def load_rank_model(path: Path = DEFAULT_RANK_MODEL) -> dict | None:
    """순위 모델 bundle을 읽는다. 파일이 없으면 None을 돌려주고 잔류 채점은 계속한다."""
    if not path.exists():
        return None
    return joblib.load(path)


def predict_rank(bundle: dict, df: pd.DataFrame) -> np.ndarray:
    """작품 행별 다음 주 예상 순위(1~10). 다음 주에도 남은 경우를 가정한다."""
    pred = bundle["model"].predict(build_matrix(df, bundle))
    return np.clip(pred, 1.0, 10.0)
