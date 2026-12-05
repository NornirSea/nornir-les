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
