# nornir-les

LES (PALM) pilot for the Hobart reach of the Derwent.

Workflow **LES pilot - build and checks** (Actions tab -> Run workflow):
- **data-probe**: checks the runner can download Geoscience Australia LiDAR 5 m elevation, Copernicus 30 m,
  ESA WorldCover and Meta/WRI 1 m tree heights over Hobart. Report in the `data-probe` artifact.
- **palm**: proves MPI runs 4 linked processes, builds PALM v25.10 (first run only, cached after),
  then runs PALM's example on all cores. Logs in the `palm-build-logs` artifact.

Data credits: Geoscience Australia (CC BY 4.0); Copernicus DEM GLO-30 (ESA/EU); ESA WorldCover 2021 (CC BY 4.0);
High Resolution Canopy Height Maps by WRI and Meta (CC BY 4.0). PALM model system (GPLv3), Leibniz Universität Hannover.
