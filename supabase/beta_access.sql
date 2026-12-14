-- Nornir Sea beta (14 Dec 2026): every account gets Nornir Sea free for the whole beta, instead of a 30-day trial.
-- Run once in the Supabase SQL editor (project namgfyxjramlgymatwta). Safe to run again.
-- The app (1.56.1 and later) treats plan 'beta' as having no end date; ends_at is only a far-off placeholder.

-- 1. allow the new plan
alter table public.nornir_access drop constraint if exists nornir_access_plan_check;
alter table public.nornir_access add constraint nornir_access_plan_check check (plan in ('trial', 'beta', 'paid', 'comp'));

-- 2. new accounts get beta access
create or replace function public.nornir_new_user_access() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  insert into public.nornir_access (user_id, product, plan, ends_at)
  values (new.id, 'regatta', 'beta', '2099-12-31')
  on conflict (user_id, product) do nothing;
  return new;
end $$;

-- 3. everyone on the old 30-day trial (still running or already ended) moves to beta; paid and comp rows are left alone
update public.nornir_access set plan = 'beta', ends_at = '2099-12-31', updated_at = now()
  where product = 'regatta' and plan = 'trial';

-- 4. any account without a row yet gets one
insert into public.nornir_access (user_id, product, plan, ends_at)
  select id, 'regatta', 'beta', '2099-12-31' from auth.users
  on conflict (user_id, product) do nothing;

-- check: how many accounts are on each plan
select plan, count(*) from public.nornir_access where product = 'regatta' group by plan;
