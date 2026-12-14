-- Nornir accounts database (Supabase project "Nornir", Sydney). Run in the Supabase SQL editor.
-- Each app keeps its own tables; every table has Row Level Security so a signed-in person only ever
-- reaches their own rows. Safe to run again.

-- ------------------------------------------------------------------ Windfield orders
create table if not exists public.windfield_orders (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  created_at  timestamptz not null default now(),
  name        text not null check (char_length(name) between 1 and 120),
  bbox        double precision[] not null check (array_length(bbox, 1) = 4),
  directions  double precision[] not null check (array_length(directions, 1) between 1 and 8),
  dx          integer not null check (dx in (50, 100, 200)),
  add_to      text check (add_to ~ '^[od][0-9]{1,20}$'),    -- directions added to a model already made
  price_aud   numeric(10, 2),                               -- as shown at the time (no payments yet)
  status      text not null default 'new' check (status in ('new', 'running', 'done', 'failed', 'cancelled')),
  model_id    text check (model_id ~ '^[od][0-9]{1,20}$')    -- the published model it made (set by Nornir)
);
create index if not exists windfield_orders_user on public.windfield_orders (user_id, created_at desc);

alter table public.windfield_orders enable row level security;

-- the website (signed in) may read its own orders, place new ones and rename them; nothing else
revoke all on public.windfield_orders from anon, authenticated;
grant select, insert on public.windfield_orders to authenticated;
grant update (name) on public.windfield_orders to authenticated;

drop policy if exists "read own orders" on public.windfield_orders;
create policy "read own orders" on public.windfield_orders for select to authenticated
  using (user_id = (select auth.uid()));

drop policy if exists "place own orders" on public.windfield_orders;
create policy "place own orders" on public.windfield_orders for insert to authenticated
  with check (user_id = (select auth.uid()) and status = 'new' and model_id is null);

drop policy if exists "rename own orders" on public.windfield_orders;
create policy "rename own orders" on public.windfield_orders for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- ------------------------------------------------------------------ Access periods (free beta, later paid plans)
-- One row per person and product. During the beta every account gets Nornir Sea free, no card needed (plan 'beta',
-- which the app treats as having no end date; ends_at is just a far-off placeholder).
-- (Nornir Sea was called Regatta; its product key stays 'regatta' so existing rows keep working.)
-- People can read their own rows; only Nornir (service role, SQL editor, or later the payment webhook) changes them.
create table if not exists public.nornir_access (
  user_id     uuid not null references auth.users (id) on delete cascade,
  product     text not null check (product in ('regatta', 'windfield')),
  plan        text not null default 'trial' check (plan in ('trial', 'beta', 'paid', 'comp')),
  starts_at   timestamptz not null default now(),
  ends_at     timestamptz not null,
  updated_at  timestamptz not null default now(),
  primary key (user_id, product)
);

alter table public.nornir_access enable row level security;
revoke all on public.nornir_access from anon, authenticated;
grant select on public.nornir_access to authenticated;

drop policy if exists "read own access" on public.nornir_access;
create policy "read own access" on public.nornir_access for select to authenticated
  using (user_id = (select auth.uid()));

-- the free beta access starts the moment an account is made
create or replace function public.nornir_new_user_access() returns trigger
  language plpgsql security definer set search_path = '' as $$
begin
  insert into public.nornir_access (user_id, product, plan, ends_at)
  values (new.id, 'regatta', 'beta', '2099-12-31')
  on conflict (user_id, product) do nothing;
  return new;
end $$;

drop trigger if exists nornir_new_user_access on auth.users;
create trigger nornir_new_user_access after insert on auth.users
  for each row execute function public.nornir_new_user_access();

-- accounts made before this ran (testers) get the same beta access
insert into public.nornir_access (user_id, product, plan, ends_at)
  select id, 'regatta', 'beta', '2099-12-31' from auth.users
  on conflict (user_id, product) do nothing;

-- to give someone more time by hand (a club, a tester):
--   update public.nornir_access set plan = 'comp', ends_at = '2027-03-31', updated_at = now()
--   where product = 'regatta' and user_id = (select id from auth.users where email = 'someone@example.com');
