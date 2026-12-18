"""최신 주 Top 10 작품의 다음 주 잔류 확률을 배치로 계산한다.

실행:
    python -m src.score_latest                    # 가장 최근 주
    python -m src.score_latest --week 2026-12-06  # 특정 주
    python -m src.score_latest --no-upload        # Supabase 업로드 생략
    python -m src.score_latest --no-rank          # 순위 예측 생략

결과: data/processed/stay_scores_<날짜>.csv, Supabase netflix_weekly_scores
운영 모델: v3 랜덤포레스트 + Platt 확률 보정 (models/stay_rf_v3_calibrated.joblib)
순위 예측: models/rank_hgb.joblib (없으면 pred_rank를 비워 두고 계속한다)
업로드 후 행 수·구간·모델 버전을 다시 읽어 검증하고, 어긋나면 종료 코드 4로 멈춘다.
"""
import argparse
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.features import build_enriched_data, build_matrix, load_raw_data
from src.modeling import band_of, model_version, predict_prob
from src.rank import DEFAULT_RANK_MODEL, load_rank_model, predict_rank
from src.store import (StoreError, StoreNotConfigured, upload_run, upload_scores,
                       verify_week)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "models" / "stay_rf_v3_calibrated.joblib"

# Windows 콘솔(cp949)에서 악센트가 있는 작품명을 출력하다 죽지 않게 한다.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")


def load_scoring_data(raw_dir: Path) -> pd.DataFrame:
    """원본에서 고도화 데이터를 만들고 마지막 주까지 남긴다."""
    g_raw, c_raw = load_raw_data(raw_dir)
    return build_enriched_data(g_raw, c_raw, drop_last_week=False)


def main(week: str | None = None, upload: bool = True,
         model_path: Path = DEFAULT_MODEL,
         rank_model_path: Path | None = DEFAULT_RANK_MODEL) -> Path:
    if not model_path.exists():
        raise SystemExit(
            f"모델 파일이 없다: {model_path}\n"
            "먼저 `python -m src.calibrate`로 v3 보정 모델을 만든다.")
    bundle = joblib.load(model_path)
    version = model_version(bundle)
    if version == "unknown":
        version = model_path.stem.removeprefix("stay_")
    g = load_scoring_data(ROOT / "data" / "raw")

    target = pd.Timestamp(week) if week else g["week"].max()
    cur = g[g["week"] == target].copy()
    if cur.empty:
        raise SystemExit(
            f"{target.date()} 주 데이터가 없다. 사용 가능한 마지막 주: {g['week'].max().date()}")

    cur["prob"] = predict_prob(bundle, build_matrix(cur, bundle))
    cur["band"] = cur["prob"].map(band_of)
    cur["model_version"] = version

    rank_bundle = load_rank_model(rank_model_path) if rank_model_path else None
    if rank_model_path is None:
        cur["pred_rank"] = np.nan
        print("순위 예측 생략: --no-rank")
    elif rank_bundle is None:
        cur["pred_rank"] = np.nan
        print("순위 예측 생략: 모델 파일이 없다. `notebooks/7.0-rank-prediction.ipynb`로 만든다.")
    else:
        cur["pred_rank"] = predict_rank(rank_bundle, cur)

    cols = ["week", "category", "weekly_rank", "show_title", "season_title",
            "n_countries", "weekly_views", "prob", "band", "pred_rank",
            "model_version"]
    out = cur[cols].sort_values(["category", "weekly_rank"]).reset_index(drop=True)

    out_path = ROOT / "data" / "processed" / f"stay_scores_{target.date()}.csv"
    out.to_csv(out_path, index=False, encoding="utf-8-sig")

    print(f"{target.date()} 주 {len(out)}개 작품 채점 ({version}) -> {out_path}")
    print(out["band"].value_counts().reindex(["안정", "경계", "위험"]).to_string())
    if out["pred_rank"].notna().any():
        print("\n잔류 시 예상 순위 상위 5:")
        for _, r in out.nsmallest(5, "pred_rank").iterrows():
            print(f"  {r['category']} {int(r['weekly_rank'])}위 {r['show_title']} "
                  f"(예상 {r['pred_rank']:.1f}위, 남을 확률 {r['prob']:.1%})")

    if upload:
        try:
            upload_scores(out, target, version)
            upload_run(out, target, version)
            check = verify_week(target, out, version)
            if check["problems"]:
                print("Supabase 업로드 검증 실패(CSV는 저장됨):")
                for problem in check["problems"]:
                    print(f"  - {problem}")
                raise SystemExit(4)
            bands = check["bands"]
            print(f"Supabase 업로드·검증 완료 ({version}): {check['rows']}행, "
                  f"안정 {bands.get('안정', 0)} / 경계 {bands.get('경계', 0)} / "
                  f"위험 {bands.get('위험', 0)}")
        except StoreNotConfigured as exc:
            print(f"Supabase 업로드 생략: {exc}")
        except StoreError as exc:
            print(f"Supabase 업로드 실패(CSV는 저장됨): {exc}")
    print("\n위험 상위 5 (프로모션 제외 후보):")
    for _, r in out.nsmallest(5, "prob").iterrows():
        print(f"  {r['category']} {int(r['weekly_rank'])}위 {r['show_title']} "
              f"({r['prob']:.1%}, {r['band']})")
    return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="최신 주 잔류 확률 배치 채점")
    parser.add_argument("--week", default=None, help="YYYY-MM-DD (기본: 최신 주)")
    parser.add_argument("--no-upload", action="store_true", help="Supabase 업로드 생략")
    parser.add_argument("--model", default=str(DEFAULT_MODEL),
                        help="모델 bundle 경로 (기본: v3 보정 모델)")
    parser.add_argument("--rank-model", default=str(DEFAULT_RANK_MODEL),
                        help="순위 모델 bundle 경로 (기본: rank_hgb)")
    parser.add_argument("--no-rank", action="store_true",
                        help="잔류 시 예상 순위 계산 생략")
    args = parser.parse_args()
    main(args.week, upload=not args.no_upload, model_path=Path(args.model),
         rank_model_path=None if args.no_rank else Path(args.rank_model))
