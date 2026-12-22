# 주간 모니터링: 2026-12-13

- 모델: `rf_v3_calibrated`
- 비교 주: 2026-12-06 (rf_v3_calibrated)
- 채점 파일: `data/processed/stay_scores_2026-12-13.csv`

## 1. 데이터 품질

| 점검 | 결과 | 기준 | 판정 |
|---|---|---|---|
| 필수 열 | 누락 없음 | 필수 9개 열 | 통과 |
| 행 수 | 40행 | 40행 | 통과 |
| 카테고리별 행 수 | Films (English) 10, Films (Non-English) 10, TV (English) 10, TV (Non-English) 10 | 4개 카테고리 × 10행 | 통과 |
| 중복 키 | 0건 | 0건 | 통과 |
| 확률 범위 | 0.072~0.957 | 0~1, 결측 없음 | 통과 |
| 구간 값 | 경계, 안정, 위험 | 위험/경계/안정 | 통과 |
| 주차 일치 | 2026-12-13 | 2026-12-13 | 통과 |

## 2. 구간 요약

- 안정 18 / 경계 11 / 위험 11
- 위험 비중: 27.5%

## 3. 전주 대비 악화 경보

| category | season_title | show_title | prob | prev_prob | prob_delta | band | alert | 전주 신규 |
|---|---|---|---|---|---|---|---|---|
| Films (English) |  | Guarding Stars | 26.5% | 30.6% | -4.1% | 위험 | 구간 악화 경계→위험 |  |
| Films (English) |  | The Super Mario Galaxy Movie | 10.2% | 81.6% | -71.4% | 위험 | 구간 악화 안정→위험 / 확률 급락 -71.4%p | 예 |
| Films (Non-English) |  | The Hunchback, Soul of Paris | 58.3% | 95.7% | -37.4% | 경계 | 구간 악화 안정→경계 / 확률 급락 -37.4%p |  |
| Films (Non-English) |  | Secrets | 14.3% | 87.2% | -72.9% | 위험 | 구간 악화 안정→위험 / 확률 급락 -72.9%p | 예 |
| Films (Non-English) |  | Drishyam: The Conclusion | 7.2% | 78.5% | -71.3% | 위험 | 구간 악화 안정→위험 / 확률 급락 -71.3%p |  |
| TV (English) | The Hunting Wives: Season 1 | The Hunting Wives | 42.8% | 74.7% | -32.0% | 경계 | 구간 악화 안정→경계 / 확률 급락 -32.0%p | 예 |
| TV (English) | From: Season 1 | From | 29.4% | 33.6% | -4.2% | 위험 | 구간 악화 경계→위험 |  |
| TV (Non-English) | HONEY TRAP: Season 1 | HONEY TRAP | 20.5% | 77.0% | -56.5% | 위험 | 구간 악화 안정→위험 / 확률 급락 -56.5%p | 예 |
| TV (Non-English) | Fool Night: Season 1 | Fool Night | 8.8% | 81.9% | -73.1% | 위험 | 구간 악화 안정→위험 / 확률 급락 -73.1%p | 예 |
| TV (Non-English) | Toos: The Van der Valk Kidnapping: Limited Series | Toos: The Van der Valk Kidnapping | 7.6% | 89.6% | -81.9% | 위험 | 구간 악화 안정→위험 / 확률 급락 -81.9%p |  |

> 점검 메모(2026-12-16): 악화 경보 10건의 원인을 확인했고 데이터 오류는 없다. 「전주 신규」 5건은 전주(12-06)가 첫 진입 주여서 확률 변동이 컸던 경우다. Secrets의 87.2%→14.3%는 과신 정정이 아니라 목표 주(12-13→12-20)와 피처가 바뀐 정상 갱신으로, 두 값 모두 검증 2026의 같은 조건 실제 잔류율(83.3%, 0%)과 부합한다. 상세: `reports/monitoring/monitoring_2026-12-13_decline_review.md`, `reports/model/subgroup_calibration_2026.md`

## 4. 신규 진입

| category | season_title | show_title | prob | band | alert |
|---|---|---|---|---|---|
| Films (English) |  | Bad Day | 95.6% | 안정 | 신규 진입 |
| Films (English) |  | Nobody | 33.1% | 경계 | 신규 진입 |
| Films (English) |  | Gifted | 58.2% | 경계 | 신규 진입 |
| Films (English) |  | Shrek | 26.3% | 위험 | 신규 위험 |
| Films (English) |  | The Peanuts Movie | 14.9% | 위험 | 신규 위험 |
| Films (Non-English) |  | Proxies | 94.2% | 안정 | 신규 진입 |
| Films (Non-English) |  | Permafrost | 93.0% | 안정 | 신규 진입 |
| Films (Non-English) |  | Hope | 45.2% | 경계 | 신규 진입 |
| Films (Non-English) |  | Prahaar - The Nikam Story | 80.1% | 안정 | 신규 진입 |
| Films (Non-English) |  | John Doe | 74.7% | 안정 | 신규 진입 |
| TV (English) | The Murder of JonBenét Ramsey: Limited Series | The Murder of JonBenét Ramsey | 93.9% | 안정 | 신규 진입 |
| TV (English) | Selling Sunset: Season 10 | Selling Sunset | 59.7% | 경계 | 신규 진입 |
| TV (English) | Gabby’s Dollhouse: Makers and Bakers Holiday: Season 1 | Gabby’s Dollhouse: Makers and Bakers Holiday | 40.7% | 경계 | 신규 진입 |
| TV (English) | Raw: December 7, 2026 | Raw | 14.8% | 위험 | 신규 위험 |
| TV (Non-English) | Grifters: Season 1 | Grifters | 95.2% | 안정 | 신규 진입 |
| TV (Non-English) | The December Breeze: Season 1 | The December Breeze | 85.8% | 안정 | 신규 진입 |
| TV (Non-English) | The Riot: Season 1 | The Riot | 92.2% | 안정 | 신규 진입 |
| TV (Non-English) | Gift: Limited Series | Gift | 77.9% | 안정 | 신규 진입 |
| TV (Non-English) | O Saathi Re: The Shape of Desire: Season 1 | O Saathi Re: The Shape of Desire | 46.7% | 경계 | 신규 진입 |
| TV (Non-English) | Tantara: Limited Series | Tantara | 92.7% | 안정 | 신규 진입 |

