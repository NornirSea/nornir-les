-- Nornir Sea club pack, step 1: clubs, their members and their marks (Supabase project "Nornir", Sydney).
-- Run in the Supabase SQL editor. Safe to run again.
--
-- The club pack is sold to a club on an annual price, for the club and its members (separate from the base account
-- and region pack sold to everyday users). Each club has:
--   clubs         the club itself: name, short name, a join code members type in, and when its club pack runs until
--   club_members  who belongs: committee (can run the club's page) or member; a new join waits for the committee
--   club_marks    the club's marks (race marks, moorings, waypoints), managed by the committee, seen by its members
--
-- Who can do what:
--   - anyone signed in can look a club up by its join code (join_club) and ask to join; nothing else is public
--   - members (once approved) can see their club, its members' names and its marks
--   - committee can add, move, edit and delete marks, approve or remove members, and make others committee
--   - staff (Nornir) set up clubs and their first committee member here in the SQL editor
-- Positions of boats in races come in a later step (races), with a consent per race.

create table if not exists public.clubs (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (char_length(name) between 2 and 80),
  short_name  text not null check (char_length(short_name) between 2 and 12),
  join_code   text not null unique check (join_code ~ '^[A-Z0-9]{6,10}$'),
  paid_until  date,                                   -- end of the club's annual club pack; null = demo / not yet paid
  lat         double precision check (lat between -90 and 90),
  lon         double precision check (lon between -180 and 180),
  created_at  timestamptz not null default now()
);

create table if not exists public.club_members (
  club_id     uuid not null references public.clubs (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade,
  role        text not null default 'member' check (role in ('member', 'committee')),
  status      text not null default 'pending' check (status in ('pending', 'active')),
  name        text not null default '' check (char_length(name) <= 60),     -- as the member gave it when joining
  boat        text not null default '' check (char_length(boat) <= 60),
  joined_at   timestamptz not null default now(),
  primary key (club_id, user_id)
);
create index if not exists club_members_user on public.club_members (user_id);

create table if not exists public.club_marks (
  id          uuid primary key default gen_random_uuid(),
  club_id     uuid not null references public.clubs (id) on delete cascade,
  name        text not null check (char_length(name) between 1 and 40),
  kind        text not null default 'mark' check (kind in ('mark', 'start', 'finish', 'mooring', 'waypoint')),
  note        text not null default '' check (char_length(note) <= 200),
  lat         double precision not null check (lat between -90 and 90),
  lon         double precision not null check (lon between -180 and 180),
  demo        boolean not null default false,          -- placed for a demo, not a real club mark
  deleted     boolean not null default false,          -- kept as deleted so members' devices drop it too
  updated_by  uuid default auth.uid() references auth.users (id) on delete set null,
  updated_at  timestamptz not null default now()
);
create index if not exists club_marks_club on public.club_marks (club_id, updated_at desc);

-- helpers (security definer so the policies below don't loop back through club_members' own policy)
create or replace function public.club_is_member(c uuid) returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from club_members where club_id = c and user_id = auth.uid() and status = 'active') $$;
create or replace function public.club_is_committee(c uuid) returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from club_members where club_id = c and user_id = auth.uid() and status = 'active' and role = 'committee') $$;

-- a member types the club's join code: the join waits for the committee. Returns the club's name, or null for a wrong code.
create or replace function public.join_club(code text, member_name text default '', boat_name text default '')
returns text language plpgsql security definer set search_path = public as $$
declare c clubs%rowtype;
begin
  if auth.uid() is null then return null; end if;
  select * into c from clubs where join_code = upper(trim(code));
  if not found then return null; end if;
  insert into club_members (club_id, user_id, name, boat) values (c.id, auth.uid(), left(member_name, 60), left(boat_name, 60))
    on conflict (club_id, user_id) do update set name = excluded.name, boat = excluded.boat;
  return c.name;
end $$;

alter table public.clubs enable row level security;
alter table public.club_members enable row level security;
alter table public.club_marks enable row level security;

drop policy if exists "clubs: members see" on public.clubs;
create policy "clubs: members see" on public.clubs for select to authenticated using (public.club_is_member(id));

drop policy if exists "club_members: own row" on public.club_members;
create policy "club_members: own row" on public.club_members for select to authenticated using (user_id = (select auth.uid()));
drop policy if exists "club_members: club sees" on public.club_members;
create policy "club_members: club sees" on public.club_members for select to authenticated using (public.club_is_member(club_id));
drop policy if exists "club_members: committee changes" on public.club_members;
create policy "club_members: committee changes" on public.club_members for update to authenticated
  using (public.club_is_committee(club_id)) with check (public.club_is_committee(club_id));
drop policy if exists "club_members: committee removes, or leave" on public.club_members;
create policy "club_members: committee removes, or leave" on public.club_members for delete to authenticated
  using (public.club_is_committee(club_id) or user_id = (select auth.uid()));

drop policy if exists "club_marks: members see" on public.club_marks;
create policy "club_marks: members see" on public.club_marks for select to authenticated using (public.club_is_member(club_id));
drop policy if exists "club_marks: committee changes" on public.club_marks;
create policy "club_marks: committee changes" on public.club_marks for all to authenticated
  using (public.club_is_committee(club_id)) with check (public.club_is_committee(club_id));

revoke all on public.clubs, public.club_members, public.club_marks from anon;
grant select on public.clubs to authenticated;
grant select, update, delete on public.club_members to authenticated;
grant select, insert, update, delete on public.club_marks to authenticated;
revoke all on function public.join_club(text, text, text) from public, anon;
grant execute on function public.join_club(text, text, text) to authenticated;

-- Demo: Mersey Yacht Club (the user's club), with both staff accounts as committee and four demo marks off the
-- north-west coast near Ulverstone and Port Sorell (placed for the demo only, not the club's real marks). Club
-- position: the clubhouse pin from Places. Logo: not used until the club agrees.
insert into public.clubs (name, short_name, join_code, lat, lon)
  values ('Mersey Yacht Club', 'MYC', 'MERSEY1', -41.1895, 146.3696)
  on conflict (join_code) do nothing;
insert into public.club_members (club_id, user_id, role, status, name)
  select c.id, u.id, 'committee', 'active', 'Juri' from public.clubs c,
    (values ('81781d5b-2062-4ba2-80b2-8d64a4113cf6'::uuid), ('effef1ee-293f-43ee-8652-4f8e4da6f98b'::uuid)) as u(id)   -- both staff accounts
  where c.join_code = 'MERSEY1'
  on conflict (club_id, user_id) do update set role = 'committee', status = 'active';
insert into public.club_marks (club_id, name, kind, note, lat, lon, demo)
  select c.id, m.name, m.kind, 'Demo mark', m.lat, m.lon, true from public.clubs c,
    (values ('Demo start, off the Bluff', 'start', -41.138, 146.362),
            ('Demo mark A, off Ulverstone', 'mark', -41.128, 146.180),
            ('Demo mark B, off Port Sorell', 'mark', -41.118, 146.545),
            ('Demo finish, off the Bluff', 'finish', -41.136, 146.372)) as m(name, kind, lat, lon)
  where c.join_code = 'MERSEY1' and not exists (select 1 from public.club_marks k where k.club_id = c.id and k.demo);
