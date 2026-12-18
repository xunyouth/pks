"""stay_logistic.joblib의 계수·스케일을 서버리스 API용 JSON으로 내보낸다."""
import json
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[1]
bundle = joblib.load(ROOT / "models" / "stay_logistic.joblib")
model, scaler = bundle["model"], bundle["scaler"]
num_cols = list(bundle["num_cols"])
dummy_cols = list(bundle["dummy_cols"])
coef = [float(v) for v in model.coef_[0]]
out = {
    "model": "logistic_v1",
    "intercept": float(model.intercept_[0]),
    "num_cols": num_cols,
    "dummy_cols": dummy_cols,
    "coef": coef,
    "mean": [float(v) for v in scaler.mean_],
    "scale": [float(v) for v in scaler.scale_],
    "note": "coef 순서: num_cols → dummy_cols",
}
path = ROOT / "serverless" / "model.json"
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(path)
print(json.dumps(out, ensure_ascii=False)[:300])
