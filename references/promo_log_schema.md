# 프로모션 로그 스키마

- 목적: 경계 작품 프로모션의 처치·대조 배정과 집행을 기록해 A/B 인과 효과를 검증한다.
- 단위: 어느 주의 어느 작품·국가에 어떤 프로모션을 언제 얼마로 집행했는가.
- 상태: 초안. **책임자·승인일은 아직 비어 있다.** 파일럿 시작 전에 채운다.
- 연결: `data/processed/stay_scores_<주>.csv`와 `week`·`category`·`key`로 조인한다.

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
  cost numeric not null check (cost >= 0),
  compliant boolean not null default true,
  model_version text not null,
  prob numeric check (prob >= 0 and prob <= 1),
  notes text,
  created_at timestamptz not null default now()
);

create unique index if not exists promo_log_unique
  on promo_log (week, category, key, country, placement);
```

- 쓰기 키 `SUPABASE_SERVICE_KEY`는 배치 서버에만 둔다. 대시보드는 anon 읽기 키를 쓴다.
- 로그 테이블은 원본 채점 테이블(`netflix_weekly_scores`)과 분리한다. 채점 재실행이 실험 로그를 덮지 않게 하기 위해서다.

## 4. 최소 운영 절차

1. 주간 채점 후 `data/processed/promo_targets_<주>.csv`에서 경계 후보를 확인한다.
2. 후보를 `treatment`/`control` 1:1로 배정하고 `assigned_at`을 남긴다.
3. 집행 후 `compliant`와 `cost`를 채운다.
4. 주간 모니터링에서 처치군·대조군 표본 수와 준수율을 확인한다.
5. 분석은 배정 기준 ITT로 하고, `compliant` 기준 per-protocol은 보조로만 본다.

## 5. 남은 결정

- [ ] 로그 책임자와 승인일
- [ ] Supabase 테이블 생성 권한자
- [ ] 국가별 노출 슬롯 수와 단가
- [ ] 개인정보·계약상 로그 보관 기간
