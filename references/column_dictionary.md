# 컬럼 설명표

- 데이터 출처: Netflix Top 10 (https://www.netflix.com/tudum/top10)
- 다운로드 날짜: 2026-12-09

## 1. 전 세계 파일: all-weeks-global.tsv
- 크기: 11,360행 × 9열
- 기간: 2021-07-04 ~ 2026-12-06 주 (284주, 빠진 주 없음, 매주 4개 카테고리 × 10위 = 40행)

| 컬럼 | 의미 | 확인한 내용 |
|---|---|---|
| week | 집계 주의 마지막 날 | 모두 일요일 (2025-06-20 금요일 공개작 KPop Demon Hunters의 첫 기록이 2025-06-22) |
| category | 영화/TV × 영어/비영어 | 4종, 종류마다 2,840행 |
| weekly_rank | 그 주 순위 | 1~10, 작을수록 높은 순위 |
| show_title | 작품명 | 케이팝 데몬 헌터스 = "KPop Demon Hunters" |
| season_title | 시즌명 | 결측 5,854 (대부분 영화), "N/A" 글자 0건 |
| weekly_hours_viewed | 주간 시청 시간 | 결측 0, 70만 ~ 5억 7,176만 |
| runtime | 상영 시간 (시간 단위로 추정) | 결측 4,080, 0 ~ 47.58, 0은 이상치 후보 |
| weekly_views | 주간 조회수 (시청 시간 ÷ 상영 시간, 10만 단위 반올림) | 2023-06-18 주부터 있음, 결측 4,080, 60만 ~ 6,800만 |
| cumulative_weeks_in_top_10 | 현재 진입 구간의 누적 주수로 보임 (연속 주수는 아니고, 재진입하면 1로 리셋) | 1~69, 중앙값 2. 전체 14행에서 실제 누적과 차이(6.0) |

## 2. 국가별 파일: all-weeks-countries.tsv
- 크기: 528,940행 × 8열, 94개 국가·지역
- 컬럼: country_name, country_iso2, week, category, weekly_rank, show_title, season_title, cumulative_weeks_in_top_10
- category: Films, TV 2종 (영어/비영어 구분 없음)
- 순위만 있고 시청 시간·조회수는 없음
- 확인 결과 (2.0-eda)
  - 모자란 4,980행의 정체는 러시아. Russia는 2021-07-04 ~ 2022-02-27(35주, 700행)까지만 있고 2022-03-06 주부터 없음 (249주 × 20행 = 4,980행, 러시아 서비스 중단 시점과 일치)
  - 나미비아는 파일에 아예 없음(0행). country_iso2 결측 0행이라 "NA"가 빈 값으로 읽히는 문제는 없음
  - 분석 기간(2023-06-18~)에는 러시아가 이미 없어 n_countries 계산에 영향 없음

## 3. 분석용 데이터: data/processed/top10_global_labeled.csv
- 크기: 7,240행 × 13열 (원래 9열 + 새로 만든 4열)
- 기간: 2023-06-18 ~ 2026-11-29 주 (181주). 2026-12-06 주는 정답 칸 계산에만 사용
- 이 기간으로 정한 이유: 조회수(weekly_views)가 2023-06-18 주부터 있고, 2023년 6월에 순위 기준이 시청 시간에서 조회수로 바뀜
- 잔류(stay = 1): 4,067행 (56.17%)
- 국가별 파일과 연결: 7,098행 (98.04%), 연결되지 않은 142행은 n_countries = 0

| 새로 만든 컬럼 | 의미 |
|---|---|
| key | 작품 키. season_title이 있으면 그 값, 없으면 show_title |
| cat2 | Films / TV (국가별 파일과 연결할 때 사용) |
| stay | 정답 칸. 다음 주에도 같은 category Top 10에 있으면 1, 없으면 0 |
| n_countries | 그 주에 Top 10에 든 국가 수 |

## 4. 작품 속성표: data/processed/title_attributes.csv
- 크기: 2,864행 × 13열. `category × key` 1개 = 1행 (2.0-eda 6절, `src/features.py`의 `build_title_attributes`)
- 1주만 등장한 작품: 1,075개 (37.5%). 작품 평균 잔류율 37.7%
- `runtime_h`는 작품 행들의 runtime 중앙값(runtime 0은 이상치라 결측 처리), `stay_rate`는 작품 행들의 stay 평균
- `max_streak`는 7일 간격 연속 주수, `n_entries`는 진입 구간 수(2 이상이면 재진입), `multi_week`는 2주 이상 등장 여부
- 시즌 수는 넣지 않음: season_title이 주간 방송 회차를 담는 경우가 있어(Raw 91개) 시즌 수로 셀 수 없음

## 5. 정제·고도화 데이터: data/processed/top10_global_enriched.csv
- 6.0 데이터 클리닝·고도화 노트북의 산출물. 7,240행 × 48열, 기간은 `top10_global_labeled.csv`와 같다
- `key_norm`: `key`의 표기 차이(대소문자·공백·곱은따옴표)를 맞춘 비교용 키. 이력·국가 연결에 쓴다
- `true_cum_weeks`: 재진입과 무관한 전체 누적 Top 10 주수. 원본 `cumulative_weeks_in_top_10`(현재 진입 구간 기준)과 다르다
- `entry_no`: 진입 회차(1이면 첫 진입), `weeks_since_prev`: 직전 등장과의 간격(주)
- `runtime_clean`: runtime이 0·결측이면 `weekly_hours_viewed / weekly_views`로 보정한 런타임
- 국가 분포: `best_country_rank`, `median_country_rank`, `std_country_rank`, `share_top3`, `share_top5`, `n_countries_rank1`, 전주 대비 `n_countries_prev`·`n_countries_delta`
- 시즌·시기: `season_no`, `part_no`, `is_limited`, `is_multi_part`, `is_raw`, `month`, `week_of_year`
- 같은 폴더의 `title_attributes_clean.csv`는 `runtime_clean`으로 만든 작품 속성표(2,864행 × 13열, 런타임 결측 0)
- 상세 진단·모델 비교는 `reports/analysis/data_quality_report.md` 참고
