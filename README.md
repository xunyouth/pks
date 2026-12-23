# 넷플릭스 Top 10 잔류 예측 프로젝트

## 0. 포트폴리오 요약

- **한 줄 소개**: 주간 Top 10 7,240행으로 “다음 주에 남을 작품”을 예측하고, 경계 작품을 프로모션 후보로 연결한 데이터 분석 프로젝트.
- **발표자료**: `reports/presentations/포트폴리오_발표자료.pptx` (10장 발표용) · `reports/presentations/포트폴리오.pdf`
- **쉬운 버전**: `reports/presentations/쉬운_발표자료.pptx` (10장) · `reports/presentations/한장_요약.pdf`
- **상세 리포트**: `reports/analysis/eda_report.md`, `reports/analysis/modeling_report.md`, `reports/analysis/insight_report.md`, `reports/analysis/report.md`
- **핵심 결과**: 2026 시험 AUC **0.8926**, ECE **0.0263**, 경계 구간 실제 잔류율 **47.4%**, 주당 경계 후보 **11개**.
- **전체 흐름**: 문제 정의 → EDA → 모델링 → 주간 배치 → 대시보드 → A/B 실험 설계

## 1. 프로젝트 소개
이번 주 넷플릭스 글로벌 Top 10 작품이 다음 주에도 Top 10에 남을지 예측한다.

- **활용 관점**: 마케팅 담당자가 한정된 프로모션 자원(홈 화면 노출, SNS 프로모션)을 어느 작품에 쓸지 정하는 근거를 제공한다.
- **사용 흐름**: 새 주 데이터가 올라오면 `python -m src.score_latest`로 배치 채점 → `python -m src.monitor`로 품질·전주 대비 악화를 점검 → `data/processed/stay_scores_<날짜>.csv`에서 경계(0.3~0.7) 작품을 골라 홈 노출·SNS 프로모션에 배분. 전주 정보가 없는 단건 확인은 Streamlit 계산기(v1 모델)로 한다.
- **대표 사례**: 케이팝 데몬 헌터스 (데이터 속 이름: `"KPop Demon Hunters"`, 카테고리: `Films (English)`)

## 2. 문제 정의
- **예측할 것**: 다음 주에도 같은 카테고리 글로벌 Top 10에 있으면 `1`(잔류), 없으면 `0`(이탈)으로 정의하는 이진 분류 문제.
- **설명할 것**: 이번 주 순위, 조회수, Top 10에 든 국가 수 중 무엇이 잔류와 이탈을 가르는가. 시청 시간은 조회수와 중복이라 EDA에서만 확인한다.
- **결정할 것**: 주간 채점에서 경계(0.3~0.7) 작품을 홈 노출·SNS 프로모션 1순위로 올린다.
- **해석 주의**: 예측은 개입 없는 자연 잔류 확률이다. 프로모션 효과(인과) 추정이 아니라 대상 선별 근거로만 쓴다.
- **데이터 한 줄의 단위**: 어느 주의 어느 작품 하나.
- **1차 범위 제외**: 매출·구독자 기반 ROI, 10위 밖 순위, 프로모션 인과 효과 검증은 다루지 않는다(§8 참고).

