# 데이터 품질·고도화 리포트

- 작성일: 2026-12-10 (v3 운영 전환 반영 2026-12-11)
- 대상: `data/raw/all-weeks-global.tsv`, `data/raw/all-weeks-countries.tsv`
- 재현: `notebooks/6.0-data-cleaning-enrichment.ipynb` 실행 후 `python -m src.calibrate`
- 원칙: v3 고도화 결과를 운영 배치(`src/score_latest.py`)에 반영했다. 대시보드 계산기(`app/app.py`)는 전주 정보가 필요 없어 v1을 유지한다. 확률 보정·임계값은 `reports/model/model_calibration.md` 참고.

## 1. 품질 점검 요약

| 점검 | 결과 | 기준 | 판정 |
|---|---|---|---|
| 주차 간격 | 2021-07-04 ~ 2026-12-06 (284주) | 7일 간격, 빠진 주 없음 | 통과 |
| 주×카테고리 행 수 | 10행 | 10행 | 통과 |
| 중복(주·카테고리·작품·시즌) | 0건 | 0건 | 통과 |
| 순위 범위 | 1~10 | 1~10 | 통과 |
| 분석 기간 조회수 결측 | 0건 | 0건 | 통과 |
| 분석 기간 주당 국가 수 | 93~93개 | 변동 없음 | 통과 |
| 국가 파일 중복(주·국가·카테고리·순위) | 0건 | 0건 | 통과 |
| 제목 표기 변형(전체) | 1건 | 0건 | 확인 |
| 누적 주수 리셋 의심(전체) | 14건 | 0건 | 확인 |
| 분석 기간 런타임 0 | 175건 | 0건 | 확인 |

구조 자체는 양호하다. `확인` 3건은 원본의 한계이거나 의미를 보정해야 하는 항목이며, 아래에서 처리했다.

## 2. 발견한 이슈와 처리

### 2-1. 제목 표기 변형 1건

`Films (Non-English)`의 `A Woman With No Filter`와 `A Woman with No Filter`가 다른 키로 잡혔다. 분석 기간(2023-06-18~)에는 한 표기만 있어 정답·건수에는 영향이 없지만, 전체 이력 계산이 끊기므로 `key_norm`(소문자·공백·곱은따옴표 정규화)으로 합쳤다. `key`는 표시용 원문으로 남겼다.

### 2-2. `cumulative_weeks_in_top_10`은 재진입 시 리셋된다

원본 필드는 "Top 10에 든 모든 주의 합"이 아니라 **현재 진입 구간의 누적 주수**로 보인다. 예를 들어 `Aftermath`는 2021년 2주 후 2025-02-16에 재진입하며 값이 1로 돌아간다. 전체 14건, 분석 기간 11건에서 실제 누적과 차이가 났다.

- 원본 필드는 그대로 두고, 전체 누적 `true_cum_weeks`를 별도로 만들었다.
- 진입 회차 `entry_no`, 재진입 간격 `weeks_since_prev`도 함께 만들었다.
- 기존 README·컬럼 설명표의 "모든 주를 더한 값" 설명은 이 동작과 맞지 않아 재진입 리셋 기준으로 수정했다.

### 2-3. 런타임 0은 TV의 결측 신호

런타임 0은 분석 기간 175행(51작품)이며 전부 TV다. 원본 런타임과 `weekly_hours_viewed / weekly_views`(실효 런타임)의 상관은 0.897이었다.

- 런타임 0의 실효 런타임 중앙값: 7.62시간
- 런타임 >0의 실효 런타임 중앙값: 2.25시간

`runtime > 0`이면 원본, 0·결측이면 실효 런타임을 쓰는 `runtime_clean`을 만들었다. 작품 속성표(`title_attributes_clean.csv`)의 런타임 결측은 28개 → 0개가 됐다.

### 2-4. `n_countries = 0` 142행은 오류가 아니다

국가별 파일과 7,098행(98.04%)이 매칭됐고, 매칭되지 않은 142행은 어떤 국가의 Top 10에도 들지 않은 작품이다. 예를 들어 `KPop Demon Hunters`의 2026-10-04 주는 국가 파일에 존재하지 않는다. 기존 규칙대로 `n_countries = 0`으로 둔다.

### 2-5. 국가 집합은 분석 기간에 고정

국가 파일은 94개 국가·지역으로 시작하지만 Russia가 2022-03-06 주부터 빠져 93개가 된다. 분석 시작(2023-06-18) 이후에는 93개가 유지되므로 `n_countries` 비교에 문제가 없다.

