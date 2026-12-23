# 테이블 구성·관계 분석

- 데이터 출처: Netflix Top 10 (https://www.netflix.com/tudum/top10), 다운로드 2026-12-09
- 원본 컬럼 의미는 `references/column_dictionary.md`, EDA 내용은 `reports/analysis/eda_report.md` 참고
- 확인 시점: 2026-12-10

## 1. 데이터 흐름

```text
원본 TSV (data/raw/, 수정 금지)
  ├── all-weeks-global.tsv ──────────────┐
  └── all-weeks-countries.tsv ───────────┤
                                         ▼
중간 산출물 (data/interim/)
  ├── all-weeks-global.csv   원본 사본(CSV)
  └── country_counts.csv     주 × cat2 × key별 Top 10 국가 수
                                         ▼
분석용 데이터 (data/processed/)
  ├── top10_global_labeled.csv   정답 칸(stay) 포함, 7,240행
  ├── top10_global_enriched.csv  v3 고도화 변수 포함, 7,240 × 48
  └── title_attributes.csv       작품 속성표, category × key당 1행, 2,864행
                                         ▼
모델 (models/)                         배치 결과 (data/processed/)
  stay_logistic.joblib (v1, 계산기)      stay_scores_<주>.csv
  stay_rf_v3_calibrated.joblib (운영)    stay_alerts_<주>.csv
                                         ← src/score_latest.py, src/monitor.py
                                         ▼ (키가 있을 때, src/store.py)
Supabase (public)
  ├── netflix_weekly_scores   주 × 작품 채점 결과
  ├── netflix_scoring_runs    주차별 요약 1행
  └── promo_log               프로모션 A/B 배정·집행 로그(현재 모의)
```

## 2. 공통 키 규칙

| 이름 | 정의 | 쓰는 곳 |
|---|---|---|
| `week` | 집계 주의 마지막 날(일요일). 간격 7일 | 모든 테이블 |
| `key` | season_title이 "N/A"가 아니면 season_title, 없으면 show_title (원본에 key 컬럼은 없음) | labeled, country_counts, scores |
| `cat2` | category의 앞부분(`Films` / `TV`). 국가별 파일과 연결할 때 사용 | country_counts, labeled, scores |
| 카테고리 표기 차이 | global은 4종(`Films/TV × English/Non-English`), countries는 2종(`Films/TV`) | 조인 시 cat2로 맞춤 |

## 3. 테이블 목록

파일 크기·기간은 2026-12-21 확인 기준이다. 가공 파일은 마지막 생성 주에 따라 다를 수 있다.

| 파일 | 행 × 열 | 기간(주) | 단위 | 비고 |
|---|---|---|---|---|
| `data/raw/all-weeks-global.tsv` | 11,440 × 9 | 2021-07-04 ~ 2026-12-20 (286주) | 주 × 카테고리 × 순위 | 카테고리 4종 × 10위 × 286주 = 11,440행. 결측: season_title·runtime·weekly_views 일부 |
| `data/raw/all-weeks-countries.tsv` | 532,660 × 8 | 2021-07-04 ~ 2026-12-20 (286주) | 주 × 국가 × 카테고리 × 작품 | 94개국, 카테고리 2종. 일부 국가·주 누락(러시아 등, 7절) |
| `data/interim/all-weeks-global.csv` | 11,360 × 9 | 2021-07-04 ~ 2026-12-06 | 원본 사본 | 1.0에서 변환 저장한 시점 사본. 2026-12-23 원본 11,440행과 다르다 |
| `data/interim/country_counts.csv` | 73,041 × 4 | 2021-07-04 ~ 2026-12-06 | 주 × cat2 × key | `n_countries` = 같은 주·카테고리·key의 국가 수 |
| `data/processed/top10_global_labeled.csv` | 7,240 × 13 | 2023-06-18 ~ 2026-11-29 (181주) | 주 × 카테고리 × 작품 | 정답 칸 `stay` 포함. 잔류 4,067(56.17%) |
| `data/processed/title_attributes.csv` | 2,864 × 13 | 2023-06-18 ~ 2026-11-29 | 카테고리 × 작품 | labeled를 작품 단위로 집계. 1주만 등장 1,075개(37.5%) |
| `data/processed/stay_scores_2026-12-06.csv` | 40 × 10 | 2026-12-06 (1주) | 주 × 카테고리 × 작품 | v3+Platt 예측 `prob`, 구간 `band`, `model_version` |
| `data/processed/stay_alerts_2026-12-06.csv` | 47 × 9 | 2026-12-06 (1주) | 주 × 카테고리 × 작품 | 악화 경보 15 + 신규 16 + 이탈 16. `alert` 열 참고. 2026-12-13부터 「전주 신규」 열이 붙어 10열 |
| `data/processed/promo_targets_2026-12-06.csv` | 11 × 12 | 2026-12-06 (1주) | 주 × 카테고리 × 작품 | 경계(0.3~0.7) 프로모션 후보. 0.5에 가까운 순 |
| `data/processed/promo_assignment_2026-12-06.csv` | 386 × 13 | 2026-12-06 (1주) | 주 × 카테고리 × 작품 × 국가 | 1:1 A/B 배정. treatment 192 / control 194 |

### 3-2. Supabase 테이블 (`public`)

| 테이블 | 유일키 | 단위 | 비고 |
|---|---|---|---|
| `netflix_weekly_scores` | `(week, category, show_title, season_title)` | 주 × 카테고리 × 작품 | CSV 채점 결과와 같은 열 + `model_version`, `scored_at`. anon은 select만 가능(RLS) |
| `netflix_scoring_runs` | `week` | 주 | `row_count`, `n_risk`, `n_edge`, `n_stable`, `model_version`. 주차당 1행으로 덮어씀 |
| `promo_log` | `assignment_id` | 주 × 카테고리 × 작품 × 국가 | 프로모션 A/B 로그. 실제 집행 기록은 없고 모의 로그까지 확인했다. 처치는 `home_slot+local_push` 1행. 쓰기는 service 키만 사용(`supabase_promo_log.sql`) |

## 4. 컬럼 구성 요약

### 4-1. 원본 공통 (global 9열 / countries 8열)

- 위치·식별: `week`, `category`, `weekly_rank`, `show_title`, `season_title`
- 측정값(global만): `weekly_hours_viewed`, `runtime`, `weekly_views`
- 이력: `cumulative_weeks_in_top_10` (연속 주수가 아닌 누적 주수)
- countries 추가: `country_name`, `country_iso2` (순위만 있고 시청 시간·조회수 없음)

### 4-2. labeled가 추가한 4열

| 컬럼 | 계산식 |
|---|---|
| `key` | 2절 규칙 |
| `cat2` | category 앞부분 |
| `stay` | 같은 key가 `week + 7일`에 같은 category로 존재하면 1, 없으면 0 |
| `n_countries` | country_counts에서 조인, 없으면 0 |

### 4-3. scores가 추가한 2열

| 컬럼 | 의미 |
|---|---|
| `prob` | 다음 주 잔류 확률 (0~1) |
| `band` | `prob < 0.3` 위험, `0.3 ~ 0.7` 경계, `> 0.7` 안정 |

### 4-4. title_attributes의 열 (`src/features.py`의 `build_title_attributes`)

| 컬럼 | 의미 |
|---|---|
| `category`, `cat2`, `lang` | 카테고리 4종, 영화/TV, 영어/비영어 |
| `key`, `show_title` | 작품 키와 표시용 작품명 |
| `runtime_h` | 그 작품 행들의 `runtime` 중앙값 (시간). `runtime` 0은 결측 처리 |
| `n_weeks` | 분석 기간 중 Top 10에 든 주 수 |
| `first_week`, `last_week` | 첫·마지막 Top 10 주 |
| `max_streak` | 가장 긴 연속 주수 (7일 간격 기준) |
| `n_entries` | 진입 구간 수. 2 이상이면 재진입한 작품 |
| `stay_rate` | 그 작품 주들의 `stay` 평균 (작품 평균 잔류율) |
| `multi_week` | `n_weeks >= 2`이면 1 (2주 이상 등장) |

- 시즌 수는 넣지 않는다. `season_title`이 주간 방송 회차를 담는 경우가 있어(Raw 91개) 시즌 수로 셀 수 없다.

## 5. 테이블 관계

```mermaid
erDiagram
    GLOBAL_WEEKLY {
        date week PK
        string category PK
        string key PK
        int weekly_rank
        int weekly_hours_viewed
        float runtime
        float weekly_views
        int cumulative_weeks_in_top_10
    }
    COUNTRY_WEEKLY {
        date week PK
        string cat2 PK
        string key PK
        string country_name PK
        string country_iso2
        int weekly_rank
    }
    COUNTRY_COUNTS {
        date week PK
        string cat2 PK
        string key PK
        int n_countries
    }
    LABELED {
        date week PK
        string category PK
        string key PK
        int weekly_rank
        int stay
        int n_countries
    }
    STAY_SCORES {
        date week PK
        string category PK
        string key PK
        float prob
        string band
    }
    GLOBAL_WEEKLY ||--o{ COUNTRY_WEEKLY : "week + cat2 + key"
    COUNTRY_WEEKLY ||--o{ COUNTRY_COUNTS : "국가 수 집계"
    GLOBAL_WEEKLY ||--o{ LABELED : "week + category + key, 2023-06-18 이후"
    LABELED ||--o{ STAY_SCORES : "같은 스키마, 최신 주"
```

관계 설명:

- global 1행(주·카테고리·작품) ↔ countries N행(그 작품이 Top 10에 든 국가들). 카디널리티는 국가 수에 따라 0~94.
- labeled는 global 분석 기간 행과 1:1 (7,240행 = 기간 내 global 행 수). `n_countries`만 country_counts에서 1:1로 붙는다.
- scores는 구조가 labeled와 같고 주만 다른 결과 테이블이다(정답 칸 없음).
- title_attributes는 labeled를 `(category, key)`로 묶은 파생 테이블이다(2,864행). 주 단위 분석과 별개로 작품 단위 비교에 쓴다.
- Supabase `netflix_weekly_scores`는 배치 CSV를 주차별로 누적한 결과이고, `netflix_scoring_runs`는 그중 한 주를 요약한 1행이다.

## 6. 파생 규칙

1. 분석 기간: `weekly_views`가 있는 첫 주(2023-06-18)부터. 라벨 데이터는 2026-11-29까지다. 2026-12-06은 정답 칸 계산에만 쓰고, 이후 주는 채점 결과만 쌓는다.
2. `stay`: 다음 주에 같은 key·category가 있는지로 계산. 마지막 주는 다음 주가 없어 제외.
3. `n_countries`: `countries.groupby(["week", "cat2", "key"])["country_name"].nunique()`. 조인 실패 142행은 0 (98.04% 연결).
4. 모델 검증: 시간 순서 분할 — 학습 ≤ 2025-12-28, 검증 2026-01-04 ~ 2026-11-29.
5. v2 이력 변수: `(category, key)`별 week 정렬 후 shift. 전주가 정확히 7일 전이 아니면 전주 정보는 결측 처리(미래 누설 방지).

## 7. 데이터 품질과 주의점

- **러시아 4,980행 부족**: countries에서 Russia는 2021-07-04 ~ 2022-02-27(35주, 700행)까지만 있고 2022-03-06부터 없다. 빠진 249주 × 20행 = 4,980행. 분석 기간(2023-06-18 이후)에는 이미 없어 `n_countries`에 영향 없음.
- **나미비아**: countries에 행이 아예 없다(0행). `country_iso2` 결측도 0행이라 "NA"가 빈 값으로 읽히는 문제는 발생하지 않음.
- **결측 의미**: `season_title` 결측은 시즌이 없는 작품(대부분 영화). "N/A" 문자열은 0건. `runtime`·`weekly_views` 결측 4,080은 조회수 공개 이전 기간.
- **조회수 계산**: `weekly_views` = 시청 시간 ÷ 상영 시간, 10만 단위 반올림. `runtime` 0은 이상치 후보.
- **순위 기준 변경**: 2023년 6월 시청 시간 → 조회수로 바뀜. 그래서 분석 기간을 2023-06-18부터로 제한.
- **누적 주수**: 연속 주수가 아닌 합계. EDA에서 비단조 관계 확인.

## 8. 무결성 확인 결과

| 확인 | 결과 |
|---|---|
| global 주당 40행 (4 카테고리 × 10위) | 285주 × 40 = 11,400 ✓ |
| global 카테고리별 행 수 균등 | 2,840씩 ✓ |
| labeled 행 수 = 기간 내 global 행 수 | 7,240 = 7,240 ✓ |
| countries 카테고리별 행 수 균등 | 264,470씩 ✓ |
| labeled의 `n_countries` 연결 비율 | 98.04% (7,098 / 7,240) |
| scores 행 수 | 40 = 4 × 10 ✓ |
| 배치 채점 재현성 (2026-11-29) | 노트북과 최대 차이 2e-16 ✓ |
