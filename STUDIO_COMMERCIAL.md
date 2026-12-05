# Windfield Studio: list for the commercial build

Things deliberately left out of the GitHub prototype, to do when Studio moves to its own platform.

## Ordering
- **Terrain-aware estimate before payment.** When an area is drawn, read the world elevation tiles the map already
  loads (Mapzen/AWS terrarium) for each direction's model domain: highest ground, slopes, where it sits. Run the same
  time calculation as `scripts/studio_build.py` (points x simulated time / grid, times the mountain allowance) so the
  quote and "ready in" match the run. Pick the feasible grid up front ("50 m won't fit with kunanyi upwind; 100 m runs in
  about 40 min") instead of switching mid-run. Show a preview of the terrain the model will use inside the blue outline,
  and the hills smoothed away at the edges, with the "extend the area upwind" warnings while drawing. The run still
  re-checks with Copernicus and flags a large difference. About half a day in the prototype; added 5 Dec 2026.
- Logins and accounts (replacing the GitHub token), real payments, receipts.

## Hosting
- Compute off GitHub Actions (6-hour job cap, 4 cores, public repo).
- Results private to each customer (prototype results are public in this repo).

## Before launch: decisions and tests
- **Test FastEddy (NCAR, Apache 2.0) against PALM.** GPU-only model, so it needs a rented NVIDIA GPU machine (L4 / A10 /
  A100 class, a few hours, well under US$20) connected to GitHub as a self-hosted runner. Run the Hobart westerly at the
  same size and detail and score it against John Garrow, Newtown, Port Tower and the Bridge (PALM WNW scores about 10%).
  If it is as accurate and much faster, Studio could promise results in minutes and compute costs fall. Its smooth
  terrain may also fix PALM's slow, blocky steep slopes. Optional: WindNinja (US Forest Service) as a free instant preview.
- **Map provider:** Mapbox (best designer and imagery, per-load pricing, no spending cap, check offline tile storage) or
  MapTiler (works with our MapLibre code, flat monthly plans). Either replaces the Esri imagery licence.
- **Accounts and payments:** Supabase (logins plus the database of who has which areas, levels and end dates; Pro plan
  covers 100,000 people signing in each month) with Stripe (Checkout, subscriptions, customer portal, tax). Venue packs
  and results move to private storage handed out to signed-in customers.
- **Compute:** AWS Batch on spot machines to start (no cost when idle), a dedicated server (for example Hetzner) once
  orders are steady. First measure PALM on 48-64 cores with the Hobart, Sheffield and Patagonia cases.
- Replace the wind colour scale (PredictWind-derived) before going commercial.

