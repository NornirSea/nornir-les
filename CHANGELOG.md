# Changelog

What changed, in plain English, newest first. Each version lists its git commit (tagged `models-vX.Y` where tags exist).
A new model set (cases added or replaced) raises the minor number; a fix to the set-up raises the patch.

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
