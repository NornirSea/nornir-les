-- Nornir Sea waypoint routes (Supabase project "Nornir", Sydney). Run in the Supabase SQL editor. Safe to run again.
--
-- Each account's own routes: a name and its points in order. Since app 1.174.0 each point is {"lon", "lat", "name"?}
-- (no table change: points is jsonb); routes saved by older versions listed waypoint ids (from public.waypoints), and the
-- app turns those into points the first time it sees them. Kept on the device too and synced like the waypoints (newest
-- change wins); a deleted route is kept as deleted (deleted = true) so the account's other devices drop it too.
--
-- Who can do what: a signed-in account can see, add, change and delete its own routes only. They go with the account.

create table if not exists public.routes (
  id          uuid primary key,
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  name        text not null check (char_length(name) between 1 and 40),
  points      jsonb not null default '[]'::jsonb check (jsonb_typeof(points) = 'array' and jsonb_array_length(points) <= 200),
  deleted     boolean not null default false,
  updated_at  timestamptz not null default now()
);
create index if not exists routes_user on public.routes (user_id, updated_at desc);

alter table public.routes enable row level security;
drop policy if exists "routes: own" on public.routes;
create policy "routes: own" on public.routes for all to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

revoke all on public.routes from anon, authenticated;
grant select, insert, update on public.routes to authenticated;
grant all on public.routes to service_role;

-- at most 500 routes an account
create or replace function public.routes_cap() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.routes r where r.user_id = new.user_id) >= 500 then
    raise exception 'Too many routes (500 at most).' using errcode = 'P0001';
  end if;
  return new;
end $$;
drop trigger if exists routes_cap on public.routes;
create trigger routes_cap before insert on public.routes for each row execute function public.routes_cap();
