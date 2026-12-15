# 프로모션 로그 스키마

- 목적: 경계 작품 프로모션의 처치·대조 배정과 집행을 기록해 A/B 인과 효과를 검증한다.
- 단위: 어느 주의 어느 작품·국가에 어떤 프로모션을 언제 얼마로 집행했는가.
- 상태: v0.1 + 모의 리허설 로그. 승인일은 2026-12-11(모의 리허설, 본인). 실제 파일럿 전 Supabase 테이블을 만들고 재승인한다. 2026-12-15 기준 실제 집행 계획은 없고, 모의 리허설로 종료한다.
- 연결: `data/processed/stay_scores_<주>.csv`와 `week`·`category`·`key`로 조인한다. 승인 메모: `references/pilot_approval.md`.
- 모의 리허설: `data/processed/promo_log_<주>.csv`에 `cost=0`, `compliant=False`, `notes=모의 리허설(집행 없음)`으로 기록했다. Supabase 업로드는 하지 않는다(실제 파일럿 계획 없음).

## 1. 필수 컬럼

| 컬럼 | 타입 | 필수 | 예시 | 규칙 |
|---|---|---|---|---|
| `week` | date | Y | `2026-12-13` | 집계 주의 마지막 날(일요일). 7일 간격 |
| `category` | text | Y | `TV (Non-English)` | 채점 CSV와 같은 4개 카테고리 |
| `key` | text | Y | `Lupin: Part 4` | `season_title` 우선, 없거나 `N/A`면 `show_title` |
| `country` | text | Y | `KR` | ISO2. 글로벌 실험이면 `ALL` |
| `arm` | text | Y | `treatment` | `treatment` / `control` |
| `placement` | text | Y | `home_slot` | `home_slot` / `local_push` / `global_sns` |
| `assigned_at` | timestamp | Y | `2026-12-08 09:00:00` | 배정 시각. 집행 전이어야 함 |
| `cost` | numeric | Y | `120000` | 해당 배치의 집행 비용. 0 이상 |
| `compliant` | boolean | Y | `true` | 계획대로 집행됐으면 true |
| `assignment_id` | text | Y | `2026-12-13|KR|Lupin: Part 4` | 배정 고유키. 재실행 시 덮어쓰기 기준 |
| `model_version` | text | Y | `rf_v3_calibrated` | 배정 당시 채점 모델 |
| `prob` | numeric | N | `0.374` | 배정 당시 경계 확률. 사후 분석 참고 |
| `notes` | text | N | `슬롯 A` | 집행 메모 |

## 2. 유일키와 검증

- 유일키: `(week, category, key, country, placement)`.
- 검증 규칙:
  - `week`는 일요일이고 분석 기간(2023-06-18~) 안이다.
  - `arm`은 `treatment`/`control` 두 값만 쓴다.
  - `treatment`와 `control`의 `placement`는 같아야 한다.
  - `cost`는 0 이상, `prob`는 0~1.
  - 배정 후 `arm`을 바꾸지 않는다. 변경이 필요하면 새 `assignment_id`를 만든다.
  - `compliant=false` 행도 지우지 않는다. ITT 분석에 포함한다.
- 로그가 없는 주는 분석에서 제외한다. 사후에 로그를 채워 넣지 않는다.
- 현재 `src.assign`은 `placement=home_slot` 1행만 만든다. 실제 설계의 로컬 푸시까지 기록하려면 placement별 2행으로 나누거나 묶음 placement를 새로 정의해야 한다. 분석 단위(작품×국가)와 중복 집계 규칙도 함께 정한다.
- 배정 직후에는 `compliant=false`로 넣고 집행 후 갱신한다. 미집행·비준수·집행 완료를 구분하려면 `status` 또는 `executed_at` 컬럼 추가를 검토한다(스키마 v0.2).

## 3. Supabase DDL (초안)

```sql
create table if not exists promo_log (
  assignment_id text primary key,
  week date not null,
  category text not null,
  key text not null,
  country text not null,
  arm text not null check (arm in ('treatment', 'control')),
  placement text not null check (placement in ('home_slot', 'local_push', 'global_sns')),
  assigned_at timestamptz not null,
  cost numeric not null default 0 check (cost >= 0),
  compliant boolean not null default false,
  model_version text not null,
  prob numeric check (prob >= 0 and prob <= 1),
  notes text,
  created_at timestamptz not null default now()
);

create unique index if not exists promo_log_unique
  on promo_log (week, category, key, country, placement);

alter table promo_log enable row level security;
```

- `service_role`은 RLS를 우회한다. 대시보드에서 읽어야 할 때만 anon select 정책을 추가하고, 쓰기 정책은 만들지 않는다.

- 쓰기 키 `SUPABASE_SERVICE_KEY`는 배치 서버에만 둔다. 대시보드는 anon 읽기 키를 쓴다.
- 로그 테이블은 원본 채점 테이블(`netflix_weekly_scores`)과 분리한다. 채점 재실행이 실험 로그를 덮지 않게 하기 위해서다.

## 4. 최소 운영 절차

1. 주간 채점 후 `data/processed/promo_targets_<주>.csv`에서 경계 후보를 확인한다.
2. 후보를 `treatment`/`control` 1:1로 배정하고 `assigned_at`을 남긴다.
3. 집행 후 `compliant`와 `cost`를 채운다.
4. 주간 모니터링에서 처치군·대조군 표본 수와 준수율을 확인한다.
5. 분석은 배정 기준 ITT로 하고, `compliant` 기준 per-protocol은 보조로만 본다.

## 5. 남은 결정

- [x] 로그 책임자: 본인
- [x] 승인일: 2026-12-11 (모의 리허설)
- [ ] Supabase 테이블 생성 권한자 (실제 파일럿 전) — 해당 없음(집행 계획 없음)
- [ ] 국가별 노출 슬롯 수와 단가 — 해당 없음(집행 계획 없음)
- [ ] 개인정보·계약상 로그 보관 기간 — 해당 없음(집행 계획 없음)

- 2026-12-15 기준 실제 프로모션 집행 계획이 없어 실제 전환 항목은 해당 없음(N/A)으로 종료한다.
