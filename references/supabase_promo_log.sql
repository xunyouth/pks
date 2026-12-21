-- 실제 프로모션 A/B 집행 로그
-- Supabase SQL Editor에서 한 번 실행한다. 쓰기는 service 키(서버)만 사용한다.

create table if not exists public.promo_log (
  assignment_id text primary key,
  week date not null,
  category text not null,
  key text not null,
  country text not null,
  arm text not null check (arm in ('treatment', 'control')),
  placement text not null check (placement in ('home_slot', 'local_push', 'global_sns', 'home_slot+local_push')),
  assigned_at timestamptz not null,
  cost numeric not null default 0 check (cost >= 0),
  compliant boolean not null default false,
  model_version text not null,
  prob numeric check (prob >= 0 and prob <= 1),
  notes text,
  created_at timestamptz not null default now()
);

create unique index if not exists promo_log_unique
  on public.promo_log (week, category, key, country, placement);

alter table public.promo_log enable row level security;

-- 대시보드/분석은 anon 읽기만 허용한다. 쓰기 정책은 만들지 않는다.
drop policy if exists promo_log_read on public.promo_log;
create policy promo_log_read on public.promo_log
  for select using (true);
