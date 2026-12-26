-- Nornir Sea waypoints (Supabase project "Nornir", Sydney). Run in the Supabase SQL editor. Safe to run again.
--
-- Each account's own waypoints, so the same marks show on a phone, a tablet and a computer. The app keeps a copy on the
-- device and works offline; it sends changes when it can (newest change wins). A deleted waypoint is kept as deleted
-- (deleted = true) so the account's other devices drop it too.
--
-- Who can do what: a signed-in account can see, add, change and delete its own waypoints only. Nobody else can see them.
-- They go when the account is deleted.

create table if not exists public.waypoints (
  id          uuid primary key,                                            -- made by the app, so a waypoint added offline keeps its id
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name        text not null check (char_length(name) between 1 and 40),
  note        text not null default '' check (char_length(note) <= 200),
  lat         double precision not null check (lat between -90 and 90),
  lon         double precision not null check (lon between -180 and 180),
  color       text not null default 'o' check (color ~ '^[a-z]$'),
  symbol      text not null default 'dia' check (symbol ~ '^[a-z]{1,6}$'),   -- dia, cir, sq, tri, flag, anc, x, fish
  deleted     boolean not null default false,
  updated_at  timestamptz not null default now()
);
-- (26 Dec 2026) the symbol, for tables made before it
alter table public.waypoints add column if not exists symbol text not null default 'dia' check (symbol ~ '^[a-z]{1,6}$');
create index if not exists waypoints_user on public.waypoints (user_id, updated_at desc);

alter table public.waypoints enable row level security;
drop policy if exists "waypoints: own" on public.waypoints;
create policy "waypoints: own" on public.waypoints for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

revoke all on public.waypoints from anon, authenticated;
grant select, insert, update on public.waypoints to authenticated;
grant all on public.waypoints to service_role;

-- at most 2,000 waypoints an account (a GPX import past that is refused)
create or replace function public.waypoints_cap() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.waypoints w where w.user_id = new.user_id) >= 2000 then
    raise exception 'Too many waypoints (2,000 at most).' using errcode = 'P0001';
  end if;
  return new;
end $$;
drop trigger if exists waypoints_cap on public.waypoints;
create trigger waypoints_cap before insert on public.waypoints for each row execute function public.waypoints_cap();
