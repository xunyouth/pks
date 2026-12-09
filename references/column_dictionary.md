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
| cumulative_weeks_in_top_10 | Top 10에 든 주를 모두 더한 값 (연속 주수 아님) | 1~69, 중앙값 2 |

## 2. 국가별 파일: all-weeks-countries.tsv
- 크기: 528,940행 × 8열, 94개 국가·지역
- 컬럼: country_name, country_iso2, week, category, weekly_rank, show_title, season_title, cumulative_weeks_in_top_10
- category: Films, TV 2종 (영어/비영어 구분 없음)
- 순위만 있고 시청 시간·조회수는 없음
- 확인 필요 (2주차 EDA)
  - 전 세계 파일과 같은 284주라면 94 × 284 × 20 = 533,920행이어야 하는데 4,980행이 모자람
  - 결측치 아직 확인 안 함 (나미비아가 있다면 국가 코드 "NA"가 빈 값으로 읽힐 수 있음)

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
