# 주간 모니터링: 2026-11-29

- 모델: `rf_v3_calibrated`
- 비교 주: 이전 주 CSV 없음
- 채점 파일: `data/processed/stay_scores_2026-11-29.csv`

## 1. 데이터 품질

| 점검 | 결과 | 기준 | 판정 |
|---|---|---|---|
| 필수 열 | 누락 없음 | 9개 열 | 통과 |
| 행 수 | 40행 | 40행 | 통과 |
| 카테고리별 행 수 | Films (English) 10, Films (Non-English) 10, TV (English) 10, TV (Non-English) 10 | 4개 카테고리 × 10행 | 통과 |
| 중복 키 | 0건 | 0건 | 통과 |
| 확률 범위 | 0.067~0.957 | 0~1, 결측 없음 | 통과 |
| 구간 값 | 경계, 안정, 위험 | 위험/경계/안정 | 통과 |
| 주차 일치 | 2026-11-29 | 2026-11-29 | 통과 |

## 2. 구간 요약

- 안정 22 / 경계 9 / 위험 9
- 위험 비중: 22.5%

## 3. 전주 대비 악화 경보

_없음_

## 4. 신규 진입

_없음_

## 5. Top10 이탈

_없음_

## 6. 위험 상위 5

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| TV (English) | Raw: November 23, 2026 | 10 | Raw | 6.7% | 위험 |
| TV (Non-English) | Murder in Galicia: Limited Series | 10 | Murder in Galicia | 7.5% | 위험 |
| Films (Non-English) |  | 9 | 418 | 8.8% | 위험 |
| Films (Non-English) |  | 10 | Collision Course | 12.5% | 위험 |
| Films (English) |  | 10 | Insidious: Out of the Further | 13.4% | 위험 |

## 7. 경계 상위 5 (0.5에 가까운 순)

| category | season_title | weekly_rank | show_title | prob | band |
|---|---|---|---|---|---|
| TV (Non-English) | Stranded with my Mother-in-Law: Season 4 | 9 | Stranded with my Mother-in-Law | 52.2% | 경계 |
| Films (English) |  | 7 | Rob Lowe: The Outsider | 47.8% | 경계 |
| Films (Non-English) |  | 5 | The Christmas Switch | 45.4% | 경계 |
| TV (Non-English) | Alicia's Law: Season 1 | 6 | Alicia's Law | 41.8% | 경계 |
| TV (Non-English) | 100 Days of Deception: Limited Series | 8 | 100 Days of Deception | 41.8% | 경계 |

## 8. 다음 행동

- 품질 실패가 있으면 배포를 멈추고 원본·모델 입력을 확인한다.
- 악화 경보 작품은 홈 노출·SNS 프로모션 후보에서 우선 제외한다.
- 신규 위험 작품은 진입 첫 주라 이력이 없으니 저비용 모니터링만 한다.
- 경계 상위는 프로모션 1순위 후보로 검토하되, 인과 효과는 A/B 테스트로만 확인한다.