## 3. 데이터
- **출처**: Netflix Top 10 (https://www.netflix.com/tudum/top10)
- **다운로드 날짜**: 2026-12-14
- **파일 설명**:
  - `data/raw/all-weeks-global.tsv`: 전 세계 주간 Top 10 (순위·시청 시간·조회수 포함)
  - `data/raw/all-weeks-countries.tsv`: 국가별 주간 Top 10 (순위만 있음)
- **읽는 방법**: 탭으로 구분된 TSV 파일이므로 `pd.read_csv(경로, sep="\t")`로 읽는다.
- **주의할 점**:
  - 원본은 수정하지 않는다. 용량이 커서 GitLab에 올리지 않으므로, 위 주소에서 직접 받아 `data/raw/`에 넣어야 한다.
  - 파일이 매주 업데이트되므로 다운로드 날짜(2026-12-09)의 파일로 끝까지 분석한다.
  - **순위 기준 변경**: 2023년 6월에 순위 기준이 시청 시간에서 조회수(`weekly_views`)로 바뀌었다. 분석 기간은 조회수가 처음 나오는 2023-06-18 주부터로 확정.
  - **누적 주수 의미**: `cumulative_weeks_in_top_10`은 연속 주수가 아니며, 데이터상 재진입하면 1로 리셋되는 **현재 진입 구간의 누적 주수**로 보인다. 전체 누적은 `notebooks/6.0-data-cleaning-enrichment.ipynb`에서 `true_cum_weeks`로 따로 계산한다.

## 4. 폴더 구조
```text
1차 개인프로젝트/
├── .streamlit/         # Streamlit 설정 (config.toml)
├── app/                # Streamlit 대시보드 (app/app.py)
├── data/
│   ├── interim/        # 전처리 중간 산출물
│   ├── processed/      # 분석·모델링 데이터(top10_global_labeled.csv), 정제·고도화 데이터(top10_global_enriched.csv), 작품 속성표(title_attributes.csv·title_attributes_clean.csv), 주간 채점 결과(stay_scores_<날짜>.csv, 잔류 확률·예상 순위), 경보 목록(stay_alerts_<날짜>.csv), 프로모션 후보·배정(promo_targets_<날짜>.csv·promo_assignment_<날짜>.csv), 드리프트 주별 지표(drift_metrics_<날짜>.csv)
│   └── raw/            # 넷플릭스 공식 TSV 원본 데이터 (수정 금지)
├── models/             # 학습한 모델 파일 (stay_logistic.joblib, stay_rf_v2.joblib, stay_rf_v3.joblib, 운영용 stay_rf_v3_calibrated.joblib, 순위 예측 rank_hgb.joblib)
├── notebooks/          # 단계별 분석 및 모델링 노트북
│   ├── 1.0-data-understanding.ipynb
│   ├── 2.0-eda.ipynb
│   ├── 3.0-modeling.ipynb
│   ├── 4.0-insight.ipynb
│   ├── 5.0-model-experiments.ipynb
│   ├── 6.0-data-cleaning-enrichment.ipynb
│   └── 7.0-rank-prediction.ipynb # (선택) 다음 주 순위 예측 실험
├── references/
│   ├── column_dictionary.md # 컬럼 설명표
│   ├── experiment_protocol.md # 프로모션 A/B 사전 분석계획 템플릿
│   ├── futility_agreement.md # 4·8주 futility 판정 합의안
│   ├── pilot_approval.md    # 모의 리허설 승인 기록
│   ├── promo_log_schema.md  # 프로모션 로그 스키마·검증 규칙
│   └── table_overview.md    # 테이블 구성·관계·순위 기준 변경 메모
├── reports/
│   ├── analysis/       # 최종·EDA·모델링·인사이트·데이터 품질 리포트 (md·html)
│   ├── dashboards/     # 주간 정적 대시보드 dashboard_<날짜>.html
│   ├── model/          # 보정·순위·홀드아웃·드리프트 리포트 (model_calibration.md 등)
│   ├── monitoring/     # 주간 모니터링 monitoring_<날짜>.md, monitoring.log
│   ├── pilot/          # 모의 리허설·futility 결과 (pilot_*.md·json)
│   ├── planning/       # 다음 사이클 계획·운영 런북
│   ├── presentations/  # 발표자료·포트폴리오 (pptx·pdf)
│   ├── figures/        # 리포트에 넣을 그래프 이미지
│   ├── deck_build/     # 발표자료 빌드 중간 산출물
│   └── archive/        # 이전 발표자료 보관
├── scripts/
│   ├── run_weekly.ps1  # 원본 다운로드+배치 채점+모니터링+대시보드 실행 (작업 스케줄러용)
│   └── register_weekly_task.ps1 # 작업 스케줄러 등록 (기본 미리보기)
├── src/
│   ├── __init__.py
│   ├── fetch_raw.py    # Netflix Tudum 원본 TSV 다운로드
│   ├── features.py     # 공용 변수·고도화 데이터 함수
│   ├── modeling.py     # 확률 계산·구간 판정
│   ├── score_latest.py # 최신 주 배치 채점·Supabase 업로드
│   ├── calibrate.py    # v3 Platt 보정·임계값 분석
│   ├── monitor.py      # 주간 품질 점검·경보 리포트
│   ├── drift.py        # 주간 모델 성능(AUC·ECE) 드리프트 점검
│   ├── targets.py      # 경계 작품 프로모션 후보 목록
│   ├── assign.py       # 작품×국가 1:1 A/B 배정
│   ├── log_promo.py    # 배정 CSV에서 모의 프로모션 로그 생성
│   ├── pilot_outcome.py # 배정별 국가 단위 잔류 결과 계산
│   ├── pilot_futility.py # 4·8주 futility 분석 (LPM+클러스터 SE)
│   ├── build_dashboard.py # 주간 채점 결과 정적 HTML 대시보드
│   ├── build_report_html.py # 마크다운→그림 내장 HTML
│   └── store.py        # Supabase(PostgREST) 저장·조회
├── tests/              # 파이프라인 회귀 테스트 (pytest)
├── .gitlab-ci.yml      # GitLab CI (main·MR에서 pytest)
├── .gitignore
├── AGENTS.md           # AI 코딩 도구 작업 지침
├── packages.txt        # 배포 서버용 시스템 패키지 (나눔고딕)
├── README.md
└── requirements.txt
```

## 5. 실행 방법 (Windows 기준)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
1. 위 명령어로 가상환경을 만들고 필요한 패키지를 설치한다.
2. `python -m src.fetch_raw`로 데이터 파일 2개(`all-weeks-global.tsv`, `all-weeks-countries.tsv`)를 `data/raw/`에 내려받는다. 수동으로 Tudum에서 받아 넣어도 된다.
3. `notebooks/` 안의 노트북을 번호 순서대로 실행한다.
4. Streamlit 대시보드: `streamlit run app/app.py` → 브라우저에서 http://localhost:8501. 공개 앱은 https://netflix-top10.streamlit.app/ 이다.
5. 운영 모델 재생성: `notebooks/6.0-data-cleaning-enrichment.ipynb`로 `models/stay_rf_v3.joblib`을 만든 뒤 `python -m src.calibrate` → `models/stay_rf_v3_calibrated.joblib`(Git 제외). v2 실험 모델은 `notebooks/5.0-model-experiments.ipynb`로 재생성한다. 순위 예측 `models/rank_hgb.joblib`은 `notebooks/7.0-rank-prediction.ipynb`로 만든다(없으면 배치는 `pred_rank`만 비워 두고 계속).
6. 최신 주 배치 채점: `python -m src.score_latest` → `data/processed/stay_scores_<날짜>.csv` (`--week 2026-12-13`로 특정 주 지정). 기본 모델은 v3+Platt이고, 잔류 시 예상 순위(`pred_rank`)도 함께 저장한다. 순위를 빼려면 `--no-rank`.
7. 주간 모니터링: `python -m src.monitor` → `reports/monitoring/monitoring_<날짜>.md`, `data/processed/stay_alerts_<날짜>.csv`, `promo_targets_<날짜>.csv`. 품질 실패는 종료 코드 2, `--strict`는 악화 경보·신규 위험이 있으면 1. 작업 스케줄러에서는 `scripts/run_weekly.ps1`이 원본 TSV 다운로드 후 채점·Supabase 업로드, `--no-score` 모니터링, 드리프트 점검, 정적 대시보드 생성, 최신 주 Vercel production 배포, 주간 산출물 자동 커밋까지 차례로 실행한다(`-NoFetch`로 다운로드 생략, `-NoDeploy`로 배포 생략, `-NoCommit`으로 커밋 생략). 최신 원본 주가 이미 채점돼 있으면 다시 채점하지 않고 종료 코드 3으로 끝난다(재채점은 `-Week` 지정).
    - 후보 목록만 다시 만들려면 `python -m src.targets` (`--week`, `--top`). 작품×국가 1:1 배정은 `python -m src.assign` (`--week`, `--seed`, `--placement`). 기본 placement는 홈 1자리와 로컬 푸시를 묶은 `home_slot+local_push`이고, 과거 모의 리허설은 `--placement home_slot`을 썼다.
    - 주간 정적 대시보드: `scripts/run_weekly.ps1`이 자동 생성한다. 수동 실행은 `python -m src.build_dashboard --week 2026-12-13` → `reports/dashboards/dashboard_<날짜>.html` (경계 후보·A/B 배정 우선순위(50% 근접)·SHAP 요인, 마케팅 우선순위는 보조 정렬, `--week` 생략 시 최신 주). 기본 화면은 후보·전체를 함께 보여 주고, 후보/전체 탭은 해당 섹션으로 이동한다. 후보·전체 표에는 잔류 시 예상 순위(`pred_rank`, 순위 모델)를 함께 표시하고, 정렬에서 ‘잔류 시 순위’를 고를 수 있다. 상세 패널에는 작품별 최근 등장 주(최대 12주) 남을 확률 그래프와 예상 순위를 보여 준다. 「주간 채점」 탭은 `data/processed/stay_scores_*.csv`의 최근 12주를 빌드 시 HTML에 넣어 두고, 주차를 고르면 그 주의 작품·구간·잔류 확률 표를 보여 준다(인터넷 없이 동작). 「홍보 효과」 탭은 잔류 시 다음 주 노출(평균 조회수·국가·순위)과 모의 리허설의 홍보 효과(점추정·95% CI, 인과 효과 아님)를 구분해 보여 주고, 후보를 선정하면 자연 잔류 기대와 선정 작품 목록을 계산한다. 선정 작품이 있으면 후보·전체 표를 보고 있을 때만 표 왼쪽 아래(모바일은 우측 하단)에 작은 요약이 뜨고, 홍보 효과 탭의 선택 카드에서도 선택 수·홍보 없이 남을 기대·평균 확률을 볼 수 있다. 선택은 현재 화면에서만 유지되고, '공유 선택'으로 저장된 선택을 불러올 수 있으며, 선정한 줄은 상세 패널에서 v1 확률을 서버 API(`netflix-top10-api`)로 계산해 보여 준다. 두 개 이상 선정하면 '일괄 계산' 버튼으로 선정 작품 전체 확률을 API로 받아 오른쪽 패널에 표로 보여 준다. 후보·전체 표 작품 칸에는 TMDB 포스터를 34×48 썸네일(96px)로 표시하고, 클릭하면 520px 큰 이미지를 라이트박스로 띄운다(포스터 출처: TMDB). 처음 만드는 주에 `assets/posters/tmdb-<id>.jpg`(썸네일)와 `full/tmdb-<id>.jpg`(라이트박스용)로 내려받아 저장하고 HTML에 넣으므로, 인터넷 없이 열어도 전체 작품 포스터가 보인다(파일 약 2.4MB). 작품명에 마우스를 올리면 오른쪽 상세 패널이 열리고(벗어나면 닫힘), 작품명이나 줄을 클릭하면 고정된다. 패널에는 출연진·감독(연출)·줄거리·장르·TMDB 링크가 나온다. 상세 정보는 `python -m src.title_details`(`--week`, `--force`)로 `references/title_details.json`에 모아 두며, 키는 `.streamlit/secrets.toml`의 `TMDB_API_KEY`(또는 환경 변수)를 쓴다. 키가 없으면 대시보드는 상세 정보 없이 만들어진다.
    - Vercel 배포: `powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1 -DryRun`으로 대상만 확인한 뒤, `-DryRun` 없이 실행한다. `run_weekly.ps1`의 최신 주 실행은 자동 배포하며, `-Week` 수동 재채점은 배포하지 않는다.
    - v1 계산 API: `serverless/`(Vercel Node 함수)가 `models/stay_logistic.joblib` 계수를 `python scripts/export_model_json.py`로 뽑은 `model.json`으로 확률을 계산한다. 배포는 `npx vercel deploy serverless --prod --yes --project netflix-top10-api --create-if-missing`, 주소는 https://netflix-top10-api.vercel.app/api/predict (GET 단건, POST `{items:[...]}` 일괄). 대시보드 상세 패널과 '일괄 계산'이 이 API를 쓴다.
    - API 자동 배포: `.github/workflows/deploy_api.yml`이 `serverless/**` 변경 시 Vercel로 배포한다. GitHub 저장소 시크릿 `VERCEL_TOKEN`이 필요하며, 없으면 배포를 건너뛴다.
   - 자동 커밋: `powershell -ExecutionPolicy Bypass -File scripts\commit_weekly.ps1 -DryRun`으로 대상만 확인한다. 실제 실행은 그 주의 채점·경보·후보·SHAP(있으면)·대시보드·모니터링·드리프트·deploy index만 staged 후 커밋하며 push는 하지 않는다. 이미 staged된 변경이 있으면 안전을 위해 중단한다.
   - 모델 성능 드리프트: `python -m src.drift` → `reports/model/drift_<날짜>.md`, `data/processed/drift_metrics_<날짜>.csv`. 정답이 확정된 최근 12주로 AUC·ECE를 다시 계산하고, 기준(AUC 하한 0.8726, ECE 상한 0.05)을 넘으면 `--strict`에서 종료 코드 1. `run_weekly.ps1`은 기준 위반이어도 배포를 막지 않고 로그만 남긴다.
   - 자동 실행 등록: `powershell -ExecutionPolicy Bypass -File scripts\register_weekly_task.ps1`로 미리보기 후, 관리자 PowerShell에서 `-Execute`를 붙인다.
8. Supabase 연결(선택): `.streamlit/secrets.toml`(Git 제외)에 아래 3개를 넣는다. 키가 없으면 배치는 CSV만 저장하고, 대시보드 주간 채점 탭은 안내 문구를 보여준다.
   ```toml
    SUPABASE_URL = "https://zllwdonvvqzujwujeeem.supabase.co"
   SUPABASE_ANON_KEY = "<읽기 키>"
   SUPABASE_SERVICE_KEY = "<쓰기 키>"
   ```
   - `SUPABASE_SERVICE_KEY`는 RLS를 우회하므로 배포 서버의 secrets에는 넣지 않는다.
    - 배치 결과는 `netflix_weekly_scores`(주차×작품), `netflix_scoring_runs`(주차별 요약)에 upsert된다. 대시보드 「📊 주간 채점」 탭이 이 테이블을 읽는다.
    - 후보 선정은 `promo_picks`(주차×작품)에 저장해 여러 사람이 공유한다. 테이블·RLS는 `references/supabase_promo_picks.sql`로 만들고, 정적 대시보드는 anon 키로 읽고 쓴다(발표용 공개 쓰기 정책).
   - 업로드를 건너뛰려면 `python -m src.score_latest --no-upload`.
9. 회귀 테스트: `python -m pytest` → 데이터 불변식(7,240행·잔류율 56.17%), 구간 경계, 최신 채점 파일 형식, 드리프트 병합·판정·업로드 검증, 2027 홀드아웃 사전 등록, 프로모션 로그 검증 로직을 확인한다(21개). 원본·모델 파일이 없으면 해당 항목은 건너뛴다. `.gitlab-ci.yml`이 main과 MR에서 같은 테스트를 자동 실행한다.

## 6. 진행 단계와 현황
**현재 상황**: 1~9단계 모두 완료 (분석·모델링·리포트·대시보드·배치·v3 운영 전환·보정·모니터링)

1. 데이터 이해와 문제 정의: `notebooks/1.0-data-understanding.ipynb` (완료)
2. EDA: `notebooks/2.0-eda.ipynb` (완료)
3. 기초 모델링 (시간 순서 기준 검증, 기준 모델·로지스틱 회귀·트리 모델 비교): `notebooks/3.0-modeling.ipynb` (완료)
4. 인사이트 도출: `notebooks/4.0-insight.ipynb` (완료)
5. 추가 모델 실험 (이력 변수·튜닝): `notebooks/5.0-model-experiments.ipynb` (완료)
6. 리포트 작성: `reports/analysis/report.md` (완료)
7. Streamlit 대시보드·배치 채점: `app/app.py`, `src/score_latest.py` (완료)
8. 데이터 클리닝·고도화 후보 실험: `notebooks/6.0-data-cleaning-enrichment.ipynb` (완료)
9. v3 운영 전환·확률 보정·주간 모니터링: `src/calibrate.py`, `src/monitor.py`, `scripts/run_weekly.ps1` (완료)
10. 다음 주 순위 예측: `notebooks/7.0-rank-prediction.ipynb` (배치·대시보드 연결)

**완료 기준 (모두 충족)**
- 시간 순서 검증에서 로지스틱 회귀 AUC 0.8342 > 기준 모델(순위만) 0.8166
- v2 AUC 0.8769, v3 AUC 0.8926. 검증 창 3개에서 v2가 v1보다, v3가 v2보다 높다
- v3+Platt 보정 ECE 0.0263 (원확률 0.0444), AUC 0.8926 유지
- `python -m src.score_latest` 실행 시 40행 `stay_scores_<날짜>.csv` 생성, `python -m src.monitor`가 품질·경보 리포트 생성
- 대시보드에서 위험·경계·안정 3구간 판정과 KPop 사례 확인 가능
- 다음 사이클 계획: `reports/planning/next_cycle_plan.md` (v3 운영 안정화 + 프로모션 A/B 파일럿)
- 2026-12-11 모의 리허설: 8주 1,587행으로 배정→로그→국가별 결과→futility 파이프라인 검증. 실제 집행이 없어 인과 효과는 아니다. 상세: `reports/pilot/pilot_rehearsal_2026-12-11.md`
- 2026-12-21 12주 A/B 설계를 승인했다(본인, 집행 없음). Supabase `promo_log` 테이블 생성·연결을 확인했고, 2026-12-20 원본이 들어온 12-23에 첫 배정(`data/processed/promo_assignment_2026-12-20.csv`, 102행)을 만들었다. 실제 집행 채널이 없어 비용·준수 기록은 남기지 않고, 배정·로그·결과 경로만 모의로 확인했다. 승인·예산은 `references/experiment_approval_2026-12.md`, 주간 절차는 `references/experiment_runbook_2026-12.md`를 따른다.

## 7. 결과

### 7-1. 데이터 요약 (1.0-data-understanding)
- 분석 기간: 2023-06-18 ~ 2026-11-29 주 (181주, week는 집계 주의 마지막 날인 일요일). 2026-12-06 주는 정답 칸 계산에만 사용
- 표본 수 (주×작품, 마지막 주 제외): 7,240
- 작품 수 (카테고리×작품 쌍): 2,864. 그중 1주만 등장 1,075개(37.5%), 작품 평균 잔류율 37.7%
- 전체 잔류율: 56.17% (4,067개)
- 카테고리별 잔류율: Films (English) 48.01%, Films (Non-English) 54.53%, TV (English) 57.85%, TV (Non-English) 64.31%
- 국가별 파일과 연결된 비율: 98.04% (7,240행 중 7,098행). 연결되지 않은 142행은 Top 10에 든 국가 수를 0으로 처리

### 7-2. 작품 속성과 잔류/이탈 요인 (2.0-eda, 3.0-modeling)
- 작품 단위 공통점 (2.0-eda 6절, `title_attributes.csv`):
  - 작품 평균 잔류율: TV (Non-English) 48.7% > Films (Non-English) 39.0% > TV (English) 36.4% > Films (English) 29.0%
  - 언어: 비영어가 영어보다 영화 +10.0%p, TV +12.3%p 높아 두 포맷에서 일관
  - 러닝타임: TV는 Q1 21.2% → Q4 55.1%로 오르지만, 영화는 29.7% → 35.8%로 평평
  - 재진입 작품(2회 이상 진입, 230개·8.0%) 평균 잔류율 45.0% > 한 번만 이어진 작품 37.1%
  - 가장 큰 차이는 TV (Non-English) 48.7% vs Films (English) 29.0%, 19.7%p
  - 장르·공개일·오리지널 여부는 원본에 없어 제외. 시즌 수는 `season_title`이 주간 방송 회차를 담아(Raw 91개) 사용하지 않음
- 행 단위 성과 지표 (2.0-eda):
  - 순위가 가장 강한 단일 신호 (1위 잔류율 98.2% → 10위 20.0%, 5위 57.9%와 6위 46.1% 사이가 경계)
  - 조회수 5분위 29.6% → 91.5%, Top 10 국가 수 33.6%(1~10개국) → 92.8%(61개국 이상), 시청 시간 31.5% → 93.2%
  - 변수끼리 상관이 높음 (순위–조회수 -0.73, 시청 시간–국가 수 0.75). 모델에는 대표 변수만 넣는다
  - 누적 주수는 비단조(1주 61.8%, 8~15주 55.0%, 16주+ 74.4%)로 선형 신호가 약하다
  - 카테고리 단독 효과는 행 단위로 작음 (48.0~64.3%). 작품 단위로는 29.0~48.7%까지 벌어짐(1주 작품이 0으로 잡힘)
- 모델에서 본 중요 변수 (3.0-modeling):
  - 로지스틱 표준화 계수: 로그 조회수 +1.28 > 순위 -0.59 > 국가 수 +0.24. 카테고리는 통제 후에도 효과가 남음 (TV (Non-English) +2.51 > Films (Non-English) +1.98 > TV (English) +1.41)
  - 트리 변수 중요도: 순위 0.370 > 국가 수 0.282 ≈ 로그 조회수 0.274 > 카테고리 0.018~0.037
  - 가설 직접 검증(단일 변수 로지스틱, 같은 시간 분할): 순위만 0.8166 > 조회수만 0.7530 > 국가 수만 0.7394, 조회수+국가 수 0.7577. "순위보다 조회수·국가 수가 더 낫다"는 가설은 기각. 조회수의 우위는 다변량 계수(+1.28)에서만 나타난다
  - 두 모델 모두 숫자 3개(순위·조회수·국가 수)가 주력, 카테고리는 보조
  - 정리: 작품 속성(특히 언어) 차이는 인기 통제 후에도 일부 남지만, 잔류를 가장 잘 가르는 신호는 그 주 성과 지표다

### 7-3. 모델 성능 비교 (3.0-modeling)
- 학습 기간: 2023-06-18 ~ 2025-12-28 (133주, 5,320행) / 검증 기간: 2026-01-04 ~ 2026-11-29 (48주, 1,920행)
- 시간 순서 분할(과거로 학습, 미래로 검증), 분류 기준 확률 0.5

| 모델 | ROC-AUC | 정밀도 | 재현율 | F1 |
|---|---|---|---|---|
| 기준 모델 (순위만) | 0.8166 | 0.7274 | 0.8035 | 0.7636 |
| 로지스틱 회귀 | 0.8342 | 0.7799 | 0.7747 | 0.7773 |
| 트리 모델 (랜덤포레스트) | 0.8262 | 0.7907 | 0.7459 | 0.7676 |

- 계산기 모델: 로지스틱 회귀 (`models/stay_logistic.joblib`)
- 추가 실험 (5.0-model-experiments): 이력 변수(전주 순위·순위 변화·조회수 변화율·연속 주수)를 더하고 모델을 키우자 성능이 올랐다

| 모델 (v2, 변수 확장) | ROC-AUC | 정밀도 | 재현율 | F1 |
|---|---|---|---|---|
| 로지스틱 v2 | 0.8664 | 0.7971 | 0.7987 | 0.7979 |
| HistGradientBoosting | 0.8704 | 0.8191 | 0.7987 | 0.8087 |
| 랜덤포레스트 (튜닝) | 0.8769 | 0.8205 | 0.8150 | 0.8177 |

- 랜덤포레스트 v2는 실험 모델(`models/stay_rf_v2.joblib`)로 남긴다. 전주 데이터가 필요해 계산기 대시보드는 v1 유지
- 검증 창 3개(2025 상·하반기, 2026) 모두 v2 로지스틱이 v1보다 AUC +0.026~+0.032

#### v3 운영 모델 + Platt 보정 (6.0, `src/calibrate.py`)
- v3는 v2 변수에 국가 분포, 재진입 이력, 시즌·시기, 보정 런타임을 더한 랜덤포레스트다. 검증 2026 AUC 0.8926, F1 0.8337 (v2 0.8769 / 0.8177)
- Platt 보정은 학습 구간 OOF(TimeSeriesSplit 5폴드)로 적합했다. 검증 2026에서 Brier 0.1343 → 0.1330, ECE 0.0444 → 0.0263, AUC는 0.8926 유지
- 보정 후 구간: 위험 32.1%(실제 잔류 13.3%) / 경계 23.4%(47.4%) / 안정 44.5%(87.6%). 상세 표는 `reports/model/model_calibration.md`
- 운영 bundle: `models/stay_rf_v3_calibrated.joblib`. 상세 수치와 비용 최소 임계값(1:1 0.49, 1:2 0.35, 1:3 0.30)은 같은 리포트에 있다

#### 다음 주 순위 예측 (7.0, 배치·대시보드 연결)
- 잔류한 작품의 다음 주 순위를 HistGradientBoosting(절대오차)으로 예측한다. 검증 2026 MAE 1.53(현재 순위 유지 2.27), ±1 이내 58.5%, 정확히 일치 22.7%
- 검증 창 3개(2025 상·하반기, 2026) 모두 MAE가 0.45~0.74 낮았다. 8위→2위 같은 큰 변동은 놓친다
- `python -m src.score_latest`가 `pred_rank`를 채우고, 대시보드 후보·전체 표와 상세 패널에 "잔류 시 예상 순위"로 표시한다. 모델은 `models/rank_hgb.joblib`(Git 제외), 상세는 `reports/model/rank_prediction.md`

### 7-4. 비즈니스 인사이트 (4.0-insight)
- 잔류 확률 구간별 실행 제안 (v3 보정, 검증 2026, 1,920행):
  - 위험(<0.3, 32.1%): 실제 잔류율 13.3% — 프로모션 자원을 신작·경계 구간으로 이동
  - 경계(0.3~0.7, 23.4%): 실제 잔류율 47.4% — 홈 노출·SNS 프로모션을 집중할 구간
  - 안정(>0.7, 44.5%): 실제 잔류율 87.6% — 개입 없이 관찰만
- 오류의 비즈니스 비용 (확률 0.5 기준): FP 181건(마케팅비 낭비) vs FN 171건(기회 손실)
  - 비용 최소 임계값: 기회 손실이 낭비의 2배면 0.35, 3배면 0.30. 기본 0.5는 두 비용이 같을 때 최적
  - 기본 0.5 유지. 놓침을 줄이는 캠페인은 0.35~0.4, 낭비를 줄이는 캠페인은 0.6으로 조정

### 7-5. 대표 사례: KPop Demon Hunters
- 실제 Top 10 이력: 첫 주 2025-06-22(2위), 마지막 주 2026-11-08(10위), 69주 Top 10. 연속 구간 63주 → 4주 → 2주
- v3 보정 모델: 초반 확률 0.95~0.96(안정), 마지막 주 0.374(경계)로 이탈을 확신하지 못했다. v2는 마지막 주를 0.088(위험)로 맞혔지만, v3는 팬덤형 작품의 급락을 과신하지 않는다
- v3가 위험(<0.3)으로 본 주는 2주뿐이고 둘 다 실제 잔류. 후반 재진입이 잦은 작품은 평균 패턴보다 오래 버티므로, 위험 구간이라도 저비용 모니터링은 유지

### 7-6. 최신 주 배치 채점 (src/score_latest.py)
- 실행: `python -m src.score_latest` (기본: 최신 주, `--week`로 특정 주 지정, 기본 모델 v3+Platt)
- 2026-12-06 주 40개 작품 결과: 안정 16 / 경계 11 / 위험 13 → `data/processed/stay_scores_2026-12-06.csv`
- 2026-12-20 주 40개 작품 결과: 안정 21 / 경계 6 / 위험 13 → `data/processed/stay_scores_2026-12-20.csv`. 경계 후보 6개는 `data/processed/promo_targets_2026-12-20.csv`
- 실행하면 CSV와 함께 Supabase `netflix_weekly_scores`·`netflix_scoring_runs`에 upsert한다(키가 있을 때). 실패해도 CSV는 남는다
- 업로드 직후 `verify_week`로 행 수·구간 분포·모델 버전·실행 요약을 다시 읽어 대조한다. 어긋나면 CSV는 남기고 종료 코드 4로 멈춰 낡은 화면이 배포되지 않게 한다. 키가 없으면 검증 없이 업로드만 생략한다
- 대시보드 「📊 주간 채점」 탭: 주차 선택 → 위험·경계·안정 개수와 작품별 확률 표, CSV 내려받기. 정적 대시보드는 선정 작품 확률을 API로 계산하고, Streamlit 앱도 같은 v1 계산기를 따로 제공한다. 일괄 계산 표 아래 '계산할 작품'에서 하나를 고르면 그 작품의 순위·조회수·국가 수·카테고리로 계산기 입력값이 바뀐다. 선정 작품 포스터는 '작품 조건' 카드에 표시된다(`references/title_details.json`의 TMDB 포스터 주소 사용).
- 위험 상위: Lupin(10위) 9.1%, Alicia's Law(9위) 11.5%, Never Surrender(8위) 12.4%, Hanuman Ansh(10위) 12.5%, The Blue Road(8위) 13.7%
- 2026-11-29 주 결과와 `top10_global_enriched.csv`의 v3 입력이 같음을 확인(확률 차이 3.3e-16). 배치는 노트북과 같은 `src/features.py` 파이프라인을 쓴다
- 주간 모니터링: `python -m src.monitor` → `reports/monitoring/monitoring_<날짜>.md`, `promo_targets_<날짜>.csv`. 품질 7항목, 악화 경보, 신규 진입, Top10 이탈, 위험·경계 상위를 남긴다. 악화 경보 중 2주 전 Top10에 없던 작품은 「전주 신규」로 표시한다. 신규 진입 첫 주는 목표 주가 바뀌며 확률 변동이 크므로 실제 이탈 위험과 구분해 해석한다
- 2026-12-06 경계 후보는 11개다(`data/processed/promo_targets_2026-12-06.csv`). 프로모션 후보는 0.5에 가까운 순으로 정렬하며, 확률이 낮을수록 개입 효과가 크다는 뜻은 아니므로 확률 자체는 참고값으로 둔다. 주간 대시보드도 같은 0.5 근접 기준을 기본 정렬로 쓰고, 마케팅 우선순위는 보조 정렬로 둔다
- `python -m src.assign`은 후보를 작품×국가 386행으로 1:1 배정한다(2026-12-06: treatment 192 / control 194). 국가별 표본이 적어 국가 층화 대신 작품 층화·국가 고정효과를 쓴다

### 7-7. 데이터 클리닝·고도화와 v3 운영 전환 (6.0)
- 원본 품질: 284주 연속·주×카테고리 10행·중복 0으로 구조는 양호. 분석 기간 국가 수는 93개 고정
- 보정: 제목 표기 변형 1건(`key_norm`), 재진입 시 리셋되는 누적 주수(전체 14행), TV 런타임 0(175행·51작품)을 `hours/views`로 보정
- 고도화: 국가 분포(최고·중앙 순위, Top3·Top5 비중, 국가 수 변화), 이력(재진입 간격·진입 회차·과거 최고 순위·과거 잔류율), 시즌·시기, 보정 런타임
- v3 랜덤포레스트: 검증 AUC 0.8926, F1 0.8337 (v2 0.8769·0.8177). 검증 창 3개 모두 상승
- 산출물: `data/processed/top10_global_enriched.csv`, `data/processed/title_attributes_clean.csv`, `models/stay_rf_v3.joblib`(원 모델), `models/stay_rf_v3_calibrated.joblib`(운영), `reports/analysis/data_quality_report.md`
- 대시보드 계산기(v1)는 그대로, 주간 배치(v3+Platt)와 「주간 채점」 탭(Supabase 읽기)의 역할 분리는 유지한다

### 7-8. 홀드아웃 평가 (2025 검증 → 2026 시험)
- 운영 모델과 별도로 2026년을 학습·검증에 쓰지 않은 모델의 일반화를 확인했다. v3 설정(500 trees, max_depth=None)을 고정하고 학습 2023-06-18~2024-12-29(3,240건), 검증 2025(2,080건), 시험 2026(1,920건)으로 나눴다
- 결과: 검증 2025 AUC 0.8762·F1 0.8095·정확도 78.3%, 시험 2026 AUC 0.8820·F1 0.8218·정확도 80.1%. 시험 구간 실제 유지율은 안정 89.9%·경계 41.5%·위험 11.4%로 구간 분리가 유지됐다
- 운영 모델(≤2025 학습, 2026 검증) AUC 0.8926·정확도 81.7%와 비교해도 시험 성능이 0.01 안쪽으로 유지됐다. 따라서 대시보드·배치는 운영 모델을 유지하고, 이 평가는 일반화 근거로 쓴다
- 한계: v3 설정을 이전에 2026 검증으로 골랐으므로 **설정 고정 홀드아웃**이다. 완전 독립 시험은 2027 상반기 창으로 확인한다. 규칙은 `references/holdout_2027_protocol.md`에 2026-12-17 동결했고, 2027-07-04 주 원본이 들어오면 `python -m src.holdout_2027`로 한 번만 실행한다. 상세: `reports/model/holdout_2026.md`

### 7-9. 주간 모델 드리프트 점검 (src/drift.py)
- 실행: `python -m src.drift` → `reports/model/drift_<최신 채점 주>.md`, `data/processed/drift_metrics_<최신 채점 주>.csv`
- 정답은 한 주 늦게 확정되므로, 채점 CSV와 정답(`stay`)을 붙일 수 있는 최근 12주만 평가한다. 아직 정답이 없는 주는 리포트에 남긴다
- 정답은 원본 TSV에서 매번 다시 계산한다(한 주 더 앞선다). 원본이 없으면 저장된 `top10_global_labeled.csv`를 쓴다(`--stored`로 강제)
- 운영 기준: AUC 하한 0.8726(검증 0.8926 − 0.02), ECE 상한 0.05. 표본이 200행 미만이면 판정을 보류한다
- 판정은 정상·주의·악화·보류다. 점 추정이 기준을 넘어도 주 단위 블록 부트스트랩 95% CI(200회)가 기준을 포함하면 `주의`, CI 전체가 기준을 벗어나면 `악화`다
- 2026-12-20 기준: 2026-10-11~12-13 10주 400행, AUC 0.8880(95% CI 0.856~0.918), ECE 0.0406(95% CI 0.032~0.089), Brier 0.1352 → 판정 `정상`. 구간별 실제 잔류율은 안정 86.7%·경계 43.9%·위험 11.5%로 검증 2026 참조값(89.9/41.5/11.4)과 크게 벗어나지 않았다
- 주별 ECE는 40행 안팎이라 변동이 크다. 한 번의 위반은 다음 주 점검과 함께 판단하고, 반복되면 `python -m src.calibrate`로 재보정한다
- `scripts/run_weekly.ps1`은 모니터링 다음에 드리프트를 실행한다. 기준 위반은 배포를 막지 않고 로그만 남긴다(`--strict`면 주의·악화에서 종료 코드 1)

## 8. 한계
- 매출·구독자 데이터가 없어 ROI를 계산할 수 없다.
- 상관관계만 볼 수 있고 인과관계는 검증할 수 없다.
- 10위 밖 순위 정보가 없다.
- 2023년 6월에 순위 기준이 바뀌었다.
- 데이터 첫 주와 마지막 주에 걸친 작품은 실제 체류 기간이 잘려 있다.
- 작품 속성 분석은 작품 단위 2,864행이고 1주만 등장한 작품이 37.5%라, 속성 효과가 인기·진입 시기와 섞여 있다. 장르·공개일·오리지널/라이선스 여부는 원본에 없어 검증하지 못했다.
- v3 확률 보정은 검증 2026 한 창에서만 확인했다. 시장 구조가 바뀌면 `python -m src.calibrate`로 재보정하고 ECE를 다시 본다.
- 모니터링 경보는 관측 규칙(구간 악화·확률 급락)이지 인과 판정이 아니다. 경보가 곧 이탈을 뜻하지 않는다.

## 9. 사용 도구
- `pandas`, `numpy`, `matplotlib`, `seaborn`, `scikit-learn`
- Jupyter Notebook, helpycode, Helpy Chat, Antigravity IDE, GitLab
- Streamlit
- Supabase (PostgREST, 주간 채점 결과 저장·조회)
- mistune (마크다운 리포트 → 그림 내장 HTML)

