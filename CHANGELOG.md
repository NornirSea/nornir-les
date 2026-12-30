## Wind model runs (21 Dec 2026): NW, NNW and SSE added to the Hobart region model
- Each added to d50457055327 "Hobart region 100 m (SE Tasmania)" (now N, SSE, SE, S, SW, WSW, W, WNW, NW, NNW), live for every account. Figures are shares of the inflow wind (Storm Bay, open water, land: medians at 10/30/50 m) and Derwent sensors as a share of Storm Bay at 10 m.
- NW (315°, land inflow): 307 min, about US$16.40. Storm Bay 1.15/1.23/1.26, open water 1.09, land 0.43. Tasman Bridge 0.87-0.89 from 326°, Newtown 0.60, John Garrow 0.94: turned down the valley, close to measured north-westerlies.
- NNW (338°, land inflow): 312 min, about US$16.60. Storm Bay 1.20/1.28/1.32, open water 1.08, land 0.42. Bridges 0.89-0.97 from 342°, Newtown 0.67, John Garrow 1.06.
- SSE (158°, sea inflow): 261 min, about US$13.90. Storm Bay 1.01/1.12/1.17, open water 0.94, land 0.36. Bridges 1.22-1.24 from 167°, Newtown 0.96, John Garrow 1.10: the sea breeze funnels up the river.
- NE (45°, sea inflow): 246 min, about US$13.10. Storm Bay 0.95/1.02/1.05, open water 1.00, land 0.36. Tasman Bridge 0.74-0.75 from 34°, Newtown 0.16 (in the lee from 25°), John Garrow 0.89. Model now 11 directions.
- E (90°, sea inflow): 256 min, about US$13.60. Storm Bay 0.95/1.01/1.03, open water 0.95, land 0.37. Tasman Bridge 0.36-0.37 from 111°, Newtown 0.55, John Garrow 0.58: the eastern shore's hills shelter the lower Derwent.
- ESE (112°, sea inflow): 261 min, about US$13.90. Storm Bay 0.95/1.05/1.10, open water 0.93, land 0.38. Bridges 0.54-0.60 from 144° (turned up the river), Newtown 0.76, John Garrow 0.91.
- ENE (68°, sea inflow): 266 min, about US$14.20. Storm Bay 0.97/1.02/1.05, open water 0.98, land 0.37. Bridges 0.32-0.34 from 60-64°, Newtown 0.37, John Garrow 0.68.
- NNE (22.5°, sea inflow): 236 min, about US$12.60. Storm Bay 1.11/1.19/1.22, open water 1.01, land 0.36. Tasman Bridge 0.64-0.65 from 7-9° (turned down the river), Newtown 0.35, John Garrow 0.77.
- SSW (202.5°, land inflow): 276 min, about US$14.70. Storm Bay 1.17/1.28/1.33, open water 1.09, land 0.41. Tasman Bridge 0.74-0.75 from 181° (turned up the river), Newtown 0.52, John Garrow 0.82.
- The Hobart region model is complete: all 16 directions, every 22.5°. The six run overnight (NE, E, ESE, ENE, NNE, SSW) took 1,541 machine-minutes, about US$82.

## 22 Dec 2026 - Hobart light-air runs (thermal, 50 m over the Hobart-South Arm-Kingston circle)

