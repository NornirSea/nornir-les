-- Nornir Sea Places: notes from sailors on moorings, anchorages and other places (Supabase project "Nornir", Sydney).
-- Run in the Supabase SQL editor. Safe to run again.
--
-- Who can do what:
--   * Reading and adding notes needs a signed-in account with Nornir Sea access (every account during the beta; later the
--     paid plan). People without access see nothing.
--   * The name on a note is set here, from the account's own details (first name and the first letter of the last name),
--     so nobody can post under someone else's name.
--   * People can delete their own notes. Nobody can edit a note (delete it and add a new one).
--   * Anyone with access can report a note once. Three reports from different people hide it until Nornir looks at it
--     (see "reported notes" at the bottom). Nornir can hide or delete any note from the SQL editor or table editor.

-- ------------------------------------------------------------------ notes
create table if not exists public.places_notes (
  id          uuid primary key default gen_random_uuid(),
  place       text not null check (place ~ '^[a-z0-9:_-]{1,60}$'),       -- e.g. mast:nubeena-1 (ids in the app's MOOR list)
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  author      text not null default '',                                   -- "Juri M.", set by the trigger below
  body        text not null check (char_length(btrim(body)) between 1 and 1000),
  created_at  timestamptz not null default now(),
  hidden      boolean not null default false
);
create index if not exists places_notes_place on public.places_notes (place, created_at desc);
create index if not exists places_notes_user on public.places_notes (user_id, created_at desc);

-- Nornir Sea access right now (beta, trial, paid or comp row that hasn't ended)
create or replace function public.places_access() returns boolean
  language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.nornir_access a
                 where a.user_id = (select auth.uid()) and a.product = 'regatta' and a.ends_at > now());
$$;

-- every new note: the author's name from their account, the time from the server, not hidden; at most 10 notes in 10 minutes
create or replace function public.places_note_new() returns trigger
  language plpgsql security definer set search_path = '' as $$
declare f text; l text;
begin
  select btrim(u.raw_user_meta_data ->> 'first_name'), btrim(u.raw_user_meta_data ->> 'last_name') into f, l
    from auth.users u where u.id = new.user_id;
  if coalesce(f, '') = '' or coalesce(l, '') = '' then
    raise exception 'Add your first and last name before adding a note.' using errcode = 'P0001';
  end if;
  if (select count(*) from public.places_notes n where n.user_id = new.user_id and n.created_at > now() - interval '10 minutes') >= 10 then
    raise exception 'Too many notes just now. Please wait a few minutes.' using errcode = 'P0001';
  end if;
  new.author := left(f, 40) || ' ' || upper(left(l, 1)) || '.';
  new.body := btrim(new.body);
  new.created_at := now();
  new.hidden := false;
  return new;
end $$;
drop trigger if exists places_note_new on public.places_notes;
create trigger places_note_new before insert on public.places_notes for each row execute function public.places_note_new();

alter table public.places_notes enable row level security;
revoke all on public.places_notes from anon, authenticated;
grant select, delete on public.places_notes to authenticated;
grant insert (place, body) on public.places_notes to authenticated;
grant all on public.places_notes to service_role;

drop policy if exists "read notes" on public.places_notes;
create policy "read notes" on public.places_notes for select to authenticated
  using ((select public.places_access()) and (not hidden or user_id = (select auth.uid())));

drop policy if exists "add own notes" on public.places_notes;
create policy "add own notes" on public.places_notes for insert to authenticated
  with check ((select public.places_access()) and user_id = (select auth.uid()));

drop policy if exists "delete own notes" on public.places_notes;
create policy "delete own notes" on public.places_notes for delete to authenticated
  using (user_id = (select auth.uid()));

-- ------------------------------------------------------------------ reports
create table if not exists public.places_note_reports (
  note_id     uuid not null references public.places_notes (id) on delete cascade,
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  created_at  timestamptz not null default now(),
  primary key (note_id, user_id)
);

alter table public.places_note_reports enable row level security;
revoke all on public.places_note_reports from anon, authenticated;
grant insert (note_id) on public.places_note_reports to authenticated;
grant all on public.places_note_reports to service_role;

drop policy if exists "report notes" on public.places_note_reports;
create policy "report notes" on public.places_note_reports for insert to authenticated
  with check ((select public.places_access()) and user_id = (select auth.uid())
              and not exists (select 1 from public.places_notes n where n.id = note_id and n.user_id = (select auth.uid())));

-- three reports hide the note
create or replace function public.places_note_reported() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  if (select count(*) from public.places_note_reports r where r.note_id = new.note_id) >= 3 then
    update public.places_notes set hidden = true where id = new.note_id;
  end if;
  return new;
end $$;
drop trigger if exists places_note_reported on public.places_note_reports;
create trigger places_note_reported after insert on public.places_note_reports for each row execute function public.places_note_reported();

-- ------------------------------------------------------------------ for Nornir (SQL editor only)
-- reported notes, most reported first:
--   select n.id, n.place, n.author, n.body, n.hidden, n.created_at, count(r.*) as reports
--   from public.places_notes n join public.places_note_reports r on r.note_id = n.id
--   group by n.id order by reports desc, n.created_at desc;
-- remove a note:            delete from public.places_notes where id = '…';
-- put a hidden note back:   update public.places_notes set hidden = false where id = '…';
--                           delete from public.places_note_reports where note_id = '…';
