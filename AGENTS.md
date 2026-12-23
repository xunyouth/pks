# AGENTS.md

이 저장소에서 작업하는 AI 코딩 도구를 위한 지침. 프로젝트 설명과 데이터·모델 규칙의 기준은 `README.md`이며, 충돌하면 최신 README를 따른다.

## Dev environment tips

- Windows PowerShell 기준. 작업 전 `.venv\Scripts\Activate.ps1`로 가상환경을 켜고, 의존성은 `pip install -r requirements.txt`로 맞춘다(Python 3.12, 버전 고정).
- `data/raw/all-weeks-global.tsv`, `data/raw/all-weeks-countries.tsv`는 Git에 없다. `python -m src.fetch_raw`로 Netflix Tudum Top 10에서 내려받아 `data/raw/`에 둔다. **원본 TSV는 절대 수정하지 않는다.**
- `models/stay_rf_v3_calibrated.joblib`(약 40MB)은 Git에 없다. `notebooks/6.0-data-cleaning-enrichment.ipynb`로 `stay_rf_v3.joblib`을 만든 뒤 `python -m src.calibrate`로 재생성한다. v2 실험 모델은 `notebooks/5.0-model-experiments.ipynb`로 만든다. 순위 예측 `models/rank_hgb.joblib`은 `notebooks/7.0-rank-prediction.ipynb`로 만든다(둘 다 Git 제외, 없으면 순위 예측만 생략).
- 노트북은 `1.0 → 2.0 → 3.0 → 4.0 → 5.0 → 6.0` 순서로 실행한다(순위 예측 `7.0`은 선택이지만 배치·대시보드가 `pred_rank`를 쓴다). 배치 채점은 `python -m src.score_latest`(`--week 2026-12-06`로 주 지정), 주간 모니터링은 `python -m src.monitor`, 정적 대시보드는 `python -m src.build_dashboard`, Streamlit 대시보드는 `streamlit run app/app.py`. 정기 실행은 `scripts/run_weekly.ps1`이 원본 다운로드·채점·업로드 후 `--no-score` 모니터링, 드리프트 점검, 정적 대시보드 생성, 최신 주 Vercel production 배포, 주간 산출물 자동 커밋까지 수행한다(`-NoFetch`로 다운로드 생략, `-NoDeploy`로 배포 생략, `-NoCommit`으로 커밋 생략). 최신 원본 주가 이미 채점돼 있으면 재채점 없이 종료 코드 3으로 끝난다(재채점은 `-Week` 지정). `-Week` 수동 재채점은 배포·커밋하지 않는다.
- 역할 분리: `app/app.py`는 전주 정보가 필요 없는 v1 로지스틱(`models/stay_logistic.joblib`) 단건 계산기, `src/score_latest.py`는 v3 랜덤포레스트+Platt(`models/stay_rf_v3_calibrated.joblib`) 배치 채점. 배치 파일에는 순위 모델(`models/rank_hgb.joblib`)의 잔류 시 예상 순위(`pred_rank`)도 함께 저장하며, 이는 잔류 확률을 대체하지 않는다. 대시보드 「주간 채점」 탭은 모델을 직접 실행하지 않고 Supabase에 올라온 배치 결과만 읽는다. 정적 대시보드의 v1 확률은 `serverless/`(Vercel Node 함수)가 같은 계수로 계산하며, 계수는 `python scripts/export_model_json.py`로 갱신한다. 이 분리를 바꾸지 않는다.
- 변수 계산은 `src/features.py`(`add_key`, `add_history_features`, `build_enriched_data`, `build_matrix`)를 재사용하고, 확률·구간은 `src/modeling.py`를 쓴다. 노트북과 배치가 공유하므로 시그니처·동작을 바꾸면 양쪽을 함께 확인한다.
- 경로는 `pathlib.Path`와 `ROOT = Path(__file__).resolve().parents[1]` 패턴, CSV 출력은 `encoding="utf-8-sig"`, 설명·주석·UI 문구는 한국어.
- Streamlit은 `@st.cache_resource`(모델), `@st.cache_data`(데이터)와 matplotlib 한글 폰트 fallback(맑은 고딕 → 나눔고딕 → 애플고딕)을 유지한다.
- Supabase 키는 `.streamlit/secrets.toml`(Git 제외) 또는 환경 변수로만 둔다. 쓰기 키 `SUPABASE_SERVICE_KEY`는 배포 서버에 두지 않는다. 키가 없으면 배치 업로드는 생략하고 CSV만 저장해야 한다.
- 스키마·테이블 관계는 `references/`, 결과 리포트는 `reports/`에 있다. 규칙이나 수치를 바꾸면 함께 갱신한다.

## Testing instructions