## 5. Top10 이탈

| category | season_title | show_title | prev_prob | alert |
|---|---|---|---|---|
| Films (English) |  | The Mosquito Bowl | 33.2% | Top10 이탈 |
| Films (English) |  | Spider-Man: Brand New Day | 42.0% | Top10 이탈 |
| Films (English) |  | Rio | 36.0% | Top10 이탈 |
| Films (English) |  | Rio 2 | 20.5% | Top10 이탈 |
| Films (English) |  | Real Steel | 27.6% | Top10 이탈 |
| Films (Non-English) |  | The Child | 85.1% | Top10 이탈 |
| Films (Non-English) |  | Ādarsha Kutumbam House No: 47-AK47 | 19.1% | Top10 이탈 |
| Films (Non-English) |  | Never Surrender | 12.4% | Top10 이탈 |
| Films (Non-English) |  | Vitoria | 64.2% | Top10 이탈 |
| Films (Non-English) |  | Hanuman Ansh | 12.5% | Top10 이탈 |
| TV (English) | Salish's 12 Games of Christmas: Season 1 | Salish's 12 Games of Christmas | 53.9% | Top10 이탈 |
| TV (English) | The Trials of Karen Read: Season 1 | The Trials of Karen Read | 21.2% | Top10 이탈 |
| TV (English) | World War II: Behind Enemy Lines: Season 1 | World War II: Behind Enemy Lines | 27.0% | Top10 이탈 |
| TV (English) | From: Season 2 | From | 24.1% | Top10 이탈 |
| TV (Non-English) | Always on Call: Season 1 | Always on Call | 31.7% | Top10 이탈 |
| TV (Non-English) | 100 Days of Deception: Limited Series | 100 Days of Deception | 69.3% | Top10 이탈 |
| TV (Non-English) | Stranded with my Mother-in-Law: Season 4 | Stranded with my Mother-in-Law | 19.5% | Top10 이탈 |
| TV (Non-English) | The Empress: Season 3 | The Empress | 14.8% | Top10 이탈 |
| TV (Non-English) | The Blue Road: Limited Series | The Blue Road | 13.7% | Top10 이탈 |
| TV (Non-English) | Lupin: Part 4 | Lupin | 9.1% | Top10 이탈 |

## 6. 위험 상위 5

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| Films (Non-English) |  | 10 | Drishyam: The Conclusion | 7.2% | 위험 |
| TV (Non-English) | Toos: The Van der Valk Kidnapping: Limited Series | 10 | Toos: The Van der Valk Kidnapping | 7.6% | 위험 |
| TV (Non-English) | Fool Night: Season 1 | 9 | Fool Night | 8.8% | 위험 |
| Films (English) |  | 10 | The Super Mario Galaxy Movie | 10.2% | 위험 |
| Films (Non-English) |  | 5 | Secrets | 14.3% | 위험 |

## 7. 경계 상위 5 (0.5에 가까운 순)

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| Films (Non-English) |  | 7 | The Christmas Switch | 49.2% | 경계 |
| TV (Non-English) | O Saathi Re: The Shape of Desire: Season 1 | 5 | O Saathi Re: The Shape of Desire | 46.7% | 경계 |
| TV (English) | The Body: Season 1 | 8 | The Body | 45.3% | 경계 |
| Films (Non-English) |  | 6 | Hope | 45.2% | 경계 |
| TV (English) | The Hunting Wives: Season 1 | 7 | The Hunting Wives | 42.8% | 경계 |

- 전체 프로모션 후보: `data/processed/promo_targets_2026-12-13.csv`

## 8. 다음 행동

- 품질 실패가 있으면 배포를 멈추고 원본·모델 입력을 확인한다.
- 악화 경보 작품은 홈 노출·SNS 프로모션 후보에서 우선 제외한다.
- 「전주 신규」가 붙은 급락은 목표 주가 다른 전주 확률과의 비교에서 생기는 정상 갱신일 수 있으니 실제 이탈 위험과 구분한다.
- 신규 위험 작품은 진입 첫 주라 이력이 없으니 저비용 모니터링만 한다.
- 경계 상위는 프로모션 1순위 후보로 검토하되, 인과 효과는 A/B 테스트로만 확인한다.
