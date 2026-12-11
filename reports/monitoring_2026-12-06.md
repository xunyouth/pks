# 주간 모니터링: 2026-12-06

- 모델: `rf_v3_calibrated`
- 비교 주: 2026-11-29 (rf_v3_calibrated)
- 채점 파일: `data/processed/stay_scores_2026-12-06.csv`

## 1. 데이터 품질

| 점검 | 결과 | 기준 | 판정 |
|---|---|---|---|
| 필수 열 | 누락 없음 | 필수 9개 열 | 통과 |
| 행 수 | 40행 | 40행 | 통과 |
| 카테고리별 행 수 | Films (English) 10, Films (Non-English) 10, TV (English) 10, TV (Non-English) 10 | 4개 카테고리 × 10행 | 통과 |
| 중복 키 | 0건 | 0건 | 통과 |
| 확률 범위 | 0.091~0.957 | 0~1, 결측 없음 | 통과 |
| 구간 값 | 경계, 안정, 위험 | 위험/경계/안정 | 통과 |
| 주차 일치 | 2026-12-06 | 2026-12-06 | 통과 |

## 2. 구간 요약

- 안정 16 / 경계 11 / 위험 13
- 위험 비중: 32.5%

## 3. 전주 대비 악화 경보

| category | season_title | show_title | prob | prev_prob | prob_delta | band | alert |
|---|---|---|---|---|---|---|---|
| Films (English) |  | The Mosquito Bowl | 33.2% | 91.0% | -57.9% | 경계 | 구간 악화 안정→경계 / 확률 급락 -57.9%p |
| Films (English) |  | Spider-Man: Brand New Day | 42.0% | 87.1% | -45.1% | 경계 | 구간 악화 안정→경계 / 확률 급락 -45.1%p |
| Films (English) |  | Guarding Stars | 30.6% | 95.7% | -65.1% | 경계 | 구간 악화 안정→경계 / 확률 급락 -65.1%p |
| Films (Non-English) |  | Ādarsha Kutumbam House No: 47-AK47 | 19.1% | 83.4% | -64.3% | 위험 | 구간 악화 안정→위험 / 확률 급락 -64.3%p |
| Films (Non-English) |  | Never Surrender | 12.4% | 74.4% | -62.0% | 위험 | 구간 악화 안정→위험 / 확률 급락 -62.0%p |
| TV (English) | Salish's 12 Games of Christmas: Season 1 | Salish's 12 Games of Christmas | 53.9% | 77.7% | -23.9% | 경계 | 구간 악화 안정→경계 / 확률 급락 -23.9%p |
| TV (English) | The Trials of Karen Read: Season 1 | The Trials of Karen Read | 21.2% | 95.7% | -74.5% | 위험 | 구간 악화 안정→위험 / 확률 급락 -74.5%p |
| TV (English) | The Body: Season 1 | The Body | 63.7% | 95.7% | -32.0% | 경계 | 구간 악화 안정→경계 / 확률 급락 -32.0%p |
| TV (English) | From: Season 1 | From | 33.6% | 88.2% | -54.6% | 경계 | 구간 악화 안정→경계 / 확률 급락 -54.6%p |
| TV (Non-English) | Always on Call: Season 1 | Always on Call | 31.7% | 93.6% | -61.9% | 경계 | 구간 악화 안정→경계 / 확률 급락 -61.9%p |
| TV (Non-English) | Stranded with my Mother-in-Law: Season 4 | Stranded with my Mother-in-Law | 19.5% | 52.2% | -32.7% | 위험 | 구간 악화 경계→위험 / 확률 급락 -32.7%p |
| TV (Non-English) | The Empress: Season 3 | The Empress | 14.8% | 70.4% | -55.6% | 위험 | 구간 악화 안정→위험 / 확률 급락 -55.6%p |
| TV (Non-English) | The Blue Road: Limited Series | The Blue Road | 13.7% | 92.1% | -78.4% | 위험 | 구간 악화 안정→위험 / 확률 급락 -78.4%p |
| TV (Non-English) | Alicia's Law: Season 1 | Alicia's Law | 11.5% | 41.8% | -30.3% | 위험 | 구간 악화 경계→위험 / 확률 급락 -30.3%p |
| TV (Non-English) | Lupin: Part 4 | Lupin | 9.1% | 37.1% | -28.1% | 위험 | 구간 악화 경계→위험 / 확률 급락 -28.1%p |

## 4. 신규 진입

