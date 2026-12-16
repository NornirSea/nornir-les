-- Payments for Windfield orders (Stripe). Run once in the Supabase SQL editor, after schema.sql. Safe to run again.
-- An order placed by a customer starts "unpaid"; Stripe's webhook (functions/api/stripe/webhook.js, using the service key)
-- marks it "paid" and starts the run. Customers can't mark their own orders paid: they may only place unpaid (or, staff,
-- new) orders, and only rename them afterwards.
alter table public.windfield_orders add column if not exists stripe_session text;
alter table public.windfield_orders add column if not exists paid_at timestamptz;
alter table public.windfield_orders add column if not exists amount_paid numeric(10, 2);
alter table public.windfield_orders add column if not exists note text;
alter table public.windfield_orders drop constraint if exists windfield_orders_status_check;
alter table public.windfield_orders add constraint windfield_orders_status_check
  check (status in ('unpaid', 'paid', 'new', 'running', 'done', 'failed', 'cancelled'));

drop policy if exists "place own orders" on public.windfield_orders;
create policy "place own orders" on public.windfield_orders for insert to authenticated
  with check (user_id = (select auth.uid()) and status in ('new', 'unpaid') and model_id is null
              and stripe_session is null and paid_at is null and amount_paid is null);

-- The payment server (Cloudflare, with the secret key) reads orders, marks them paid and saves the Stripe session.
-- Newer Supabase projects don't give the service role table access by default, so grant it here.
grant select, insert, update on public.windfield_orders to service_role;
