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
