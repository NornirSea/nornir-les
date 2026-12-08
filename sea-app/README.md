# Nornir Sea app code (copy)

A copy of the Nornir Sea app's own code files from the private repository NornirSea/nornir-forecast
(`site_extra/windfield/`), so getnornir.com/sea/ shows a new version within minutes of it being made, instead of
waiting for the iMac to sync and publish. Only files that the live site serves to every visitor anyway are here:
no packs, forecasts, access lists or sensor data.

The site build (`scripts/build_site.sh`) uses these files only when their `APP_VERSION` is newer than the one the
iMac last published; otherwise the iMac's copy stands. Update this folder with each Nornir Sea release.