| category | season_title | show_title | prob | band | alert |
|---|---|---|---|---|---|
| Films (English) |  | In a Holidaze | 95.6% | 안정 | 신규 진입 |
| Films (English) |  | The Super Mario Galaxy Movie | 81.6% | 안정 | 신규 진입 |
| Films (English) |  | Rio | 36.0% | 경계 | 신규 진입 |
| Films (English) |  | Rio 2 | 20.5% | 위험 | 신규 위험 |
| Films (English) |  | Real Steel | 27.6% | 위험 | 신규 위험 |
| Films (Non-English) |  | Scene | 94.4% | 안정 | 신규 진입 |
| Films (Non-English) |  | Secrets | 87.2% | 안정 | 신규 진입 |
| Films (Non-English) |  | Vitoria | 64.2% | 경계 | 신규 진입 |
| Films (Non-English) |  | Hanuman Ansh | 12.5% | 위험 | 신규 위험 |
| TV (English) | Trinity: Season 1 | Trinity | 95.6% | 안정 | 신규 진입 |
| TV (English) | Pride and Prejudice: Limited Series | Pride and Prejudice | 93.6% | 안정 | 신규 진입 |
| TV (English) | The Hunting Wives: Season 1 | The Hunting Wives | 74.7% | 안정 | 신규 진입 |
| TV (English) | World War II: Behind Enemy Lines: Season 1 | World War II: Behind Enemy Lines | 27.0% | 위험 | 신규 위험 |
| TV (English) | From: Season 2 | From | 24.1% | 위험 | 신규 위험 |
| TV (Non-English) | Fool Night: Season 1 | Fool Night | 81.9% | 안정 | 신규 진입 |
| TV (Non-English) | HONEY TRAP: Season 1 | HONEY TRAP | 77.0% | 안정 | 신규 진입 |

## 5. Top10 이탈

| category | season_title | show_title | prev_prob | alert |
|---|---|---|---|---|
| Films (English) |  | All for Christmas | 18.7% | Top10 이탈 |
| Films (English) |  | Rob Lowe: The Outsider | 47.8% | Top10 이탈 |
| Films (English) |  | Heartland | 13.9% | Top10 이탈 |
| Films (English) |  | Despicable Me 4 | 14.1% | Top10 이탈 |
| Films (English) |  | Insidious: Out of the Further | 13.4% | Top10 이탈 |
| Films (Non-English) |  | Pacífico | 88.5% | Top10 이탈 |
| Films (Non-English) |  | Chiara Ferragni: Front Facing | 90.7% | Top10 이탈 |
| Films (Non-English) |  | 418 | 8.8% | Top10 이탈 |
| Films (Non-English) |  | Collision Course | 12.5% | Top10 이탈 |
| TV (English) |  | Nate Bargatze: Good For Nathan | 30.4% | Top10 이탈 |
| TV (English) | Danny Go!: Season 3 | Danny Go! | 38.9% | Top10 이탈 |
| TV (English) | Mark Rober's CrunchLabs: Season 6 | Mark Rober's CrunchLabs | 35.9% | Top10 이탈 |
| TV (English) | Black Doves: Season 2 | Black Doves | 19.1% | Top10 이탈 |
| TV (English) | Raw: November 23, 2026 | Raw | 6.7% | Top10 이탈 |
| TV (Non-English) | The Law of Beasts: Season 1 | The Law of Beasts | 70.2% | Top10 이탈 |
| TV (Non-English) | Murder in Galicia: Limited Series | Murder in Galicia | 7.5% | Top10 이탈 |

## 6. 위험 상위 5

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| TV (Non-English) | Lupin: Part 4 | 10 | Lupin | 9.1% | 위험 |
| TV (Non-English) | Alicia's Law: Season 1 | 9 | Alicia's Law | 11.5% | 위험 |
| Films (Non-English) |  | 8 | Never Surrender | 12.4% | 위험 |
| Films (Non-English) |  | 10 | Hanuman Ansh | 12.5% | 위험 |
| TV (Non-English) | The Blue Road: Limited Series | 8 | The Blue Road | 13.7% | 위험 |

## 7. 경계 상위 5 (0.5에 가까운 순)

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| TV (English) | Salish's 12 Games of Christmas: Season 1 | 4 | Salish's 12 Games of Christmas | 53.9% | 경계 |
| Films (English) |  | 6 | Spider-Man: Brand New Day | 42.0% | 경계 |
| Films (Non-English) |  | 6 | The Christmas Switch | 63.1% | 경계 |
| TV (English) | The Body: Season 1 | 7 | The Body | 63.7% | 경계 |
| Films (English) |  | 8 | Rio | 36.0% | 경계 |

- 전체 프로모션 후보: `data/processed/promo_targets_2026-12-06.csv`

## 8. 다음 행동

- 품질 실패가 있으면 배포를 멈추고 원본·모델 입력을 확인한다.
- 악화 경보 작품은 홈 노출·SNS 프로모션 후보에서 우선 제외한다.
- 신규 위험 작품은 진입 첫 주라 이력이 없으니 저비용 모니터링만 한다.
- 경계 상위는 프로모션 1순위 후보로 검토하되, 인과 효과는 A/B 테스트로만 확인한다.