## 3. 고도화 변수

`data/processed/top10_global_enriched.csv` (7,240행 × 48열, 2023-06-18~2026-11-29, 잔류율 56.17%)

| 묶음 | 변수 |
|---|---|
| 국가 분포 | `n_countries`, `best_country_rank`, `median_country_rank`, `std_country_rank`, `n_countries_top3`, `n_countries_top5`, `n_countries_rank1`, `share_top3`, `share_top5`, `n_countries_prev`, `best_country_rank_prev`, `median_country_rank_prev`, `n_countries_delta` |
| 이력 | `weeks_since_prev`, `true_cum_weeks`, `entry_no`, `best_rank_before`, `prior_stay_rate`, 기존 v2 이력 변수 |
| 작품·시즌 | `runtime_clean`, `season_no`, `part_no`, `is_limited`, `is_multi_part`, `is_raw` |
| 시기 | `month`, `week_of_year` |

모든 이력 변수는 `(category, key_norm)`별로 정렬해 전주까지만 shift했다. 정답은 전체 타임라인에서 만든 뒤 마지막 주(2026-12-06)를 제외하고 분석 기간으로 잘랐다.

## 4. v2 vs v3 모델 비교

- 검증: 시간 순서 분할(학습 ≤ 2025-12-28, 검증 2026-01-04~2026-11-29)
- 모델: 랜덤포레스트(500 trees, `min_samples_leaf=3`, `max_features="sqrt"`), seed 42
- v2: 5.0과 같은 변수·설정으로 재현
- v3: v2 변수 + 국가 분포·이력·시즌·시기·보정 런타임

| 모델 | ROC-AUC | 정밀도 | 재현율 | F1 |
|---|---|---|---|---|
| v2 랜덤포레스트 | 0.8769 | 0.8205 | 0.8150 | 0.8177 |
| v3 랜덤포레스트 | **0.8926** | **0.8286** | **0.8389** | **0.8337** |

- v3 AUC는 seed 3개(42, 7, 2024)에서 **0.8928 ± 0.0005**로 안정적이다.
- 검증 창 3개 모두 v3가 높다.

| 검증 창 | v2 AUC | v3 AUC | 차이 |
|---|---|---|---|
| 2025 상반기 | 0.8645 | 0.8734 | +0.0089 |
| 2025 하반기 | 0.8776 | 0.8911 | +0.0135 |
| 2026 | 0.8769 | 0.8926 | +0.0158 |

- 변수 중요도 상위 5: `weekly_rank` 0.1631, `n_countries` 0.1017, `log_views` 0.0976, `runtime_clean` 0.0592, `std_country_rank` 0.0428.

## 5. 산출물

| 경로 | 내용 |
|---|---|
| `data/processed/top10_global_enriched.csv` | 정제 키 + 고도화 변수 (7,240행 × 48열) |
| `data/processed/title_attributes_clean.csv` | 보정 런타임을 쓴 작품 속성표 (2,864행 × 13열) |
| `models/stay_rf_v3.joblib` | v3 원 모델 |
| `models/stay_rf_v3_calibrated.joblib` | v3+Platt 운영 모델 (배치용) |
| `reports/figures/roc_curves_v3.png` | v2 vs v3 ROC |
| `reports/figures/fold_auc_v3.png` | 검증 창별 AUC |
| `reports/figures/rf_v3_importance.png` | v3 변수 중요도 |

## 6. 한계와 후속 작업

- `cumulative_weeks_in_top_10`의 리셋 동작은 데이터에서 관찰한 것이며 Netflix 공식 문서로 확인한 것은 아니다.
- `runtime_clean`은 TV에서 `hours/views`로 만든 대체값이다. 실제 회차 길이가 아니다.
- 국가 분포는 같은 주 정보이며, 프로모션 인과 효과를 의미하지 않는다. 확률은 여전히 개입 없는 자연 잔류 확률이다.
- v3 운영 전환은 완료했다. `src/score_latest.py`가 `stay_rf_v3_calibrated.joblib`을 읽고 Supabase 모델 버전도 `rf_v3_calibrated`로 쓴다. 계산기 v1과 대시보드의 Supabase 읽기 역할 분리는 유지한다.
- 보정 결과는 검증 2026 한 창에서만 확인했다. 시장 구조가 바뀌면 `python -m src.calibrate`로 재보정한다.
- README §3과 `references/column_dictionary.md`에 `cumulative_weeks_in_top_10`의 재진입 리셋 동작을 반영했다.
