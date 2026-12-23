# 12주 A/B 설계·모의 검증 런북

- 작성일: 2026-12-21
- 상태: 설계 승인 완료(모의, 본인, 2026-12-21). 집행 채널이 없어 실제 집행과 비용·준수 기록은 하지 않는다. 2026-12-20 원본 도착(2026-12-23 09:00) 후 같은 날 첫 배정 102행을 만들고 경로만 확인했다.
- 승인 메모: `experiment_approval_2026-12.md`
- 설계·분석 기준: `experiment_protocol.md`, `futility_agreement.md`

## 0. 시작 전 한 번

1. Supabase SQL Editor에서 `references/supabase_promo_log.sql`을 실행한다.
2. `.streamlit/secrets.toml`의 `SUPABASE_SERVICE_KEY`가 로컬에만 있는지 확인한다. 배포 서버·대시보드에는 두지 않는다.
3. Gate 0 승인(설계 + 1차 4주 예산)은 본인으로 완료했다.
4. 배정 주 `W0`를 정한다. 기본안은 `2026-12-20`이고, 첫 집행 주 계획은 `2026-12-27`이다(현재 실행 없음).

## 1. 매주 화요일 (원본 공개 후)

`W`는 배정 주(일요일 날짜)다. 집행 채널이 생겼을 때 쓰는 절차이며, 지금은 같은 명령으로 배정·로그만 모의로 확인한다.

```powershell
python -m src.fetch_raw
python -m src.score_latest --week W
python -m src.targets --week W
python -m src.assign --week W --seed 42 --placement home_slot+local_push
python -m src.log_promo --week W
```

- `promo_assignment_W.csv`의 `treatment` 행만 집행한다. 비교군은 기존 운영(BAU)이다.
- 홈 1자리와 국가별 앱 알림 1회를 모두 집행한 뒤 `promo_log_W.csv`의 `compliant=true`, 실제 `cost`, `notes`를 채운다.
- 로그를 올린다.

```powershell
python -m src.log_promo --week W --csv data/processed/promo_log_W.csv --upload
```

- `cost=0`, `compliant=false`인 행은 미집행·비준수로 남긴다. 지우거나 나중에 채우지 않는다.
- `src.assign`과 `src.log_promo`는 기존 CSV를 덮어쓰지 않는다. 실험 중에는 `--force`를 쓰지 않는다.
- 전 세계 SNS는 쓰지 않는다. 비교군 오염을 막기 위해서다.

## 2. 다음 주 결과

다음 주 원본이 들어오면 배정 주별 결과를 만든다.

```powershell
python -m src.pilot_outcome --week W
```

결과 파일은 `data/processed/pilot_outcomes_W.csv`다. `outcome_week = W + 7일`이고, 같은 국가에서 같은 `cat2·key`가 Top 10에 있으면 `stay_country=1`이다.

## 3. 4·8·12주 판정

4주차 마지막 배정 주를 `W3`라 하면 첫 판정은 `W3`의 결과가 나온 뒤다.

```powershell
python -m src.pilot_futility --start W0 --end W3 --label "A/B 4주(모의)" --out reports/pilot/experiment_futility_4week.md
```

8주는 `--end W7`, 12주는 `--end W11`로 같은 방식으로 누적 분석한다. 판정은 `futility_agreement.md`의 규칙을 그대로 쓴다.

- 최종 효과: 조정 lift ≥ +5pp, 95% CI 하한 > 0
- 4·8주 중단: 조정 lift < +2pp, 95% CI 상한 < +5pp
- 중단이 아니면 다음 4주 예산을 푼다.

## 4. 매주 확인할 것

- treatment/control 비율 1:1 ± 2%p
- 처치 준수율 ≥ 90%
- 국가-주 결측이 늘지 않았는지
- 실제 비용이 계획의 110% 이내인지
- `arm`이 배정 후 바뀌지 않았는지

하나라도 깨지면 다음 예산을 풀지 않고 원인을 확인한다. 분석 기준을 결과를 본 뒤 바꾸지 않는다.

## 5. 일정 (기본안)

| 단계 | 날짜 |
|---|---|
| Gate 0 승인 | 2026-12-21 |
| 배정 주 W0 | 2026-12-20 |
| 첫 집행 주(계획) | 2026-12-27 |
| 4주 결과 | 2027-01-17 |
| Gate 1 | 2027-01-19 |
| 8주 결과 | 2027-02-14 |
| Gate 2 | 2027-02-16 |
| 12주 결과 | 2027-03-14 |
| 최종 보고 | 2027-03-16 |

12/22에 2026-12-20 원본이 늦으면 W0를 2026-12-27로 미루고 이후 일정도 7일씩 순연한다.

## 6. 지금 상태

- Supabase `promo_log` 테이블은 2026-12-21에 생성했고, 읽기·쓰기·삭제까지 확인했다.
- 승인·예산·집행 담당은 본인으로 확정했다.
- 2026-12-20 원본은 2026-12-23 09:00에 들어왔다. 같은 날 `src.assign`으로 첫 배정(`promo_assignment_2026-12-20.csv`, 102행)을 만들었다. 실제 집행은 하지 않으므로 `promo_log` 기록도 모의 로그로 멈춘다.
