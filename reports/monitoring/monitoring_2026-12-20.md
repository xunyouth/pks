# 주간 모니터링: 2026-12-20

- 모델: `rf_v3_calibrated`
- 비교 주: 2026-12-13 (rf_v3_calibrated)
- 채점 파일: `data/processed/stay_scores_2026-12-20.csv`

## 1. 데이터 품질

| 점검 | 결과 | 기준 | 판정 |
|---|---|---|---|
| 필수 열 | 누락 없음 | 필수 9개 열 | 통과 |
| 행 수 | 40행 | 40행 | 통과 |
| 카테고리별 행 수 | Films (English) 10, Films (Non-English) 10, TV (English) 10, TV (Non-English) 10 | 4개 카테고리 × 10행 | 통과 |
| 중복 키 | 0건 | 0건 | 통과 |
| 확률 범위 | 0.095~0.957 | 0~1, 결측 없음 | 통과 |
| 구간 값 | 경계, 안정, 위험 | 위험/경계/안정 | 통과 |
| 주차 일치 | 2026-12-20 | 2026-12-20 | 통과 |

## 2. 구간 요약

- 안정 21 / 경계 6 / 위험 13
- 위험 비중: 32.5%

## 3. 전주 대비 악화 경보

| category | season_title | show_title | prob | prev_prob | prob_delta | band | alert | 전주 신규 |
|---|---|---|---|---|---|---|---|---|
| Films (English) |  | In a Holidaze | 18.8% | 90.8% | -72.1% | 위험 | 구간 악화 안정→위험 / 확률 급락 -72.1%p |  |
| Films (English) |  | Steps | 18.0% | 81.9% | -63.9% | 위험 | 구간 악화 안정→위험 / 확률 급락 -63.9%p |  |
| Films (English) |  | Gifted | 10.9% | 58.2% | -47.3% | 위험 | 구간 악화 경계→위험 / 확률 급락 -47.3%p | 예 |
| Films (Non-English) |  | Permafrost | 72.8% | 93.0% | -20.3% | 안정 | 확률 급락 -20.3%p | 예 |
| Films (Non-English) |  | Prahaar - The Nikam Story | 14.3% | 80.1% | -65.8% | 위험 | 구간 악화 안정→위험 / 확률 급락 -65.8%p | 예 |
| Films (Non-English) |  | John Doe | 9.7% | 74.7% | -64.9% | 위험 | 구간 악화 안정→위험 / 확률 급락 -64.9%p | 예 |
| TV (Non-English) | The Riot: Season 1 | The Riot | 12.2% | 92.2% | -80.0% | 위험 | 구간 악화 안정→위험 / 확률 급락 -80.0%p | 예 |
| TV (Non-English) | Gift: Limited Series | Gift | 15.8% | 77.9% | -62.1% | 위험 | 구간 악화 안정→위험 / 확률 급락 -62.1%p | 예 |
| TV (Non-English) | The December Breeze: Season 1 | The December Breeze | 10.9% | 85.8% | -74.9% | 위험 | 구간 악화 안정→위험 / 확률 급락 -74.9%p | 예 |

## 4. 신규 진입

| category | season_title | show_title | prob | band | alert |
|---|---|---|---|---|---|
| Films (English) |  | Give Me Some Sugah | 95.0% | 안정 | 신규 진입 |
| Films (English) |  | A Deadly Affair: The Pamela Smart Story | 87.2% | 안정 | 신규 진입 |
| Films (English) |  | Ray Gunn | 55.6% | 경계 | 신규 진입 |
| Films (English) |  | Another Disaster Holiday | 53.0% | 경계 | 신규 진입 |
| Films (Non-English) |  | Chor Nikal Ke Bhaga 2 | 93.9% | 안정 | 신규 진입 |
| Films (Non-English) |  | O.M Operation Mole | 94.6% | 안정 | 신규 진입 |
| Films (Non-English) |  | Kungfu (International Cut) | 89.3% | 안정 | 신규 진입 |
| Films (Non-English) |  | Crappy Birthday To You | 57.5% | 경계 | 신규 진입 |
| Films (Non-English) |  | Udta Teer | 55.7% | 경계 | 신규 진입 |
| Films (Non-English) |  | The Champs | 21.0% | 위험 | 신규 위험 |
| TV (English) | Raising The Cannons: Season 1 | Raising The Cannons | 92.2% | 안정 | 신규 진입 |
| TV (English) | Danny Go!: Season 3 | Danny Go! | 13.2% | 위험 | 신규 위험 |
| TV (English) | Raw: December 14, 2026 | Raw | 9.5% | 위험 | 신규 위험 |
| TV (Non-English) | Hide and See!: Limited Series | Hide and See! | 93.7% | 안정 | 신규 진입 |
| TV (Non-English) | Million Dollar Secret: Mexico: Season 1 | Million Dollar Secret: Mexico | 93.2% | 안정 | 신규 진입 |
| TV (Non-English) | The Cage: Season 2 | The Cage | 93.0% | 안정 | 신규 진입 |
| TV (Non-English) | Chiranjeevi’s Megaverse: Season 1 | Chiranjeevi’s Megaverse | 20.5% | 위험 | 신규 위험 |