- `tests/`의 pytest 회귀 테스트를 먼저 돌린다. `python -m pytest` → 데이터 불변식·구간 경계·채점 파일 형식·드리프트 병합·부트스트랩 판정·업로드 검증·2027 홀드아웃 사전 등록·프로모션 로그 검증 로직을 확인한다(21개, 원본·모델 파일이 없으면 일부 skip). `.gitlab-ci.yml`이 main과 MR에서 같은 테스트를 돌린다. 나머지 항목은 아래를 직접 실행해 확인한다.
- `python -m src.score_latest` → 40행 CSV 생성, 구간(안정/경계/위험) 합 40, `pred_rank` 1~10. 2026-12-06 주는 16/11/13, 2026-11-29 주 재현 차이 ≤ 1e-9(기존 3.3e-16). 순위 모델이 없으면 `--no-rank`와 같은 상태로 `pred_rank`만 비운다. Supabase 키가 있으면 업로드 후 검증까지 하고, 검증이 어긋나면 종료 코드 4.
- `python -m src.build_dashboard --week 2026-12-06` → `reports/dashboards/dashboard_2026-12-06.html` 생성. 40작품·경계 후보 11개, KPI 16/11/13, A/B 배정 우선순위 정렬·SHAP 상위 2개 요인 표시, 후보·전체 표와 상세 패널의 잔류 시 예상 순위(`pred_rank`) 표시와 상세 패널의 최근 등장 주 남을 확률 그래프를 확인한다. 「홍보 효과」 탭의 남았을 때 효과 수치와 가상 연습 오차 범위(인과 효과 아님) 표시, 후보 선택 시 후보·전체 표가 보일 때만 표 왼쪽 아래(모바일은 우측 하단)에 요약이 뜨고 홍보 효과 탭에서는 사라지는지, 선택 카드의 홍보 없이 남을 기대가 갱신되는지 확인한다. 전체 40작품 포스터가 보이는지(`assets/posters/tmdb-<id>.jpg`, 인터넷 없이 열어도 표시되는지) 확인하고, 작품 줄에 마우스를 올리거나 클릭하면 오른쪽 상세 패널(출연진·감독·줄거리)이 열리는지, 호버로 연 패널은 마우스를 벗어나면 닫히고 클릭으로 고정한 동안에는 배경 표가 조작되지 않는지 확인하고, 상세 패널의 v1 확률(서버 API)과 '일괄 계산' 패널이 표시되는지 확인하고, 상세는 `python -m src.title_details --week <주>`가 채우는 `references/title_details.json`을 쓴다(TMDB 키 없으면 정보 없음).
- `powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1 -DryRun` → 최신 `reports/dashboards/dashboard_<주>.html`과 `deploy/vercel/index.html` 복사 대상만 출력. 실제 배포는 `-DryRun` 없이 실행하며, 모든 `dashboard_<주>.html`을 `deploy/vercel/`에 복사해 헤더의 주차 선택으로 지난주 대시보드를 넘겨 볼 수 있게 한다(`vercel.json`의 `cleanUrls` 때문에 `/dashboard_<주>`로 열린다).
- `powershell -ExecutionPolicy Bypass -File scripts\commit_weekly.ps1 -DryRun` → 해당 주의 채점·경보·후보·대시보드·모니터링·드리프트·deploy index 커밋 대상만 출력. 실제 커밋은 `-DryRun` 없이 실행하며, staged 변경이 있으면 중단한다.
- `python -m src.calibrate` → `models/stay_rf_v3_calibrated.joblib`과 `reports/model/model_calibration.md` 생성. 검증 2026 AUC 0.8926, ECE 0.0263.
- `python -m src.monitor --no-score` → `reports/monitoring/monitoring_<날짜>.md` 생성, 품질 7항목 통과, 경보·신규·이탈 표 출력, `promo_targets_<날짜>.csv` 생성.
- `python -m src.drift` → `reports/model/drift_<최신 채점 주>.md`, `data/processed/drift_metrics_<주>.csv` 생성. 2026-12-20 기준 10주 400행, AUC 0.8880(95% CI 0.856~0.918), ECE 0.0406(0.032~0.089), 판정 정상. 점 추정이 기준을 넘어도 주 단위 블록 부트스트랩 95% CI가 기준을 포함하면 주의, CI가 완전히 벗어나면 악화다. 정답이 확정된 주만 평가하며, 200행 미만이면 판정 보류. 정답은 원본 TSV에서 재계산하고, 원본이 없으면 저장된 정답 CSV를 쓴다(`--stored`).
- `python -m src.holdout_2027` → 2027 상반기 독립 홀드아웃. 시험 전에는 종료 코드 2로 중단하고, 2027-07-04 주 원본이 들어온 뒤 `reports/model/holdout_2027.md`를 만든다. 판정은 AUC ≥ 0.8726·ECE ≤ 0.05. 사전 등록은 `references/holdout_2027_protocol.md`, 동결 모델 SHA256이 다르면 실행하지 않는다.
- `python -m src.targets --week 2026-12-06` → 경계 후보 11행 `promo_targets_2026-12-06.csv` 생성.
- `python -m src.assign --week 2026-12-06 --out data/interim/test_assignment_2026-12-06.csv` → 테스트용 386행 생성, treatment/control 약 1:1. 기본 placement는 `home_slot+local_push`이고, 과거 모의 리허설은 `--placement home_slot`을 쓴다. 기존 `promo_assignment_2026-12-06.csv`는 덮어쓰지 않는다.
- `python -m src.log_promo --week 2026-11-29 --out data/interim/test_log_2026-11-29.csv` → 테스트용 139행. 모의 로그는 `cost=0`, `compliant=False`, `notes=모의 리허설(집행 없음)`. 실제 집행 후 갱신한 CSV는 `--csv <경로> --upload`로 `promo_log`에 올린다.
- `python -m src.pilot_outcome --week 2026-11-29` → `pilot_outcomes_2026-11-29.csv` 139행, 결측 0, outcome week 2026-12-06.
- `python -m src.pilot_futility --start 2026-11-08 --end 2026-11-29` → `reports/pilot/pilot_futility_2026-11-29.md` 생성. 모의 리허설 666행, 조정 lift +0.84pp, 95% CI [-5.01, +6.68], 판정 계속.
- `python -m src.pilot_futility --start 2026-10-11 --end 2026-11-29 --out reports/pilot/pilot_futility_8week_2026-11-29.md` → 1,587행, 조정 lift +0.84pp, 95% CI [-3.17, +4.85], 판정 중단(모의).
- 모의 리허설 결과는 실제 프로모션 집행이 없으므로 인과 효과가 아니다. `reports/pilot/pilot_rehearsal_2026-12-11.md`에 전체 검증 기록이 있다.
- `streamlit run app/app.py` → 두 탭(잔류 예측, 주간 채점) 로드, 예측 계산 정상. 대시보드에서 선정 작품이 넘어오면 '작품 조건' 카드에 TMDB 포스터가 보이는지 확인한다. 주간 채점 탭은 Supabase 키가 없으면 안내 문구를 보여준다.
- 데이터 불변 조건: `data/processed/top10_global_labeled.csv` 7,240행, 2023-06-18~2026-11-29, 잔류율 56.17%.
- 데이터 규칙을 바꾸지 않는다: 분석 시작 2023-06-18, 마지막 주(2026-12-06)는 정답 계산 전용. `key` = `season_title`(N/A·결측이면 `show_title`), `cat2` = `category` 앞부분, `stay` = 다음 주에 같은 `category`·`key`가 있으면 1, `n_countries` = 같은 주·`cat2`·`key`의 국가 수(없으면 0), `cumulative_weeks_in_top_10`은 누적 합.
- 모델 검증은 시간 순서 분할(학습 ≤ 2025-12-28, 검증 2026-01-04~2026-11-29). **무작위 분할 금지**. v2 이력 변수 shift는 `(category, key)`별 정렬 후, 전주가 정확히 7일 전이 아니면 결측 처리. v3는 `key_norm`과 전체 타임라인(2021~)으로 계산한 뒤 2023-06-18부터 쓴다.
- 확률 구간은 `< 0.3` 위험, `0.3~0.7` 경계, `≥ 0.7` 안정. 이 확률은 개입 없는 자연 잔류 확률이며 프로모션 인과 효과가 아니다.
- 확률 보정은 학습 구간 OOF(TimeSeriesSplit 5폴드) Platt로 적합하고 검증 2026은 보정기 적합에 쓰지 않는다. 보정 후에도 검증 2026 한 창에서만 확인했으므로 시장 변화 시 재보정한다.
- 기준 성능(v1 AUC 0.8342, v2 AUC 0.8769, v3 AUC 0.8926·ECE 0.0263)이 바뀌면 `README.md` §6~7, `reports/analysis/report.md`, `reports/model/model_calibration.md`, `references/` 메모를 함께 갱신한다.

## PR instructions

- 커밋·PR은 사용자가 명시적으로 요청할 때만 한다.
- PR/MR 제목: `[<영역>] <제목>` (예: `[app] 예측 탭 문구 수정`).
- 커밋 전 Testing instructions를 실행해 모두 통과하는지 확인한다.
- 커밋하지 않는 것: `data/raw/*`, `data/interim/*`, `models/*.joblib`(`stay_logistic.joblib` 제외), `models/frozen/`, `.venv/`, `__pycache__/`, `.ipynb_checkpoints/`.
- 작업 트리에 미커밋 변경이 많다. 사용자의 변경사항을 임의로 되돌리거나 덮어쓰지 않는다.

