-- Windfield "model ready" emails. Run once in the Supabase SQL editor, after schema.sql and payments.sql. Safe to run again.
-- functions/api/windfield/notify.js (service key) sets emailed_at when it has emailed the report, so each order is
-- emailed once even if the finished run calls it twice. Customers can't change it (they may only rename orders).
alter table public.windfield_orders add column if not exists emailed_at timestamptz;