## 5. Top10 이탈

| category | season_title | show_title | prev_prob | alert |
|---|---|---|---|---|
| Films (English) |  | Nobody | 33.1% | Top10 이탈 |
| Films (English) |  | Shrek | 26.3% | Top10 이탈 |
| Films (English) |  | The Peanuts Movie | 14.9% | Top10 이탈 |
| Films (English) |  | The Super Mario Galaxy Movie | 10.2% | Top10 이탈 |
| Films (Non-English) |  | Scene | 91.0% | Top10 이탈 |
| Films (Non-English) |  | The Hunchback, Soul of Paris | 58.3% | Top10 이탈 |
| Films (Non-English) |  | Secrets | 14.3% | Top10 이탈 |
| Films (Non-English) |  | Hope | 45.2% | Top10 이탈 |
| Films (Non-English) |  | The Christmas Switch | 49.2% | Top10 이탈 |
| Films (Non-English) |  | Drishyam: The Conclusion | 7.2% | Top10 이탈 |
| TV (English) | Selling Sunset: Season 10 | Selling Sunset | 59.7% | Top10 이탈 |
| TV (English) | Gabby’s Dollhouse: Makers and Bakers Holiday: Season 1 | Gabby’s Dollhouse: Makers and Bakers Holiday | 40.7% | Top10 이탈 |
| TV (English) | Raw: December 7, 2026 | Raw | 14.8% | Top10 이탈 |
| TV (Non-English) | O Saathi Re: The Shape of Desire: Season 1 | O Saathi Re: The Shape of Desire | 46.7% | Top10 이탈 |
| TV (Non-English) | HONEY TRAP: Season 1 | HONEY TRAP | 20.5% | Top10 이탈 |
| TV (Non-English) | Fool Night: Season 1 | Fool Night | 8.8% | Top10 이탈 |
| TV (Non-English) | Toos: The Van der Valk Kidnapping: Limited Series | Toos: The Van der Valk Kidnapping | 7.6% | Top10 이탈 |

## 6. 위험 상위 5

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| TV (English) | Raw: December 14, 2026 | 10 | Raw | 9.5% | 위험 |
| Films (Non-English) |  | 7 | John Doe | 9.7% | 위험 |
| TV (Non-English) | The December Breeze: Season 1 | 9 | The December Breeze | 10.9% | 위험 |
| Films (English) |  | 9 | Gifted | 10.9% | 위험 |
| TV (Non-English) | The Riot: Season 1 | 7 | The Riot | 12.2% | 위험 |

## 7. 경계 상위 5 (0.5에 가까운 순)

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| Films (English) |  | 6 | Another Disaster Holiday | 53.0% | 경계 |
| TV (English) | The Body: Season 1 | 7 | The Body | 55.1% | 경계 |
| Films (English) |  | 5 | Ray Gunn | 55.6% | 경계 |
| Films (Non-English) |  | 9 | Udta Teer | 55.7% | 경계 |
| Films (Non-English) |  | 8 | Crappy Birthday To You | 57.5% | 경계 |

- 전체 프로모션 후보: `data/processed/promo_targets_2026-12-20.csv`

## 8. 다음 행동

- 품질 실패가 있으면 배포를 멈추고 원본·모델 입력을 확인한다.
- 악화 경보 작품은 홈 노출·SNS 프로모션 후보에서 우선 제외한다.
- 「전주 신규」가 붙은 급락은 목표 주가 다른 전주 확률과의 비교에서 생기는 정상 갱신일 수 있으니 실제 이탈 위험과 구분한다.
- 신규 위험 작품은 진입 첫 주라 이력이 없으니 저비용 모니터링만 한다.
- 경계 상위는 프로모션 1순위 후보로 검토하되, 인과 효과는 A/B 테스트로만 확인한다.
