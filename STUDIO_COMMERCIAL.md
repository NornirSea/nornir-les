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
- Done (9 Dec 2026): both apps use their own Nornir wind colour scale, with a colour-blind option.


## Capacity and model size (decided 6 Dec 2026)
- **GitHub can't run the paid service.** Its free plan for organisations runs about 20 jobs at once (one job per wind
  direction, up to ~4.5 h each), and GitHub's terms don't allow its hosted runners to be used to sell a service. Fine for
  testing the prototype only.
- **Handling a rush:** orders go into a queue; AWS Batch (spot) starts as many machines as the queue needs and stops them
  when idle. Ask AWS to raise the account's vCPU quota well before launch (new accounts start low). Spot machines can be
  reclaimed mid-run, so use PALM restart files or fall back to on-demand. Optional Hetzner server for steady base load
  with AWS taking the overflow. Each order's price includes its compute hours, so cost scales with sales.
- **No fixed size cap.** The prototype's 60 km / 400 x 320 cells / 4.5 h limits come from GitHub. PALM splits a model
  across many cores and linked machines, so customers can draw big areas and pay more.
- **Cost grows faster than area:** doubling the side length is about 8x the compute (4x cells, 2x run time for the wind
  to cross); halving the grid (100 m -> 50 m) is about 16x. E.g. from a 20 km box at 100 m: 60 km at 100 m ~25-30x,
  60 km at 50 m ~400x.
- **Pricing:** base fee + estimated compute hours, price shown before payment (needs the terrain-aware estimate above).
- **Limit by turnaround, not size:** e.g. "ready within 24 h" using multi-machine runs; anything larger gets a custom quote.
- **Up to about 150 km a side.** Beyond roughly 100-150 km a single steady inflow wind stops being realistic (weather
  varies across the area, sea breezes, fronts, earth's rotation); that needs PALM fed from a weather model, a separate
  and dearer product.
- **Finest grid 50 m on world data** (30 m free terrain). 25 m or 10 m only where local LiDAR exists (Tasmania has good
  cover), as a premium option.
- **Large models in the browser need map tiles:** a 60 km model at 50 m is ~1.4 M cells per direction; bigger ones must be
  split into tiles that load as you zoom before they can be sold.
