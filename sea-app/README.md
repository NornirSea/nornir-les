# Nornir Sea (the app as served at getnornir.com/sea/)

The whole Nornir Sea app: its code, the wind and tide packs (`packs/`), the pack list (`packs/catalog.json`), the
test logins (`access.json`) and a saved forecast (`forecast.json`). The site build (`scripts/build_site.sh`) serves
this folder as /sea/ and nothing for it comes from the iMac.

- **Code and packs** are copied here from the private repository NornirSea/nornir-forecast (`site_extra/windfield/`)
  with each Nornir Sea release. Only model output, terrain and public-licence data are in the packs: no sensor
  readings, station data or Bureau forecasts.
- **The saved forecast** (used only when the app is offline) is replaced on every build, which runs every hour, by
  `scripts/sea_forecast.py` from Open-Meteo (ECMWF and GFS). The copy here is just a fallback if Open-Meteo is down.