- ESE_DAY: sunny afternoon, light ESE (5.8 kn), sea breeze; 50 m grid with 20 m layers in a 100 m outer grid; c6a.32xlarge Spot, about 4.75 h, about US$13.50. On light ESE afternoons the river blows about 9-11 kn up the Derwent (sensors); this run gives about 11 kn at the bridge where the neutral model gives about 4. Published as Windfield model d50457055401 'Hobart light-air afternoon (sea breeze) 50 m' (scripts/nested_to_studio.py), a beta model in Nornir Sea (region pack).
- 22 Dec evening: the afternoon model republished cut to Juri's circle (centre off Taroona, 12.25 km) and smoothed over 250 m (wind as a vector, water and land apart) to take out turbulent streaks left by the 18-snapshot average (nested_to_studio.py --circle --smooth); future thermal runs save a map snapshot every minute (cases.json map_dt 60).
- 23 Dec: SSE_DAY and SE_DAY (sunny light-air afternoons, 28.8 km 50 m grid, a map snapshot every minute; about 6.5 h and US$18.50 each on Spot). Against real light afternoons (2-4 pm) both are within 5-12 deg on direction and 0.5-2.5 kn high on speed, except SSE at Bridge North (+4.6 kn: the model's bridge deck speeds the wind up at 50 m; the real sensors don't see it). ESE, SE and SSE are now one model, 'Hobart light air 50 m' (d50457055401: 112/135/158), cut to the circle, smoothed over 250 m and scaled by 0.85 (the runs assume a fully sunny afternoon). scripts/sensor_avg.py reads sensors as 3 x 3-cell averages.
- 26 Dec: NE_DAY (sunny light-air afternoon, light NE). It crashed during set-up on the first core layout; split 64 + 64 cores it ran cleanly. Added to 'Hobart light air 50 m' as NE (d50457055401: 045), with the same circle, 250 m smoothing and upwind-edge smoothing as the other directions, and speeds scaled by 0.80 from measured sunny afternoons.
- 27 Dec: NNW_DAY (sunny light-air afternoon, light NNW, with ECMWF's upper wind for light NNW days; 64 + 64 cores). Crashed once in set-up (restarted by itself), then ran 557 min; 563 min in all on Spot. Added to 'Hobart light air 50 m' as NNW (d50457055401: 338), with the same circle, smoothing and 0.80 speed scale as NE. Model now 10 directions. Sensors (share of inflow, 10 m layer as per NW_DAY): Tasman Bridge South 2.8 from 342°, Bridge North 3.4 from 340°, Newtown 2.9 from 335°, Port Tower 3.0 from 2°: the NNW comes down the river close to straight, a little more northerly at the port. Bridge South sits near the model's edge, so its figures carry less weight.
- 28 Dec: N_DAY (sunny light-air afternoon, light N, land inflow profile; 64 + 64 cores). Ran cleanly in 502 min on Spot. Added to 'Hobart light air 50 m' as N (d50457055401: 000), with the same circle, smoothing and 0.80 speed scale. Model now 11 directions. Sensors (share of inflow, 10 m layer): Newtown 2.4 from 322°, Tasman Bridge North 2.4 from 324°, Bridge South 2.3 from 329°, John Garrow 2.4 (speed only), Port Tower 1.1 from 350°: the northerly is turned down the river valley to come from the NNW-NW at the bridges and Newtown, and is sheltered at the port. Bridge South sits near the model's edge, so its figures carry less weight. No further runs approved.
- 28 Dec: NNE_DAY (sunny light-air afternoon, light NNE; 64 + 64 cores). Ran cleanly in 487 min on Spot. Added to 'Hobart light air 50 m' as NNE (d50457055401: 022), with the same circle, smoothing and 0.80 speed scale. Model now 12 directions. Sensors (share of inflow, 10 m layer): Newtown 2.0 from 310°, Tasman Bridge North 2.4 from 317°, Bridge South 2.2 from 319°, John Garrow 2.1 (speed only), Port Tower 1.1 from 351°: like the northerly, the NNE is turned down the river valley to come from the NW at the bridges and Newtown, and is sheltered at the port. Bridge South sits near the model's edge, so its figures carry less weight. No further runs approved.
- 29 Dec: W_DAY (sunny light-air afternoon, light W; 64 + 64 cores). Ran cleanly in 517 min on Spot. Added to 'Hobart light air 50 m' as W (d50457055401: 270) with the same settings as the others, now written down: `nested_to_studio.py RESULT d50457055401 "Hobart light air 50 m" --circle=-42.9625,147.3778,12.25 --smooth 250 --scale 0.8 --edge 2000,9` (checked: rebuilding NNE with these gives the published 022.json exactly). Model now 13 directions. Sensors (share of inflow, 3 x 3 cells at each sensor's height): Newtown 2.6 from 326°, Tasman Bridge South 3.3 from 329°, Bridge North 3.3 from 328°, John Garrow 1.7 (speed only), Port Tower 1.7 from 332°: the westerly comes off the hills and down the river from the NW over the bridges, and is a little sheltered at the port. Bridge South sits near the model's edge, so its figures carry less weight.
- 29 Dec: WSW_DAY (sunny light-air afternoon, light WSW; 64 + 64 cores). Ran cleanly in 523 min on Spot, alongside W_DAY. Added to 'Hobart light air 50 m' as WSW (d50457055401: 248) with the same settings. Model now 14 directions. Sensors (share of inflow, 3 x 3 cells at each sensor's height): Newtown 2.8 from 343°, Tasman Bridge South 2.4 from 339°, Bridge North 2.3 from 339°, John Garrow 0.6 (speed only), Port Tower 1.6 from 9°: on a sunny afternoon the light WSW is turned right round to come down the river from the NNW at the bridges, and is light and sheltered at John Garrow. Bridge South sits near the model's edge, so its figures carry less weight. SW_DAY and WNW_DAY started together (approved 29 Dec).
- 29 Dec: WNW_DAY (sunny light-air afternoon, light WNW; 64 + 64 cores). Ran cleanly on Spot alongside SW_DAY. Added to 'Hobart light air 50 m' as WNW (d50457055401: 292) with the same settings and speed scale 0.66, set from the light-air check (app point, 194 sunny afternoon hours: measured/run 0.83 at both bridges, 1.15 Newtown, 0.77 John Garrow at x0.8; direction 12-18 deg off). Model now 15 directions. Sensors (share of inflow, 3 x 3 cells at each sensor's height): Newtown 2.0 from 302 deg, Tasman Bridge South 3.0 from 329 deg, Bridge North 3.1 from 327 deg, John Garrow 3.1 (speed only), Port Tower 2.2 from 329 deg.
- 29 Dec: SW_DAY (sunny light-air afternoon, light SW; 64 + 64 cores). Ran cleanly on Spot (finished about 15:50 UTC) and collected to results/nested/SW_DAY, but NOT added to the model yet: the run makes an ESE sea breeze at the bridges (119-120 deg) and a NNE at Newtown (23 deg), while the light-air check (111 sunny afternoon hours) measured SSW-SW there (187-226 deg) - 71-120 deg off, speeds low at the bridges and high at John Garrow. Held for the user's decision.
- 30 Dec: SW_DAY added to 'Hobart light air 50 m' as SW (d50457055401: 225) at the user's request, with the same settings and speed scale 1.25, set from the light-air check so speeds match at the bridges (measured/run 1.56-1.58 at x0.8; Newtown 1.94, John Garrow 0.58). Its direction still differs from what was measured on sunny SW afternoons (it makes an ESE sea breeze at the bridges, measured SSW-SW), as NE does. Model now has all 16 directions.
- 30 Dec (later): SW rescaled to 0.55. At 1.25 (set to match the Tasman Bridge sensors) the rest of the run went to about 3 times the inflow wind over the water - 30+ kn shading at a 10 kn forecast - and 88% of water cells hit the files' 2.5x ceiling, so the water showed one flat colour. The run's flow is wrong at the bridges on SW days (sheltered there, direction 70-120 deg off), so matching them inflated everything else. 0.55 sits between its neighbours (SSW 0.48, WSW 0.62): water median 1.35x, no cells at the ceiling. At the bridges SW now reads low on real SW afternoons.
- 29 Dec evening: light-air check against 8 months of TasPorts readings (nornir-forecast tools/tasports_lightair_check.py, new option point=app: the app's own Hobart forecast point, -42.886, 147.345). The directions added at a flat 0.8 were too fast on real light afternoons: W about 1.5x at the bridges (20 kn shown vs 12.5 measured on 207 hours), WSW and N about 1.2-1.25x, NNE about 1.3x, NNW about right. Each now has its own speed scale, like the older directions: W 0.58, WSW 0.62, N 0.64, NNE 0.62, NNW 0.73 (directions unchanged). Directions held up well for W, N, NNE and NNW (15-21 deg at the bridges); WSW turns too far (model 339 deg, measured about 286 deg); NE is wrong (model about 40 deg at the bridges, measured 336-353 deg on NE-forecast afternoons) - left in for now at the user's call, to come back to.
- ESE_DRAIN: clear night, light ESE, cold-air drainage; third attempt running (two crashed in PALM: an intermittent memory abort while linking the grids, and once after the last time step - run_case.sh now keeps palmrun's temporary folder and rescues the output).

## High seas warnings (21 Dec 2026): Bureau (METAREA 10) and MetService (METAREA 14) ocean gale, storm and hurricane force warnings
- `scripts/highseas_warnings.py` reads the GMDSS warning bulletins from the WMO's WWMIWS site (WOAUnn AMMC for the Bureau, WWNZ40 NZKL for MetService) and turns each area into map shapes: polygons, belts along a line, circles, semicircles, quadrants and sectors round a low, one side of a front, "outside area 1", cut at METAREA 14's western edge. Distances on the sphere. Tested on 220 real warnings from December 2026 (all read except "nil warnings" and one area wholly outside the NZ edge).
- `bom_warnings.py` adds them to `warnings/marine.json` (each with its own shapes, about 2 kB a warning); if WWMIWS can't be read they stay until they run out. Same 15-minute job, no new packages.

## Wind model runs (21 Dec 2026): WNW, WSW and SW added to the Hobart region model
- Land-inflow settings (as the W run) for all three; each added to d50457055327 "Hobart region 100 m (SE Tasmania)" (now N, SE, S, SW, WSW, W, WNW), live for every account.
- WNW (292°): 296 min, about US$16. Tasman Bridge 0.89-0.96 of Storm Bay from 302°, Newtown 0.48, John Garrow 0.59: the closest match so far to measured westerlies (bridges about full strength from 305-320°).
- WSW (248°): 347 min, about US$18.50. Bridges 0.50-0.52 from 236°, Newtown 0.37, John Garrow 0.27.
- SW (225°): 291 min, about US$15.50. Bridges 0.63-0.65 from 202°, Newtown 0.48, John Garrow 0.47.
- Open water about 1.1 / 1.2 / 1.25 of the inflow at 10 / 30 / 50 m in all three; land about 0.43 / 0.57 / 0.63.

## Data jobs (21 Dec 2026): magnetic declination grid
- New `scripts/make_declination.py` and `declination.yml` (free, run by hand about once a year): the World Magnetic Model (WMM 2025, through pygeomag) at sea level every 5 degrees, written to `sea-app/geo/decl.json` (11 kB, tenths of a degree, east positive, for mid-2027). Nornir Sea's measuring tool interpolates it for magnetic bearings; checked: Hobart +15.7 (WMM +15.68), Devonport +14.3, Perth -1.6, Auckland +20.4.

## Data jobs (21 Dec 2026): Bureau marine wind warnings for all of Australia
- `bom_warnings.py` now reads every CAP warning file the Bureau publishes (about 15 files) and keeps every marine wind warning for any marine zone, so all states are covered (NSW IDN20400, Vic IDV20600, Tas IDT20100, SA IDS20201, WA IDW20100, and Qld / NT when they issue one) with no product list to keep. If a file can't be read, its last warnings are kept until it can. `marine.json` is a few kB for all of Australia.
- Zone shapes are split by state in `sea-app/warnings/zones/` (NSW 32 kB, NT 85, QLD 83, SA 47, TAS 70, VIC 23, WA 129) with `index.json` holding each state's box; `zones.json` (Tasmania) is kept for Nornir Sea 1.104.x.

## Data jobs (21 Dec 2026): Bureau marine wind warnings
- New `scripts/bom_warnings.py` and `bom_warnings.yml` (free, every 15 minutes): reads the Bureau of Meteorology's Tasmanian marine wind warning summary (IDT20100, CAP format, anonymous FTP) and writes `sea-app/warnings/marine.json` (strong wind, gale, storm force and hurricane force warnings with their marine zone codes, start and end times, headline and the Bureau's link). It commits only when the warnings change, and then starts the site build so the app gets them within minutes.
- `sea-app/warnings/zones.json` (70 kB): the Bureau's 15 Tasmanian marine zones (IDM00003), simplified, each with a label spot. Rebuilt only on request (run the workflow with "zones").
- Licence: the Bureau's free feeds are for non-commercial use, credited, with each warning linking to the Bureau. Fine for the free beta; the Bureau's Registered User (commercial) licence is needed before paid plans start.
- More states: add their warning summary product to `STATES` in the script.

## Wind model runs (21 Dec 2026): land-inflow westerlies on the new circle
- The user chose the land-inflow W (settled over land, wind aloft about 1.6 x the 10 m wind) as the W direction of the new-circle test model; the sea-inflow W is kept as `results/setas/W_sea`. Measured westerlies (Dennes Point, Cape Bruny, Hobart Airport, kunanyi, Nov-Dec 2026) reach the Derwent from 305-320 deg at about full strength; the plan is for live station towers to pick the best-fitting run later (nornir-forecast TODO.md).
- Running WNW, WSW and SW with the same settings (variant: settle_z0 0.005, inflow_z0 0.005, stg z0 0.005 / bl_depth 1000, upper_range 1.45-1.8), two at a time (vCPU limit 128).

## Wind model runs (20 Dec 2026): westerly test with a land-type inflow
- Checked against 4 months of Derwent sensor readings: in westerlies the new-circle W run (inflow settled over open sea, wind aloft 1.33 x the 10 m wind) is 20-55% too slow in the Derwent compared with the ECMWF 10 m forecast over Storm Bay; the North run matches. Westerly air reaches Hobart after crossing Tasmania, so it is stronger aloft relative to the ground: the readings give about 1.6 x.
- `settle_profile.py`: the settling patch can now use a rougher surface (`settle_z0` in the run settings) so the inflow arrives as wind that has crossed land; the profile below its first level follows that surface.
- `build_region.py`: `upper_range` in the run settings stops a run before the paid machine starts if the settled wind aloft is outside the wanted multiple of the 10 m wind.
- Test: W on the new circle with `settle_z0` 0.005 (aim 1.6 x, stop outside 1.45-1.8). No app change.
- Result (296 min, about US$16): open water got faster (Storm Bay 1.18 of the inflow) but the Derwent relative to Storm Bay did not improve: John Garrow 0.49 (real 0.65, sea inflow 0.49), Newtown 0.51 (real 0.87, was 0.39), Tasman Bridge 0.36-0.37 (real 0.99-1.08, was 0.41-0.44). The model sends westerlies across the hills from the west (276-296 deg at the sensors) where the real river wind mostly comes down the valley from the NNW. Kept as `results/setas/W_land`, not published; the test model keeps the sea-inflow W (`results/setas/W`).

## Data jobs (20 Dec 2026): coastal fill stays out of lakes
- Fix: the lake-free tiles were first published at the same address as the earlier tiles, so devices kept the old copy (waves on most of Tasmania's lakes). Wave tiles now go in a versioned folder (`2026122000b`, set by `SET` in `world_waves.py`, as currents already did; currents moved to `c`), so a remade set always reaches devices; `build_site.sh` and the probe follow `dir`.
- New `scripts/sea_mask.py` and a manual workflow (`sea_mask.yml`, free) build `data/sea_mask_025.npz` (13 kB): which 0.25-degree squares of the world contain any real sea, from the Natural Earth 1:10m ocean (public domain, worldwide). Built once; re-run only if the source changes.
- `world_waves.py` and `world_currents.py` now carry sea values in only to squares that touch the sea, so estuaries and bays keep their values and inland lakes stay blank. Checked on the live run: Lake Pedder (was 2.1 m of Southern Ocean swell) and Great Lake now blank; Storm Bay, the Derwent off Hobart, the Channel, Frederick Henry Bay and the Tamar mouth still filled. The upper Derwent (New Norfolk) is blank in the detail tiles.
- No app change: same speed and download size (world wave tiles 14.0 MB per run, currents 17.7 MB, about as before).

## Data jobs (20 Dec 2026): waves reach the coast
- `world_waves.py`: the wave model's cells are about 20-28 km, so it had no values within about a cell of the coast (inner Storm Bay, the Derwent, the Channel were blank). The nearest sea value (height, direction and period, not reduced) is now carried up to 3 cells in; the app cuts it to the map's water. Lakes within about 3 cells of the sea can pick up sea waves too.

## Windfield (20 Dec 2026): smooth hill shading
- The hill shading's height tiles now stop at zoom 12 (about the data's own ~30 m cells), so zoomed in it blends smoothly instead of drawing each cell as a grey bevelled square (worst along shores). The Mapbox styles' own hill shading (the same squares) is switched off; Windfield's own shading covers the land. Fewer height tiles fetched when zoomed in.

## Wind model runs (20 Dec 2026): land winds from the 100 m layer
- Over land the model's lowest layers are near calm (on the 40 m-tall grid the hills are 40 m steps, and the first layers sit against them): the SE run of 19 Dec had land at 0.05 of the incoming wind at 10 m. The wind maps now take land from the 100 m layer, brought down to 10, 30 and 50 m the way wind slows over rough ground (roughness 0.3 m); water is unchanged. `post_case.py` (land_from_top), used by every new run.
- SE run of 19 Dec rebuilt this way (free GitHub job): land median at 10 / 30 / 50 m now 0.40 / 0.52 / 0.58 of the incoming wind (was 0.05 / 0.24 / 0.37); water unchanged (0.94 / 1.04 / 1.09). The test model d50457055327 republished from it (a new address, so devices fetch the new file).
- `les_aws.yml` action `remap` rebuilds a finished run's maps from its saved output on S3 (no new run; the 1.3 GB download is about US$0.15).

## SE Tasmania wind model (18 Dec 2026) · commit 14f113c
- The wind speed you set for the SE Tasmania model (Windfield and Nornir Sea) is now the wind coming into the model,
  10 m up, instead of the wind on the open Derwent off Sandy Bay. People sail anywhere in the circle, and Sandy Bay is
  sheltered in some directions (in a NW it gets about 68% of the incoming wind), which made everywhere else look much
  stronger than the number set: at 15 kn, open water in the NW model showed about 27 kn typical and up to 35 kn; it now
  shows about 18 kn typical and up to about 23 kn.
- Speed and download size: no change.

## Wind model runs (19 Dec 2026)
- les_aws.yml takes a set-up (variant) like the free tests; with "settle": true it settles the inflow wind on GitHub first (a flat sea patch, about 15 min, free) and builds the run with it (single stage only), so the paid machine only runs the model itself.
- post_case.py makes the maps at the true 10, 30 and 50 m from the model's grid levels ((k - 0.5) x dz: 20, 60 and 100 m on the regional 40 m grid), instead of labelling the first three levels 10, 30 and 50 m.
- First paid run on the 54 km circle: SE, settled sea wind + light inflow turbulence, 9,000 s, single stage (approved by Juri, about US$32). AWS monthly spend limit raised to US$600.

## Data jobs (19 Dec 2026, later)
- world_wind_models.yml (new, four times a day at :15 past 05, 11, 17, 23 UTC): scripts/world_wind_model.py cuts the newest GFS (NOAA AWS, 0.25 degree, by byte range from the .idx files) and GEM global (MSC Datamart, 0.15 degree) runs' 10 m wind and gust into the same tiles as the ECMWF wind: the world at 0.5 degree, the model's own grid around Australia/NZ and the Northwest Passage, every 3 h to 6 days. GFS about 970 files / 28 MB (20 s), GEM about 1,740 files / 38 MB (70 s). Cached as sea-gfs-* / sea-gem-* (not sea-wind-*, so the ECMWF job's tidy-up leaves them alone) and published at /sea/app/wind-gfs/ and /wind-gem/.

## Data jobs (19 Dec 2026)
- world_waves.yml (new, twice a day, 08:20 and 20:20 UTC): scripts/world_waves.py cuts the newest 00/12 UTC ECMWF wave run (open data, 0.25 degree: wave height, mean direction, mean period) into tiles every 3 h to 6 days: the world at 0.5 degree, 0.25 degree around Australia/NZ and the Northwest Passage. About 970 files, 15 MB; takes under a minute.
- world_currents.yml (new, daily at 21:35 UTC): scripts/world_currents.py reads NOAA Global RTOFS's surface archives (AWS open data, 1/12 degree: barotropic + top-layer velocity, turned east/north on the model's curved Arctic grid) every 6 h to 6 days into tiles: the world at 0.5 degree, 0.1 degree around Australia/NZ and the Northwest Passage. About 2,050 files, 21 MB; takes about 6 minutes (25 x 440 MB downloads). Checked against known currents: the East Australian Current runs south at 1-2.5 kn, the Agulhas south-west at about 3.5 kn, the Beaufort Gyre west.
- site.yml / build_site.sh publish the newest sets at /sea/app/waves/ and /sea/app/currents/ beside the wind, and the build log now counts the site's files (5,674 with all three; Cloudflare Pages' free limit is 20,000).
- probe_data.yml: a print-only check of outside data sources (free).

## Windfield (19 Dec 2026) · commit 36a749b
- Creating a Windfield account now needs a tick in "I agree to the Terms and Privacy Policy" (it used to say that creating an account meant agreeing). The agreement and its date are kept with the account, the same as in Nornir Sea.

## Website (19 Dec 2026): privacy policy
- Privacy policy: Resend sends Nornir's sign-up and sign-in emails from its Tokyo, Japan servers.

## Website (19 Dec 2026) · commit b2ff035
- Nornir Sea page reworded for one 100 m wind model across south-east Tasmania: the "50 m" figure is now 100 m with the area it covers, the wind section and FAQ describe the regional model, and the Derwent section is now "Our research · the Derwent study" (its 50 m pictures and numbers are labelled as the study). Home page: "wind modelled over the local hills". Derwent study page: a note that the 50 m model is no longer in the app, and its closing section updated.

## SE Tasmania wind model (19 Dec 2026): smaller circle
- The SE Tasmania 100 m model now covers a 54 km radius circle centred at 43.135°S 147.458°E (it was 68 km round 43.0525°S 147.59°E). Each run's grid is about 36% smaller, so runs cost about a third less. Maria Island, the Mercury Passage and Spring Bay are no longer covered; everything from New Norfolk and Midway Point to Southport, South Bruny and Tasman Island is. Takes effect from the next runs; the published model keeps its old area until then.
- The 50 m box over the Hobart reach (wind saved on its edges in every run, for a later 50 m model there) is removed: the model is 100 m across the whole area. Runs save a little less output. Free shrunken test runs are still centred on the Hobart reach so the Derwent sensors stay inside them.

## Website (17 Dec 2026) · commit 5b3e29b
- Phones: the menu bar at the top of the Nornir Sea page, the Windfield page, the Windfield spot pages and the Derwent
  case study now sits below the phone's clock and battery. The pages draw up under the status bar, and the menu bar
  had no room left for it, so on iPhone it was hidden and blurred behind it. The Products menu and links to sections
  of a page leave the same room. Computers are unchanged.
- Speed and download size: no change.

## Studio prototype 0.10.2 (17 Dec 2026) · commit 694cee5
- Also flattens the last 2 m above sea level in the terrain shading, which left a faint grey streak just off the shore.
- Speed and download size: no change.

## Studio prototype 0.10.1 (17 Dec 2026) · commit 64df0c8
- No more grey squares on the water along the shore. The terrain shading's height data includes the sea floor, which
  it drew as blocky grey patches over the water; heights below sea level are now flattened before shading, so the
  shading only shows on land (and still sits over the wind colours there). As in Nornir Sea 1.15.1.
- Speed: terrain tiles take a few milliseconds more each to prepare. Download size: no change.

## Studio prototype 0.10 (17 Dec 2026) · commit c3ff86e
- The Hobart region model now reads the wind speed you choose as the wind on the open Derwent off Sandy Bay (10 m),
  where the TasPorts-tuned sensors are, instead of the wind entering the model over land at its edge. The map shows
  exactly the chosen speed there and the model's own pattern everywhere else (eg about 1.5x out in Storm Bay in a WNW,
  as the Bureau's island stations show). Only models given an anchor change; every other Windfield model is as before.
- Nornir Sea 1.57.0: the same for the Hobart region model there.
- Speed: about 0.05 s extra when a direction first opens. Download size: no change.

## Studio prototype 0.9 (16 Dec 2026) · commit 7b55eed
- New starting prices for a 6 × 6 km area: A$8 at 200 m, A$12 at 100 m, A$18 at 50 m (each extra direction A$3 / A$5 /
  A$8). Larger areas still get cheaper per km², but never below about 3 times their estimated running cost per direction,
  so large models can't be sold at a loss. Pricing page updated.
- The upwind stretch (taking in hills upwind) reaches up to 20 km for areas up to 20 km long, then less, down to 10 km for
  areas 40 km or longer: a big area already holds most of the hills that shape its wind. Big runs are about 10–15% quicker.
- Speed: the app is unchanged in speed. Download size: no change.

## Studio prototype 0.8.1 (16 Dec 2026) · commit 22fdbff
- Every detail level now starts at 6 × 6 km (was 3 km at 100 m and 1.5 km at 50 m), so the pricing starts from the same
  area: from A$9 at 200 m, A$18 at 100 m, A$53 at 50 m. Smaller boxes can't be ordered; the server checks the same.
- Speed: no change. Download size: no change.

## Studio prototype 0.8 (16 Dec 2026) · commit 882bb8a
- Each level of detail now has a smallest area, so a model always has enough cells to show something useful:
  6 × 6 km at 200 m, 3 × 3 km at 100 m, 1.5 × 1.5 km at 50 m. A smaller box shows a message suggesting finer detail
  or a bigger box, and can't be ordered. The server checks the same limits.
- Before each run, the model now scans up to 20 km upwind in that direction and stretches itself upwind to take in any
  hills that shape the wind over the area (same grid, same price). If it can't reach far enough, the model's notes say so.
- Pricing page: prices now shown for the smallest area at each detail: from A$9 (200 m), A$10 (100 m), A$15 (50 m).
- Speed: the app is unchanged in speed. Runs with big hills upwind take longer (a 3 km Derwent box in a NW wind: about
  1.7 h instead of 0.5 h). Download size: no change.

## Payments: card payments fixed (16 Dec 2026)
- Pressing Pay failed with "payment service 500" before reaching Stripe. The payment server now works with Supabase's newer secret key (sb_secret_…) as well as the older service_role key.
- If anything else goes wrong, the page now shows the real reason instead of a bare error number.
- Speed and download size: no change (server-side only; the app itself is unchanged).

## Website: clearer Windfield numbers (14 Dec 2026)
- The four numbers under the Windfield headline now read "How detailed", "What size area", "How accurate" and "Where".
- "How quick" (minutes to 4 hours) is gone. In its place: our best-tuned model came within about 10% of the local wind stations.
- Speed: no change.

## Website: shorter Windfield headline (14 Dec 2026)
- The Windfield headline is now "Detailed wind models, anywhere on Earth."
- The text under it now opens with "See the wind your forecast can't." in place of the line about 9 km forecast squares.
- The browser tab title and link preview title match the new headline.
- Speed: no change.

# Changelog

What changed, in plain English, newest first. Each version lists its git commit (tagged `models-vX.Y` where tags exist).
A new model set (cases added or replaced) raises the minor number; a fix to the set-up raises the patch.

## Website: Windfield headline (14 Dec 2026)
- The Windfield page's headline is now "Large Eddy Simulation wind models, anywhere on Earth." in place of "See the wind
  your forecast can't." (the small line above it, which said the same, is gone).

## Website: Windfield for everyone (14 Dec 2026)
- **The Windfield page no longer pitches to sailors**, except in "Who it's for". It's now about Large Eddy Simulation
  for anyone, anywhere: the hero says so, the example is "one valley, four winds" instead of a river and racing
  breezes, the price tiers speak of valleys, towns, farms, sites and venues, the hero button reads "See sample models",
  and the footer no longer advertises Nornir Sea. The Products menu still lists Nornir Sea.
- Speed: no change.
## Website: the Derwent case study on the Nornir Sea page (14 Dec 2026)
- **A short case study is now the first section after the headline on getnornir.com/sea**: "One forecast. 5 to 20 knots
  on the water." It shows the forecast grid next to the tuned 50 m model, four key numbers (5–20 kn spread, ~10% against
  the stations, 11 tuned directions, ~30 test runs) and a side-by-side table of a typical sailing app against a Nornir
  tuned venue. On phones the table becomes one card per row. It links to the full case study. The menu gets a "Case study" link.
- **The case study page now has the same header as the Nornir Sea page** (logo, menu links, Products menu and Open
  Nornir Sea button) and the same page width.
- **Nornir Sea is just "the app" on the website**: the lines about opening it in a phone's browser and adding it to the
  home screen, and the "Do I need to install anything?" question, are gone.
- Speed: no change. Download size: the comparison picture (about 0.2 MB) loads when you scroll to it.

## Website: global voice and the Derwent case study (14 Dec 2026)
- **The main pages speak to sailors anywhere.** The Nornir Sea and Windfield pages no longer lean on the Derwent, Storm
  Bay, CSIRO or the Sydney to Hobart. The local pictures and numbers are now "one of Nornir's tuned venues", each with a
  link to the case study.
- **New case study at /case-studies/derwent/**: the venue, every input (LiDAR, buildings, trees, the Tasman Bridge,
  model layout), the tuning (layered air, Earth's rotation, the sea breeze, about 30 test runs), results for four winds,
  and how the model reaches the boat in Nornir Sea. It's linked from the Nornir Sea page (new Case study section and
  menu link) and from Windfield, and it's in the sitemap. Full data credits now live there.
- Speed: no change.

## Website: Products menu, Nornir Sea in beta (14 Dec 2026)
- **The Nornir Sea page speaks to all sailors**, not just racers: built by sailors, for sailors, for anyone who needs
  detailed wind and tide for performance, safety or planning. It now names the weather models (ECMWF and GFS).
- **"Free for 30 days" is gone from the website.** In its place: Nornir Sea is in beta, accounts are free, and sailors are
  invited to help build the most accurate and powerful sailing app on the market. This changes the Nornir Sea page (new
  Beta section in place of Plans, plus a "Is it free?" question), the home page box, button and tag, the Products menu
  tag and the Windfield footer.
- **Beta accounts keep Nornir Sea with no end date** (Juri's call, 14 Dec), instead of a 30-day trial. New account plan
  'beta' (`supabase/beta_access.sql`, to run once in Supabase; `schema.sql` updated to match). Nornir Sea 1.56.1 (the copy
  in sea-app/) treats 'beta' as never ending and its sign-up, locked-venue and plan texts say "in beta, accounts are free".
  The draft terms of use say the same. **The same app change still has to go into NornirSea/nornir-forecast**, or the
  next release copied across will bring the 30-day text back.
- Speed: no change. Download size: Nornir Sea's packs download once more on each phone because the version changed.
- **A Products menu on the Windfield and Nornir Sea pages**, next to the other menu links, listing Nornir Sea,
  Windfield and Expedition (coming in 2027), with the page you're on highlighted and a link back to the Nornir home.
  On phones it opens full width under the top bar. On the smallest phones Windfield's top button reads "Open" to make room.
- Speed: no change. Download size: about 3 KB more per page.

## Website polish (14 Dec 2026)
- **Search engines can find Windfield.** The Windfield page on getnornir.com no longer tells search engines to stay
  away (the github.io copy, the app and the spot pages still do). The site now has a robots.txt and a sitemap.
- **No more "Made in Tasmania"** in the footers or the home page's link preview.
- **Better link previews for the home page.** Full image address, page address, size and a large-card preview for
  Facebook, iMessage and X.
- **The home page sells the free month.** A wind-map picture behind the headline, a "Start your free 30 days" button
  and a "Start now" link in the Sydney to Hobart box, all going to Nornir Sea.
- **Windfield links back to the family.** "Nornir Sea" in the menu, and a footer line linking to Nornir and Nornir Sea.
- **Nornir Sea gets its own page at getnornir.com/sea/**, in the same style as Windfield: tuned wind, tides, the
  on-the-water tools, the free account and free 30 days, and FAQs. The app itself moves to /sea/app/. Sign-in emails,
  test logins (?as=) and old links that land on /sea/ are passed on to the app, and phones that had the app open at
  /sea/ drop its old offline copy on their next visit. The home page's "Start your free 30 days" goes straight to the app.
- **A proper "page not found" page** with links to home, Nornir Sea and Windfield.
- Speed: no change. Download size: the home page now loads Windfield's 150 KB hero picture.

## Studio prototype 0.7.2 (16 Dec 2026) · commit 693d1c6
- Regional models (shown as a circle, like the Hobart region) no longer have the orange outline: the edge of the wind map
  shows the area, and a line across the water was confusing when sailing. Ordinary models keep their box outline.
- Speed: no change. Download size: no change.

## Studio prototype 0.7.1 (16 Dec 2026) · commit ab850e0
- 200 m models start cheaper: minimum A$5 for the first direction (was A$10) and A$3 for each extra (was A$5), so the
  overview grid is always the cheapest. A 3 × 3 km area is now A$5 / A$26 for 8 directions at 200 m, A$10 / A$45 at 100 m,
  A$27 / A$104 at 50 m.
- Speed: no change. Download size: no change.

## Studio prototype 0.7 (16 Dec 2026) · commit 25478c8
- **Move the area by dragging it.** Once an area is drawn, press inside the box and drag to move it (mouse, or one finger on
  a phone; two fingers still move and zoom the map). The box keeps its size in km wherever it goes, so the price stays the
  same. The corner dots still resize it, and dragging outside the box still moves the map. Same on phones, tablets and
  computers.
- Speed: no change. Download size: about 0.001 MB more.

## Studio prototype 0.6 (16 Dec 2026) · commit b10ee92
- **New prices, by the area drawn and the detail chosen.** The first wind direction is priced from the area in bands that
  get cheaper per km² as the area grows (A$1.00/km² for the first 10 km², then A$0.30, A$0.10, A$0.03, A$0.01, A$0.005),
  times 0.5 for 200 m detail, 1 for 100 m and 3 for 50 m, with a minimum of A$10 (A$15 at 50 m). Each extra direction is
  60% off (minimum A$5), including directions added later to a model you already own (checked at checkout: same owner,
  same area). Examples at 100 m: 3 × 3 km A$10 (8 directions A$45); 12 × 12 km A$31 (A$115); 60 × 60 km A$87 (A$332).
- **Size limits per detail**, for runs on AWS: 200 m up to 100 km a side, 100 m up to 60 km, 50 m up to 15 km. Too large
  for the chosen detail says which detail fits; past 100 km there's a "Contact us" link for a quote.
- The price panel shows the area, the first direction and the 60%-off extras; the compute-hours column is gone.
- Speed: no change. Download size: about 0.001 MB more.

## Studio prototype 0.5.1 (14 Dec 2026) · commit 4e94e94
- **Regional models show as a circle.** A regional model (like the Hobart region) is now drawn as the round area that
  every wind direction covers, with a round outline, so switching between directions keeps the same shape with no
  corners sticking out. "Fit to the model" fits the circle. Ordinary Windfield models are unchanged.
- The Hobart region NW run is in Windfield as "Hobart region 100 m (SE Tasmania)".
- Speed: no change. Download size: about 0.0005 MB more for the app; the Hobart region model itself is about 7 MB to
  download.

## Studio prototype 0.5 (13 Dec 2026) · commit decc1ee
- **A PDF report for every finished model.** Made automatically when the model finishes and saved with it. It covers:
  - a cover map;
  - an at-a-glance page (for three or more directions, a wind rose and the places windy or sheltered in most directions);
  - how to use the numbers with a forecast;
  - one map page per direction, with findings in plain English (whole area, water and land, strongest and most
    sheltered places, direction shifts);
  - all directions side by side;
  - how the model was made, the compute used, its limits and the model's own notes.
  It works for one direction or many, and is written for any use, not only sailing. Place names come from OpenStreetMap.
- **Report button under My models**, to download the report at any time.
- **"Your model is ready" email** to the account, with the report attached and an *Open in Windfield* button
  (`/studio/app/?model=<id>` opens that model). Each order is emailed once; a run that fails sends a short apology
  instead. Built and switched off until the email settings are added (see REPORTS_SETUP.md).
- Speed: no change. Download size: about 0.001 MB more for the app. The report is only downloaded when you press
  Report (typically 1–8 MB).

## Studio prototype 0.4 (10 Dec 2026) · commit 16219a7
- **Card payments for one-off Windfield models (Stripe), built and switched off.** With pay mode on (`/studio/app/?pay`), a signed-in customer presses *Pay A$N and run model* (or *Pay A$N* to add a direction), pays on Stripe's own card page, and the run starts once Stripe confirms payment. The server works out the price itself, so it can't be changed in the browser; if the amount paid doesn't match, the order is held for checking. Nothing changes for anyone until the Stripe and Supabase keys are added (see PAYMENTS_SETUP.md); until then the page says payments aren't set up yet. Prices are still placeholders.
- No change to app speed; download size up by about 0.005 MB.

## Studio prototype 0.3 (5 Dec 2026) · commit 65d14d0
- **Run starts the model straight from the page.** Connect GitHub once per device with a fine-grained access token that can only start runs in nornir-les (Actions: read and write); it is kept in that browser only. Without a token, Run still falls back to the pre-filled GitHub issue.
- **Live progress under My models:** each run shows how many directions are done and what it is doing (reading terrain, running the model, making maps, publishing), with recent failures in red and a link to the details. The list refreshes every 30 seconds, and finished models appear by themselves a few minutes after publishing.
- **Tighter time limit so runs can't hit GitHub's 6-hour cap:** each direction must be estimated at 3 hours or less (was 4), and the run re-checks with the real terrain before starting; if it would be too slow it drops to a coarser grid, or stops before using any model time.
- No change to app speed or download size.

### 0.28.1 (9 Dec 2026) · commit 57b7e8e
- Fix: wind above 30 kn is deep wine-red, darkening to near black, in the app, landing page, spot pages and pictures. In 0.28 it leaned purple, which could be mistaken for calm. Speed and size: no change.

### 0.28 (9 Dec 2026) · commit de2a4f2
- **Nornir's own wind colours** in the app, on the landing page, on the spot pages and in the gallery pictures (re-made from the Hobart reach model). Each colour still means the same wind sailors are used to (violet calm, blue 5 kn, green 10, yellow 15, orange 20, red 25), in our own shades, with magenta to plum above 30 kn.
- **Colour-blind friendly colours** in Map style and layers: dark blue through light blue and pale yellow to orange and dark red, with no red-green step. Remembered on the device.
- Speed and size: no change worth noting (the pictures are about the same size as before).

### 0.27 (9 Dec 2026) · commit ab78462
- **No info strip on the map under My models** (the "Tap the map to read the wind there" box in the bottom left). Tapping the map still shows the wind in a pop-up. While drawing a new area the strip stays, because it shows the box size and the next step.
- The map credits (the ⓘ) stay: Mapbox and OpenStreetMap require them on the map.
- Speed: no change. Size: no change worth noting.

### 0.26.1 (9 Dec 2026) · commit dfba3ed
- **Fix: contours could freeze the page.** 0.26's background-thread drawing of contour lines froze Chrome on an older Intel iMac, so contours are drawn on the page again. Lines stay every 50 m with every 100 m darker, and all-sea tiles are skipped. Speed as in 0.25; size −0.002 MB.

### 0.26 (9 Dec 2026) · commit 6b46aa9
- **Contour lines every 50 m, with every 100 m darker** (was every 250 m darker), the same as in Nornir Sea.
- **Contours no longer slow the map.** Each contour tile is traced and drawn in a background thread, so panning and zooming stay smooth, and tiles that are all sea are skipped. In testing, a screenful of contour tiles finished about three times faster. Browsers without background drawing fall back to the old way.
- No change to download size worth noting (+0.002 MB).

### 0.25 (7 Dec 2026) · commit a3d9326
Nornir accounts (first step):
- **Sign in and create an account** from the new button at the top of the panel (on phones: the ☰ menu). Email and password, or a sign-in link by email; "Forgot your password?" emails a link to choose a new one. New accounts confirm their email address first. One account will work across all Nornir apps.
- **Ordering needs an account.** Anyone can still draw an area, pick directions and see the price; the button then says "Sign in to order", and your area and choices stay put while you sign in. Each order (and each direction added later) is saved to your account before the run starts.
- **My models shows only your own models** and your own runs in progress. Signed out, it asks you to sign in. (Connected to GitHub as the owner, you still see everything.)
- Accounts live in a Supabase project in Sydney. Its rules let a signed-in person read and add only their own orders; signed-out visitors can't read anything. The page uses only the public "publishable" key; no secret key is in the code. The database setup is in supabase/schema.sql.
- Model runs record which account order made them, so a finished model lands under the right person's My models.
- Not yet: the model files and the list of finished models are still published on the public site, and runs are still started through GitHub; those move to the private side with payments. Sign-in emails come from Supabase's built-in sender (a few emails an hour) until our own email service is connected.
- Speed: no noticeable change (one small request to load your orders when signed in). Download size: about +0.02 MB (a 0.008 MB shared sign-in file and the account screens).

### 0.24.1 (7 Dec 2026) · commit f790a5d
Windfield app fix:
- When an area is too big for the chosen resolution in some wind directions (typically the diagonal ones at 50 m, where the model runs at an angle and needs more room), those directions used to get no outline on the map without saying why. They now get a red outline on the map, their wedge on the compass turns red, and a note under the compass names them and says what to do (choose the next coarser resolution, or draw a smaller area). Desktop and phone.
- Speed: no change. Download size: under 0.002 MB more.

### 0.24 (7 Dec 2026) · commit 72de95d
Landing page:
- **Hero:** now the Hobart south-easterly model, turned so the wind blows across the page with the open river on the right, where the long wind streaks and the calm eddies behind the points show clearly. Place names are gone. Height lines (every 100 m, heavier every 500 m) show the hills the wind bends around, and the moving streaks leave longer trails.
- **Stats strip:** each box now has a plain heading (How fine, How big, How quick, Where) and a sentence a first-time visitor can follow, for example "a wind reading every 50 metres … a normal forecast gives one reading every 9 km".
- **"Same wind. Very different picture":** both pictures now have height lines, and the line across the middle of the forecast-grid picture is gone.
- **Four steps:** step 2 is now a 16-direction compass with three directions lit up and wind streaming past; step 3 shows the same patch of water from the real model at 200 m, 100 m and 50 m, so you can see the detail sharpen.
- Speed: the hero picture is about twice as big, so on a slow connection it takes a moment longer to appear (the page still shows straight away); the streaks use the same effort as before. Download size: about +0.15 MB (hero +0.1 MB, comparison picture +0.03 MB, page +0.02 MB).

### 0.23 (7 Dec 2026) · sample spot pages
- **Free sample wind maps, one page per spot** at studio/spots/: Wellington Harbour, Queenstown, Hobart and the Derwent, Bright, Stanwell Park, Lyttelton and the Port Hills, the Whitsundays, Sydney Harbour, Auckland's Waitematā and Oakura/Taranaki, plus an index page. Each page has the spot's terrain story, what to look for in each main wind direction, and a live map of the spot's model (direction, forecast wind and height, tap to read the wind). It opens on a featured direction picked to show the terrain at work.
- The pages find their models in the Studio results by themselves (an order named "Sample spot (<slug>)", or listed in studio/spots/spots.json), so a finished run appears without rebuilding. Until then a page says the model is coming. `python scripts/spot_pages.py` rebuilds the pages from spots.json; `--orders` prints the Studio order for each spot.
- The landing page's menu links to the spots. The pages are noindex like the landing page for now (one switch in the script).
- No change to the app. Download size: about 0.03 MB per spot page plus the map library the app already uses.

### 0.23 (7 Dec 2026) · commit 959ad41
Mapbox maps locked in:
- The map menu now has three maps, all Mapbox: **Light, Dark and Satellite**. The old OpenFreeMap maps (Light, Streets, Dark) and the Esri satellite picture are gone, along with the "Mapbox (trial)" row.
- A map picked in an earlier version carries over to the nearest one (old Light or Streets → Light, Mapbox Dark → Dark, Mapbox Satellite → Satellite).
- The spot pages (Hobart, Sydney, Wellington and the rest) now use the Mapbox Dark map too, with the Mapbox logo, and nothing loads from OpenFreeMap any more.
- Map credits on the landing page and spot pages now read "© Mapbox, © OpenStreetMap contributors".
- The Mapbox settings live in one small shared file (mapbox.js) that the app and the spot pages both use; the publish workflow puts the token into that file.
- Speed: a little quicker to open with a saved Mapbox choice (no old map is loaded first and then swapped out). Download size: about 0.005 MB less in the app page, plus a 0.003 MB shared file; map tiles now all come from Mapbox (counted against the Mapbox free allowance).

### 0.22 (7 Dec 2026) · commit 2bdbe10
Landing page, from the outside review (bugs, wording and small upgrades):
- **Bugs:** the "plain English" section now switches between one and two columns on its own when a tablet is rotated or a window resized; the step numbers 1–4 show as orange circles on each picture (they were hidden behind it); the stats strip fits small phones; no double arrow in the FAQ on older iPhones; the hero and the next section both use 15 kn, and the hero caption says "Model" instead of "Live"; the page and the example gallery show even if the page script fails (the gallery is now plain HTML); phones get a ☰ menu to jump to Why, How it works, Examples, Pricing or FAQ.
- **Wording:** the PROTOTYPE badges and "free while we test" are gone; the last "Studio" mentions now say Windfield; times read the same everywhere (minutes to about 4 hours, depending on size and detail); six heights instead of three.
- **Pricing:** each tier now says how big an area it takes, "from" a starting price and a like-for-like example (a 15 km area: about A$14 at 200 m, A$24 at 100 m; a 5 km area: about A$32 at 50 m), with a worked example (Hobart reach, four directions at 100 m: about A$96). Prices come from the app's own price formula. Each tier has a "Start a … m model" button that opens the app with that resolution already picked.
- **Small upgrades:** a Windfield icon in the browser tab (page and app); share previews, so a link pasted into WhatsApp, Facebook or a newsletter shows a picture and headline; the hero picture shows at once instead of a dark box; fonts start loading sooner; half as many moving streaks on phones (hero and comparison) to save battery; a clearer coastline on the hero map, with place names where they don't clash with the text; a colour key (wind, knots) above the gallery.
- Speed: the first screen appears sooner; lighter animation on phones. Download size: about +0.15 MB (share picture; only fetched by link previews, not by visitors) and +0.003 MB of page.

### 0.21 (6 Dec 2026) · commit 05f9ab8
Fixes from an outside review of 0.20.3 (the GitHub-issue ordering point is left for the commercial checkout):
- **Unique names for unnamed orders**, eg "Area 6 Dec 23:03 · 42.89°S 147.34°E", and a failed run is only hidden by a later success of the very same order, so a failure can't vanish behind another area with the same name.
- **Map library integrity check:** the MapLibre script and styles from the CDN now carry integrity hashes, so the browser refuses them if they were ever tampered with.
- **Wind rose works by keyboard and screen reader:** each wedge is a labelled tick box ("Wind from NNE, 22.5 degrees"); Tab to the rose, arrow keys move round it, Space or Enter ticks.
- **Easier reading:** the see-through panels are a little less see-through, so grey text stays readable over light maps.
- **Phones:** the closed ☰ menu no longer leaves a grey shadow down the left edge; the open settings panel stops below the map buttons so the layers button stays usable.
- **Bearings:** only plain numbers are accepted (no "0x10" or "1e2"), and a typed bearing within a degree of one already picked (eg 22 with NNE) counts as the same, so it isn't charged twice for one run.
- **Pay button closer:** "Before you run it" notes start folded (tap to read), so Pay sits much higher.
- **After you run an order** the New model form clears, so the same order can't be sent twice by mistake, and starting a new drawing clears old messages.
- **Accessibility:** the page has main / region landmarks.
- **Contours:** a broken terrain tile now just leaves that tile without lines instead of causing an error.
- **Battery:** flow lines run at 30 frames a second on phones (same speed on screen); they already stopped when the page is hidden.
- Speed: slightly lighter on phones. Download size unchanged (about 0.003 MB added).

### 0.20.3 (6 Dec 2026) · commit 9e81630
- **Fix: wind arrows jumped about and vanished while panning and zooming.** They were placed on a fixed screen grid, so each arrow read a different patch of model as the map moved, and dropped out over calm patches. Arrows are now pinned to the model's own grid: they stay exactly in place as you pan, and zooming in only adds arrows between the existing ones (checked: every arrow kept its spot and direction after a pan and after zooming in). Each arrow shows the average of its cell and the eight around it, so they're steadier; "over water only" now uses the arrow's surroundings.
- Speed: about the same (only the part of the model on screen is worked out). No change to download size.

### 0.20.2 (6 Dec 2026) · commit aafc02a
- **Fix: Add for an exact bearing could miss on phones.** Tapping Add closed the keyboard first, which moved the panel, so the tap could land beside the button and nothing was added. The keyboard now stays up while you press Add (and Pay … and add), so the button doesn't move.
- The bearing boxes also accept a comma as the decimal point (phones set to European formats sent nothing before), and Add now always says what happened: "Added 231°; it's in the price under step 4", "already picked", "up to 8 directions" or "type a bearing from 0 to 359".
- No change to speed or download size.

### 0.20.1 (6 Dec 2026) · commit 39fc194
- The "Wind from" slider is gone from the wind controls; pick a direction with its chip on the model, just above. (The in-between estimate it offered is kept in the code for later.)
- "Forecast wind · at 10 m, open" now just says **Wind speed**.
- No change to speed or download size.

### 0.20 (6 Dec 2026) · commit 2b4cf44
- **Six wind heights instead of three.** New models save the first six layers of air above the ground or water: 20, 60, 100, 140, 180 and 220 m on 100 m and 200 m models, and 10, 30, 50, 70, 90 and 110 m on 50 m models. Under the wind controls the heights now sit in two rows of three. Models made before this keep their three heights.
- **Fix: finished models could lose their results** if a rename or delete was started while the model was being saved: GitHub keeps only one waiting job in a queue and cancelled the older one. The save, rename and delete jobs no longer share a queue; they already retry if two save at once.
- Run time is essentially unchanged (the model already works out every layer; only more are saved). Each new model file is about twice the size (roughly 0.15 MB more per height per direction for a typical area), so a new model takes a little longer to open. Page download unchanged.

### 0.19.3 (6 Dec 2026) · commit c1f4088
- **Phones: confirm the area before moving on.** After you draw a box, a green "Use this area" button appears just under it and the hint says you can drag the corners to adjust. The New model panel only comes back (at step 2) when you tap it; opening New model yourself works too.
- No change to speed or download size.

### 0.19.2 (6 Dec 2026) · commit cf59a5c
- **Redraw clears the old box.** Pressing Redraw area removes the old box and its corner dots straight away. If you cancel the drawing instead of finishing it, the old box comes back.
- **Tick properly centred.** The hidden step number was still taking up room and pushing the tick about 3 px low; the tick is now placed over the exact middle of the circle (checked to within half a pixel).
- **Contours every 50 m.** Contour lines are now every 50 m at every zoom, with every 250 m heavier, and show from zoom 10 in (about a 40 km wide view), which means fewer lines to draw and quicker maps.
- Speed: contour drawing is lighter (fewer lines, none when zoomed far out). Download size unchanged.

### 0.19.1 (6 Dec 2026) · commit cf1200c
- **Phones: the New model panel comes back after drawing.** Finishing the box now slides the panel back up, scrolled to step 2 (wind directions), so there's no need to tap New model again. Cancelling a drawing still leaves the map clear.
- The tick in the green step circles is now drawn as a shape rather than a text character, so it sits dead centre on every phone and computer.
- No change to speed or download size.

### 0.19 (6 Dec 2026) · commit 7768a96
- **Contour lines.** A new "Contour lines" switch in the map style box, and a matching **Contours** button under the wind controls (they stay in step; the choice is remembered on this device). Lines are traced in the browser from the same terrain data as the shading: every 200 m when zoomed out, closing in to every 10 m when zoomed right in, with every fifth line heavier. Brown on light maps, pale on dark and satellite maps; land only (the sea keeps its black coastline). They sit under roads and labels and over the wind colours.
- **Add direction shows the price as you type.** The bearing box under a model now updates the price, resolution and run time with each keystroke, and the button reads "Pay A$… and add" once the bearing is valid (it says if the model already has it or the area is too big).
- **Add direction folds away.** Pressing "Add direction" again (as well as Cancel) closes the bearing box.
- Speed: contour lines take a moment to draw for each new map tile while switched on; nothing changes while they're off. Download size unchanged (about 0.004 MB added); with contours on, no extra map data is downloaded (they reuse the terrain tiles).

### 0.18 (6 Dec 2026) · commit eb1f68a
- **Fold away the wind controls.** The controls under a model now have a "Wind controls" header; tap it to fold them down to one line (the arrow turns) and again to open them. Folded, the line still shows what's on the map, eg "338° · 15 kn · 60 m" (with "est." for an in-between wind). Folded or open is remembered on this device.
- No change to speed or download size.

### 0.17.3 (6 Dec 2026) · commit 4acf831
- The wind controls' orange outline now lines up with the selected model's outline (same width and corners).
- The "+ °" chip under a model now reads **Add direction** (in orange) and opens the exact-bearing box.
- Wind controls are more compact: smaller numbers, tighter spacing and slimmer buttons, so more of the list fits on screen.
- No change to speed or download size.

### 0.17.2 (6 Dec 2026) · commit 588f7ea
- **Wind controls open under the model you pick.** In My models the controls (wind from, forecast wind, height, flow/arrows/shade, opacity) now appear right below the selected model, joined to it with an orange edge, instead of at the bottom of the list. They follow the model when you reorder the list. Same on phones and computers.
- No change to speed or download size.

### 0.17.1 (6 Dec 2026) · commit 9114dff
- **Typing on a phone keeps the box in view.** When the keyboard opens, the settings panel now sits just above it, shrinks to the space left and scrolls the box you're typing in to the middle; the New model / My models buttons hide until the keyboard closes. Applies to the exact-bearing boxes and any other text box in the panel.
- The exact-bearing boxes now show "0.00" as the example and accept decimals; bearings are rounded to the nearest whole degree (231.6 becomes 232).
- No change to speed or download size.

### 0.17 (6 Dec 2026) · commit f64f8be
- **New wind-direction picker.** Step 2 is now a compass rose of 16 wedges: tap a wedge for the wind to blow from there; it fills orange with an arrow pointing into the middle. The middle counts the directions picked.
- **Exact bearings.** Type any bearing (eg 231°) under the rose and press Add. It shows as a blue spoke on the rose and a chip you can remove, and runs and is priced like any other direction. A bearing that falls on a compass point (eg 225°) just picks that point.
- **Add an exact bearing to a model you have:** the "+ °" chip under each model asks for a bearing, then shows the price and "Pay … and add". Exact bearings you own show as blue-edged chips (eg "231°").
- **See any wind in between.** My models has a new "Wind from" slider. Slide to a direction you have and it shows that model; slide between two of your directions (up to 90° apart) and it shows an estimate mixed from the two nearest models, clearly marked "Estimated" with how much of each, also in the tap popup ("231° est."). Too far from any pair, it shows the nearest model and suggests adding a closer direction.
- Model list: the buttons sit on their own line so long names aren't squeezed. No change to download size (about 0.01 MB added); working out an in-between wind takes a fraction of a second.

### 0.16 (6 Dec 2026) · commit 5d12b72
- **No name box before paying.** Review and pay no longer asks for a name; new models are called "Area <date>" and can be renamed under My models.
- **Delete a model.** Each model in My models has a Delete button. It asks first, in red, that this removes the model and all its maps on every device and can't be undone; "Delete forever" then removes it (with GitHub connected a small job deletes it for good in a few minutes).
- **Order your models.** ▲ and ▼ move a model up or down the list, so favourites can sit at the top. The order is kept on this device; new models appear at the top.
- **Add wind directions to a model you already have.** All 16 directions now show under each model: the ones you have are bright, the others are faded. Tap a faded one to see what adding it would cost (same area and resolution, run time and price) and "Pay … and add". The new direction runs on its own and joins the same model when it finishes, with no need to redraw the area. If the area is too big for that direction at the model's resolution, it offers the next coarser one.
- Behind the scenes: an order can now name a model to add to (the area is taken from that model), publishing merges the new direction into it and keeps its name and place, and a new "Studio delete" workflow removes a model. No change to speed or download size (about 0.006 MB added).

### 0.15 (6 Dec 2026) · commit 269c69b
- **Computer view: full-window map.** On computers and iPad landscape the map now fills the whole window and runs under the control panel on the left. The panel's cards and the New model / My models tabs are see-through with a soft blur, so the map shows behind them. The map centres areas and models in the visible part to the right of the panel, and the hint strip and drawing banner move clear of it.
- **Landing page matches the app:** "How it works" is now the same four steps (Select your area, Select wind directions, Choose model resolution, Review, pay and get your windfield), and the remaining "Studio" mentions now say Windfield.
- No change to speed or download size.

### 0.14 (6 Dec 2026) · commit 707d060
- **New model is now four numbered steps.** 1 Select area (the Draw area button is now orange so it stands out), 2 Select wind directions, 3 Model resolution (200 m regional, 100 m standard, 50 m fine; was "Grid"), 4 Review and pay. Each number turns into a green tick when that step is done.
- **Step 4 is clearly the payment step:** the price table, "Total to pay", the model name, the "Before you run it" notes, the "I understand" switch and a "Pay A$… and run model" button, all in one card with an orange edge. The prototype still charges nothing and says so beside the total.
- The GitHub card is now labelled "Prototype: GitHub". No change to speed or download size.

### 0.13.1 (6 Dec 2026) · commit c14ca7d
- **Tapping the map closes open menus.** A tap or drag anywhere on the map now closes the map style box and, on phones, the slide-up settings panel. Taps inside a menu still work as normal; the ☰ menu already closed when you tap beside it.
- No change to speed or download size.

### 0.13 (6 Dec 2026) · commit 8cb09d8
- **Name shortened to Windfield** (page title, heading, menu, landing page and its "Open Windfield" button). The web address stays …/studio/.
- **See-through map buttons.** The zoom, fit, layers and ☰ buttons and the map style box are now partly transparent with a soft blur, so the map shows through behind them.
- **Phone layout: full-screen map.** On phones (and iPad portrait) the map now fills the whole screen. New model and My models sit as two buttons along the bottom; tap one and its settings slide up over the map in a see-through panel you can scroll. Tap the same button again, tap the handle at the top or swipe it down to close. Drawing an area closes the panel so the map is free (tap the orange hint at the top to cancel drawing), and picking a model closes it so you can see the result. The wind readout strip moves up above the colour key so they no longer overlap.
- Desktop and iPad landscape keep the side panel. No change to speed or download size (about 0.003 MB added).

### 0.12.1 (6 Dec 2026) · commit cb9338f
- **Fix: the Mapbox maps didn't appear.** Mapbox style files carry extra fields (owner, dates, draft flags) that the map library's checker doesn't recognise, so it refused the whole map and kept the old one. Those fields are now removed before the map is drawn. A saved Mapbox choice also loads correctly when the page opens.
- The small "mapbox" credit now sits at the bottom right, above the map credits, instead of covering the hint strip.
- No change to speed or download size.

### 0.12 (6 Dec 2026) · commit 97d5420
- **Mapbox maps on trial.** The map style menu has a new "Mapbox (trial)" row with Light, Dark and Satellite, made in Mapbox Studio on the Nornir account. Light is based on Mapbox Outdoors, so it has its own hill shading, contour lines and sea depths; Dark and Satellite use our terrain shading as before. Anything published in Mapbox Studio shows up here the next time the map loads. The Mapbox token is kept out of the code: the publish step puts it in from the repository variable MAPBOX_TOKEN (until that is set, the Mapbox row is hidden). The existing OpenFreeMap and Esri maps stay for comparison. A small "mapbox" credit shows while a Mapbox map is on.
- Mapbox's free allowance covers testing (email alerts are set below it). No change to page speed; download size unchanged (about 0.003 MB added); Mapbox map tiles are about the same size as the current ones.

### 0.11 (6 Dec 2026) · commit 6ddfc43
- **Corner handles on the area box.** Once an area is drawn, each corner has a white dot with a blue ring. Drag any dot with a finger or the mouse to resize the box; the opposite corner stays put. The size shows at the bottom of the map as you drag, and the blue model outlines, time and price update live. Use Redraw area only when you want a completely new box. The dots hide while redrawing and on My models.
- No change to speed or download size (about 0.002 MB added).

### 0.10.1 (6 Dec 2026) · commit c026c80
- **Drawing the area on a phone no longer scrolls the page.** Switching off map dragging for drawing had let the browser treat a one-finger drag over the map as a page scroll, so the box stopped part-way. While drawing, the map now keeps every touch, so the box follows your finger to the corner you lift on.
- A quick tap while drawing no longer makes a tiny box and ends drawing; it waits for a proper drag. Putting a second finger down cancels the half-drawn box so you can pinch to zoom, then drag again.
- No change to speed or download size.

### 0.10 (6 Dec 2026) · commit 3e85a6a
- **Progress bars for running models.** Each run under My models › Running now has a bar that fills as it goes, the percentage done, roughly how long is left and the time it should be ready (for example "about 1 h 6 min left · ready around 10:30 AM"). With several wind directions, each one gets a small chip that fills on its own and turns green when done (red if it failed). The time left is the slowest direction plus about 6 minutes to publish the maps. The bar starts from the estimate made when you order, then corrects itself once the real terrain has been read (hilly areas take longer). Estimates are on the cautious side, so runs often finish early; if one runs past its estimate it says "taking longer than estimated · should finish soon". The bars creep forward every 10 seconds between checks with GitHub.
- Runs started before this version have no recorded estimate, so they show moving stripes and how long they have been running instead.
- Behind the scenes the order step now puts each direction's estimate in its job name, and each job leaves a note with the corrected estimate after reading the terrain.
- No change to page speed or download size (about 0.005 MB added).

### 0.9 (6 Dec 2026) · commit 756214d
- The six boxes across the top of the map (area, grid, winds, compute, ready in, price / wind, from, % of forecast…) are gone, so the map is clear. The area, grid, compute time and price are all still in the Estimate card under New model.
- In My models, tap anywhere on the wind map and a popup opens at that spot: wind speed, direction it comes from (degrees and compass point), % of the forecast wind, height, water or land, and which model it is. It updates as you move the forecast-wind slider or change height; tap the × to close it. With a mouse, the strip at the bottom still reads the wind as you hover.
- Speed: slightly quicker (no boxes redrawn on every mouse move). Download size: unchanged (about 0.001 MB smaller).

### 0.8 (6 Dec 2026) · commit 9bed511
- **Slide-out menu on iPhone and iPad portrait**, the same as in Windfield: a ☰ button at the top left of the map opens a menu from the left with the Studio name and notes, New model, My models, Map style & layers and a link to the Studio home page. The map starts at the top of the screen and is taller (about 68% of the screen height, up from 60%). The "Directions" readout is now called "Winds" so it fits beside the menu button. Desktop is unchanged; no change to speed or download size.

### 0.7.3 (6 Dec 2026) · commit 8840568
- Flow lines are white on every map (with Shade on; with Shade off they still take the speed colours). They now drift at about 40% of their old pace (about 35 pixels a second in a 15 kn wind), live about twice as long and fade more gently, so the streaks are longer, calmer and read more like real airflow. No change to download size; still 60 frames a second in testing.

### 0.7.2 (5 Dec 2026) · commit 07cb156
- **Run times recalibrated from every Studio run so far.** The Patagonia models ran 2 to 10 times longer than estimated, and one direction hit the time limit. Over hills the model's time step is set by the rising and sinking air in its 40 m (or 20 m) layers, not by the cell width, and high ground shortens it further; the estimate now works that way. Checked against all ten real runs (0.1 to 4.8 h): every estimate is now longer than the real time, the closest at 87% of it.
- The limit per direction is now 4.5 estimated hours (real runs about 4 h at most), so a run can no longer reach GitHub's cap. Big, very mountainous areas are refused before any model time is used, with a suggestion to pick a coarser grid or a smaller area. The page assumes 300 m hills until the run reads the real terrain.
- Landing and Studio text now say up to about 4 hours.

### 0.7.1 (5 Dec 2026) · commit 5a730f6
- A thin black line now runs along every shore in Studio, drawn above the wind shading and terrain shadows (below roads and labels), so the edge of the water stays clear under the colours. It thickens a little as you zoom in, and also shows on the satellite map. Uses the map's own water outlines: no extra download beyond a few map tiles on satellite; no change to speed.

### 0.7 (5 Dec 2026) · commit d0e2017
- **Rename your models.** Each model under My models has a Rename button: type the new name and press Save (or Enter). It changes straight away on that device; with GitHub connected a small job (`studio_rename.yml`) also saves it to the model list and republishes, so every device shows it within a few minutes. Without GitHub it stays a name on that device only.
- No change to speed or download size.

### 0.6.3 (5 Dec 2026) · commit cb6d852
- The forecast-versus-model pictures now have **moving** wind streaks on both halves instead of fixed streamlines: straight and even on the 9 km forecast side, bending around the hills on the model side. They run only while the picture is on screen. The pictures get smaller (0.12 MB wide, 0.14 MB phone) plus 0.06 MB of wind data.
- "LES" is spelled out as **Large Eddy Simulator** throughout the landing page.

### 0.6.2 (5 Dec 2026) · commit 21d2399
- Landing page comparison pictures redrawn: both halves now show the wind flow as streamlines (straight, one direction per square on the forecast side; bending around every hill on the model side), the colours are lighter so the hills, shoreline and place names (Hobart, Sandy Bay, New Town, Tasman Bridge, Lindisfarne, Bellerive, Howrah) read through, and the forecast squares show their single speed. The model side is labelled as our best-scoring model, the 50 m Hobart west-north-westerly. Pictures grow to 0.22 MB (wide) and 0.27 MB (phone).

### 0.6.1 (5 Dec 2026) · commit e187d7b
- Landing page on phones: the dark fade over the moving wind picture is now light at the top and only darkens behind the text, so the wind shows clearly. The forecast-versus-Studio picture no longer stretches (pictures now keep their shape everywhere), and phones get a stacked version (forecast grid above, Studio below) so both halves are big enough to read. Adds 0.09 MB, loaded on phones only instead of the wide version.

### 0.6 (5 Dec 2026) · commit 399ad61
- **Landing page** at https://nornirsea.github.io/nornir-les/studio/ that sells Studio to someone who has never heard of LES: a moving hero of the real westerly windfield over the Derwent (speed-coloured streaks over the relief), a 9 km forecast grid next to the LES model, LES in plain English, three steps, four example winds with their speed spread across the water, who it's for, an honest untuned-versus-tuned section, indicative pricing per grid, questions, and data credits. Same look as Studio.
- **The Studio app moved to /studio/app/.** "Open Studio" and "Start a model" lead there; the GitHub token saved on a device still works. Run messages now link to the new address.
- Pictures are made by `scripts/studio_showcase.py` from the published Hobart reach LES pack.
- **Download:** the landing page is about 1.2 MB in all (pictures load as you scroll; the hero is 0.12 MB). The Studio app is unchanged.

### 0.5.2 (5 Dec 2026) · commit de76629
- **Mountains no longer run into GitHub's time limit.** The Hobart reach test at 50 m (kunanyi upwind, 1133 m) was estimated at 3 hours and was stopped unfinished after 4.75 hours. High ground forces much shorter model time steps, so the time check after the terrain is read now multiplies by a mountain allowance (about 2.9 times for kunanyi at 50 m, 1.5 times for Sheffield's hills at 100 m). A run that would be too long switches to the next coarser grid, or stops before using any model time. The Hobart reach would now run at 100 m.

### 0.5.1 (5 Dec 2026) · commit 12f8d45
- **Smoother flow lines.** Each streak now follows the wind blended between the four nearest model cells, so it curves gently instead of snapping to a new direction at every cell edge (100 m or 200 m squares). Streaks no longer all end along a straight cell edge where a calm pocket starts: they slow down and fade out in still air and start again elsewhere.
- On the 100 m and 200 m grids the viewer opens at the middle height, because the lowest layer sits inside the tree canopy, where the model's wind is slow and swirls about. The lowest height is still one tap away.
- No change to download size or drawing speed (60 frames a second in testing).

### 0.5 (5 Dec 2026) · commit 4e140dd
- **Map shows through the wind shading.** The shading now sits just above the base map's land and water colours: roads, buildings, street names and place names are drawn on top of it, and the terrain shadows lie over it so the hills and valleys stay visible (on the Light, Streets and Dark maps; satellite has no separate roads or labels).
- **Coloured flow lines** when Shade is off: the streaks take the same knots colours as the shading, with the colour key showing. With Shade on they stay plain so they don't fight the colours.
- No change to download size; drawing speed unchanged (60 frames a second in testing).

### 0.4.1 (5 Dec 2026) · commit 1cb12c5
- **Fix: sideways flow lines.** Next to steps in the terrain, PALM's stored east-west (or north-south) wind sits against the step and reads zero, which left a weak wind pointing sideways. Results are now read straight from PALM's output and those wall values are filled from the neighbouring cells. Wrong-way cells at the lowest height fell from 22% to 15% in the Sheffield test; the rest are nearly calm pockets (under 15% of the forecast, mostly inside forest canopy), which now show as calm with no arrows or streaks, and the readout says "nearly calm, direction varies".
- The model notes explain that on the 100 m and 200 m grids the lowest height sits inside the tree canopy, and that the middle height is better for open-air wind.
- Models made before this fix still have the old values; run them again to get the repaired version.

### 0.4 (5 Dec 2026) · commit 85fbe45
- **Flow lines** in the model viewer, as in the Windfield app: streaks drift with the modelled wind at the height you pick, faster where the wind is stronger, dark on light maps and white on dark or satellite maps. On by default (off if the device asks for reduced motion); Arrows are now off by default. Smooth (60 frames a second) in testing; the streaks pause while the map moves and stop when the page is hidden, so it doesn't drain a phone. No extra download.

### 0.3.2 fix
- Two models finishing close together could lose the second one's result (it was saved from an out-of-date copy of the model list). Each result is now saved onto the newest list, retrying if another lands first, and the run shows as failed if it truly can't save. The 100 m grid test was lost this way.
- Failed runs drop out of the Running list once the same area has run again, and after 6 hours at most.
- The 100 m and 200 m grids now run: a 200 m test took 6 minutes, a 100 m test 13 minutes and Sheffield West 10 minutes in all.

### 0.3.1 fix
- The GitHub connection check now tests that the token can start runs (a test start on a branch that doesn't exist, so nothing runs). Before, any valid token showed "connected" because the repository is public. The page now explains that NornirSea is an organisation, so a new token must be approved under the organisation's pending token requests.

## Studio prototype 0.2 (5 Dec 2026) · commit 5d508ae
- Renamed **Nornir Windfield Studio** and restyled to match the Windfield app: dark panels, condensed numerals, orange for actions, the same wind colours in knots, the same map styles (Light, Streets, Dark, Satellite) and terrain shading. All controls are in one column on the left; the readout tiles across the top of the map show area, grid, compute time and price while ordering, and wind, direction and share of the forecast while viewing.
- **Grid choice: 200 m, 100 m or 50 m.** The price follows the compute time, so a finer grid costs more and only fits smaller areas (the page says which grid to try when an area is too big). Areas can now be up to 60 km a side at 200 m. If the terrain turns out too high for the chosen grid to finish in time, the run drops to the next coarser grid and says so.
- No change to download size: a model is still about 0.3 to 0.7 MB per direction (200 m models are smaller, about 0.1 MB).

## Studio prototype 0.1 (5 Dec 2026) · commit e89e1cb
A first working Windfield Studio, for testing only: https://nornirsea.github.io/nornir-les/studio/ (not linked from anywhere, but public).

- **Page:** draw an area anywhere on a world map, pick up to 8 wind directions, see the model size, run time and a dummy price (nothing is charged), tick that you understand it is untuned, then Run. The page shows the whole model outline for each direction and where it uses real terrain, so you can see what is left out.
- **Ordering:** Run opens a GitHub issue with the order filled in. Submitting it (only the owner, members or collaborators count) starts one job per direction; progress is posted on the issue, which closes when the result is published.
- **Model:** untuned PALM LES from free world-wide data - Copernicus 30 m terrain, ESA WorldCover water and built-up areas, Meta / WRI tree heights. Neutral air, 8 m/s inflow, 50 m grid for small areas and 100 m for bigger ones, about 1 to 4 hours per direction. It warns when hills just upwind or beside the area were smoothed away at the model edges.
- **My models:** finished models on the map as wind shading (knots for the forecast wind you type in) and arrows, at three heights, with an over-water-only option. A model download is about 0.3 to 0.7 MB per direction.
- New files: `studio/index.html`, `scripts/studio_build.py`, `scripts/studio_order.py`, `scripts/studio_publish.py`, `.github/workflows/studio.yml`. The world wind workflow now also publishes `studio/`.

## Models 1.0 (4 Dec 2026) · commit b7229d6
First numbered version: the model set behind Windfield 1.0.0.

**Wind cases (PALM LES, 100 m outer model with a 50 m inner model over Hobart reach)**
- WNW, WNW_T (wind turning with height from Earth's rotation), N, NNW, SW, S, SSE.
- NW_S: stable air (0.40 K per 100 m) with the measured upper-wind profile. It replaced NW and roughly halved the NW error.
- SE_SEABREEZE: light 3 m/s SE with sun on the land and the water held at 16.5 °C (land-surface model, clear-sky sun).
- Tests kept for the record: NW_P (upper-wind profile), NW_L (lighter tree drag), NW_PL (both).
- Run and waiting to be scored: W and WSW (as WNW), SSE_N (SSE with PALM's synthetic turbulence generator at the outer inflow edge), N_S and NNW_S (stable air and measured upper winds, as NW_S).

**Inputs and tools**
- Terrain: Geoscience Australia LiDAR (0 values treated as no-data, gaps filled from Copernicus), LIST buildings, Tasman Bridge geometry.
- Tides: CSIRO AUSTEn tidal constituents cut to Tasmania (CC BY-SA 4.0).
- Upper winds: ERA5 and IFS archive winds above Hobart (Open-Meteo, CC BY 4.0) for checking inflow directions.
- Workflows: nested case builds, inspect (what lies upwind of each sensor), PALM source search.
- Depth tiles (SeaMap Tasmania, GEBCO 2026) were built and are no longer used by the app.
