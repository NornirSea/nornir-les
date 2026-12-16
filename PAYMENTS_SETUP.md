# Windfield card payments (Stripe) – setup

Payments for one-off Windfield models are built in but switched off until the steps below are done. Nothing is charged and nobody sees a Pay button until then.

## How it works
1. A signed-in customer draws an area and presses **Pay A$N and run model** (only shown with pay mode on: open `/studio/app/?pay` once on a device; `?pay=off` turns it off).
2. The order is saved as *unpaid*, then the server (`/api/windfield/checkout`) re-prices it itself, so the browser can't change the price, and sends the customer to Stripe's own card page.
3. Stripe tells the server when payment succeeds (`/api/stripe/webhook`, signature checked). The order is marked *paid* and, if a run token is set, the model run starts. If the amount paid doesn't match the price, the order is held for you to check and no run starts.
4. The customer comes back to Windfield and sees "Payment received".

Prices include GST. They are set in `payments/plan.js` (and the same numbers in `studio/app/index.html`; `test/payments.test.mjs` checks the two agree). Agreed 16 Dec 2026: every model starts at 6 × 6 km; the first direction costs A$8 (200 m), A$12 (100 m) or A$18 (50 m) for that area, and larger areas cost more in bands that get cheaper per km² (A$1.00/km² for the first 10 km², then A$0.30, A$0.10, A$0.03, A$0.01, A$0.005, times 0.45 / 0.675 / 1.01 for 200 / 100 / 50 m). Each extra direction is 60% off (minimum A$3 / A$5 / A$8), also when added later to a model the customer owns. A running-cost floor keeps every direction at 3x (first) or 2.5x (extra) its estimated AWS cost, which only matters for large areas. Stripe needs no products or prices set up: each checkout sends the order's own price.

## Your steps (do them in test mode first)
1. **Stripe account:** sign up at stripe.com and stay in *Test mode* (toggle at the top). Enter business and bank details yourself when you go live.
2. **Database:** in Supabase → SQL editor, paste and run `supabase/payments.sql` once.
3. **Webhook:** Stripe → Developers → Webhooks → Add endpoint
   - URL: `https://getnornir.com/api/stripe/webhook`
   - Events: `checkout.session.completed` and `checkout.session.async_payment_succeeded`
   - Copy its *Signing secret* (starts `whsec_`).
4. **Secrets:** Cloudflare → Workers & Pages → the getnornir project → Settings → Variables and secrets (Production). Add as *Secret*, never in chat or in GitHub:
   | Name | Where it comes from |
   |---|---|
   | `STRIPE_SECRET_KEY` | Stripe → Developers → API keys → Secret key (`sk_test_…` while testing) |
   | `STRIPE_WEBHOOK_SECRET` | the `whsec_…` from step 3 |
   | `SUPABASE_URL` | Supabase → Project settings → API → Project URL |
   | `SUPABASE_SERVICE_KEY` | Supabase → Project settings → API → `service_role` key |
   | `SITE_URL` | `https://getnornir.com` |
   | `GH_DISPATCH_TOKEN` (optional) | GitHub token that can start runs in nornir-les; without it, paid orders wait for you to start them |
   Then redeploy (any push does it) so the secrets are picked up.
5. **Test:** open `https://getnornir.com/studio/app/?pay`, sign in, draw a small area and pay with Stripe's test card `4242 4242 4242 4242`, any future date, any CVC. Check the order shows as paid.
6. **Go live:** switch Stripe to live mode, make a live webhook (same URL, events), and replace the two Stripe secrets with the live ones.

## Before taking real money
GitHub's terms don't allow its free hosted runners to be used to sell a service, so paid model runs need their own compute (e.g. AWS) before live payments start. Test mode is fine meanwhile.
