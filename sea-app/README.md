# Nornir Sea (the app as served at getnornir.com/sea/app/)

The whole Nornir Sea app: its code, the wind and tide packs (`packs/`), the pack list (`packs/catalog.json`), the
test logins (`access.json`) and a saved forecast (`forecast.json`). The site build (`scripts/build_site.sh`) serves
this folder as /sea/app/ (Nornir Sea's own page at /sea/ is sea-site/) and nothing for it comes from the iMac.

- **Code and packs** are copied here from the private repository NornirSea/nornir-forecast (`site_extra/windfield/`)
  with each Nornir Sea release. Only model output, terrain and public-licence data are in the packs: no sensor
  readings, station data or Bureau forecasts.
- **The saved forecast** (used only when the app is offline) is replaced on every build, which runs every hour, by
  `scripts/sea_forecast.py` from Open-Meteo (ECMWF and GFS). The copy here is just a fallback if Open-Meteo is down.
- **The statewide tide pack** (`packs/tasmania/tides.json`) here is newer than the private repository's copy: it also holds tide
  heights (built by `tools/windfield/make_tide_tas.py` from `results/austen/tas_tidal_const.npz`). Don't overwrite it
  with the older copy when copying a release across.
- **The app lives one folder deeper here** (/sea/app/) than the private repository's copy expects. The build fixes the
  one path that cares (`../windfield/orders/` becomes `../../windfield/orders/`), so copy releases across unchanged.
