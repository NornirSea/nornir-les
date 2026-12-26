-- Nornir Sea usage records (Supabase project "Nornir", Sydney). Run in the Supabase SQL editor. Safe to run again.
--
-- What the app records, for signed-in accounts only: a handful of moments (the app opened - at most once a day -, a wind
-- model or forecast chosen, tracking started, 3D used, a place opened, measuring, a Buy button), with the time, the app
-- version and the kind of device. No locations, no tracks, nothing typed.
--
-- Who can do what:
--   * A signed-in account can add records for itself only, and can't read any back (not even its own).
--   * Staff accounts (listed in usage_staff below, by user id) can read a summary through usage_summary().
--   * Records go when the account is deleted. The privacy policy says they are kept for up to two years.

create table if not exists public.usage_events (
  id          bigint generated always as identity primary key,
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  event       text not null check (event ~ '^[a-z0-9_]{1,24}$'),
  detail      text check (detail is null or char_length(detail) <= 80),
  app_version text check (app_version is null or char_length(app_version) <= 16),
  device      text check (device is null or device in ('phone', 'tablet', 'computer')),
  at          timestamptz not null default now()
);
create index if not exists usage_events_at on public.usage_events (at desc);
create index if not exists usage_events_user on public.usage_events (user_id, at desc);

alter table public.usage_events enable row level security;
drop policy if exists "usage: add own" on public.usage_events;
create policy "usage: add own" on public.usage_events for insert to authenticated
  with check (user_id = (select auth.uid()) and at > now() - interval '7 days' and at < now() + interval '1 hour');
revoke all on public.usage_events from anon, authenticated;
grant insert (event, detail, app_version, device, at) on public.usage_events to authenticated;

-- staff who may read the summary (hello@jurimegarrity.com, info@tassafe.com.au)
create or replace function public.usage_staff() returns boolean
  language sql stable security definer set search_path = '' as $$
  select (select auth.uid()) in ('81781d5b-2062-4ba2-80b2-8d64a4113cf6'::uuid, 'effef1ee-293f-43ee-8652-4f8e4da6f98b'::uuid);
$$;

-- the summary behind the Usage page in Nornir Sea (staff only; anyone else gets null)
create or replace function public.usage_summary(days int default 14) returns json
  language plpgsql stable security definer set search_path = '' as $$
declare d int := least(greatest(coalesce(days, 14), 1), 90); since timestamptz; res json;
begin
  if not public.usage_staff() then return null; end if;
  since := date_trunc('day', now() at time zone 'Australia/Hobart') at time zone 'Australia/Hobart' - make_interval(days => d - 1);
  select json_build_object(
    'generated', now(),
    'days', d,
    'accounts', (select count(*) from auth.users),
    'new_7d', (select count(*) from auth.users where created_at > now() - interval '7 days'),
    'active_today', (select count(distinct user_id) from public.usage_events
                     where at >= date_trunc('day', now() at time zone 'Australia/Hobart') at time zone 'Australia/Hobart'),
    'active_7d', (select count(distinct user_id) from public.usage_events where at > now() - interval '7 days'),
    'daily', (select coalesce(json_agg(x order by x.day), '[]'::json) from (
        select g.day::date as day,
               (select count(distinct e.user_id) from public.usage_events e
                 where (e.at at time zone 'Australia/Hobart')::date = g.day::date) as active,
               (select count(*) from auth.users u where (u.created_at at time zone 'Australia/Hobart')::date = g.day::date) as signups
        from generate_series((since at time zone 'Australia/Hobart')::date, (now() at time zone 'Australia/Hobart')::date, interval '1 day') g(day)) x),
    'events', (select coalesce(json_agg(x order by x.n desc), '[]'::json) from (
        select event, coalesce(detail, '') as detail, count(*) as n, count(distinct user_id) as users
        from public.usage_events where at >= since group by event, coalesce(detail, '') order by count(*) desc limit 40) x),
    'users', (select coalesce(json_agg(x order by x.last_seen desc nulls last, x.created_at desc), '[]'::json) from (
        select u.id,
               coalesce(nullif(u.raw_user_meta_data->>'full_name', ''), nullif(u.raw_user_meta_data->>'name', ''), split_part(u.email, '@', 1)) as name,
               u.email, u.created_at, u.last_sign_in_at,
               max(e.at) as last_seen,
               count(distinct (e.at at time zone 'Australia/Hobart')::date) filter (where e.at >= since) as days_active,
               count(e.id) filter (where e.at >= since) as events,
               (array_agg(e.device order by e.at desc) filter (where e.device is not null))[1] as device,
               (array_agg(e.app_version order by e.at desc) filter (where e.app_version is not null))[1] as version
        from auth.users u left join public.usage_events e on e.user_id = u.id
        group by u.id) x)
  ) into res;
  return res;
end $$;
revoke all on function public.usage_summary(int) from public, anon;
grant execute on function public.usage_summary(int) to authenticated;
revoke all on function public.usage_staff() from public, anon;
grant execute on function public.usage_staff() to authenticated;
