#!/usr/bin/env python3
"""The inflow wind as the model itself settles to over open sea.

A small patch of flat sea with no edges (cyclic on all sides), the same vertical grid, surface, Earth's rotation and
large-scale push as the regional run, run long enough to settle and then averaged over one full inertial period
(so the slow swing of the wind about its balance averages out). Its wind profile, turned so the first model level
points along the named direction and scaled so that level reads exactly the inflow wind, is then pushed in at the
edge of the regional run and used as its starting wind. Open sea in the regional run then has nothing to adjust:
no build-up of speed and no turning downwind.

usage:
  settle_profile.py build BUILD_DIR/case.json OUT_DIR        namelist for the sea patch (same grid as the regional run)
  settle_profile.py extract OUT_DIR PALM_JOB_DIR SETTLED.json the settled profile from the patch's averaged output
  settle_profile.py selftest                                   checks the build and extract steps with stand-in data
"""
import glob, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ekman

SEA_Z0 = 0.0002          # water roughness in the regional run (build_nested.Z0[80])
PATCH = 64               # columns each way (6.4 km at 100 m)
SPIN = 20000.0           # s to settle before averaging


def nz16(n):
    return int(math.ceil(n / 16.0)) * 16


def levels(st):
    """u levels (cell centres) of the regional grid: uniform dz up to `start`, then stretched (as PALM builds it)."""
    dz, start, fac, dmax, nz = st["dz"], st["start"], st["factor"], st["dz_max"], st["nz"]
    zw = [0.0]; d = dz
    while len(zw) < nz + 2:
        if zw[-1] >= start:
            d = min(d * fac, dmax)
        zw.append(zw[-1] + d)
    return [(zw[k - 1] + zw[k]) / 2 for k in range(1, nz + 1)]


def build(case_json, outdir):
    info = json.load(open(case_json))
    c, st = info["setup"], info["vertical"]["stretch"]
    lat = float(c["turning"]["latitude"])
    u10 = float(info["inflow_profile"]["u10"])
    z0e = float(c.get("inflow_z0") or info["inflow_profile"]["z0"])
    dx = float(info["dx"])
    pz0 = float(c.get("settle_z0") or SEA_Z0)          # the patch's roughness: open sea, or rougher for wind that
    f = 2 * ekman.OMEGA * math.sin(math.radians(lat))
    period = 2 * math.pi / abs(f)
    out_t = SPIN + period                                # the one profile output: averaged over the last period
    end = out_t + 600.0                                  # a little past it so the output is surely written
    hs = [0.0, 2.0, 5.0, 10.0, 20.0, 35.0, 50.0, 75.0, 100.0, 150.0, 200.0, 300.0, 400.0, 500.0, 600.0,
          800.0, 1000.0, 1250.0, 1500.0, 2000.0, 3000.0, 5000.0]
    p = ekman.profile(u10, z0e, lat, hs)                 # starting guess; the patch settles from here
    run = info["run"] + "_settle"
    os.makedirs(outdir, exist_ok=True)
    R = ["&initialization_parameters",
         f"    nx = {PATCH - 1}, ny = {PATCH - 1}, nz = {st['nz']},",
         f"    dx = {dx}, dy = {dx}, dz = {st['dz']},",
         f"    dz_stretch_level_start = {st['start']:.1f}, dz_stretch_factor = {st['factor']}, dz_max = {st['dz_max']},",
         "    initializing_actions = 'set_constant_profiles',",
         "    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
         "    u_profile  = " + ", ".join(f"{u:.3f}" for u in p["u"]) + ",",
         "    v_profile  = " + ", ".join(f"{v:.3f}" for v in p["v"]) + ",",
         f"    neutral = .T., omega = {ekman.OMEGA:.6E}, latitude = {lat:.3f},",
         f"    ug_surface = {p['ug']:.3f}, vg_surface = {p['vg']:.3f},",
         "    topography = 'flat',",
         "    psolver = 'multigrid', cycle_mg = 'w', mg_cycles = 2,", "    call_psolver_at_all_substeps = .T.,",
         f"    roughness_length = {pz0},",                 # has crossed land (westerlies, 20 Dec 2026: settle_z0)
         "    bc_lr = 'cyclic', bc_ns = 'cyclic', bc_uv_t = 'neumann',",
         f"    rayleigh_damping_height = {st['start'] + 300:.1f}, rayleigh_damping_factor = 0.01,",
         "/",
         "&runtime_parameters",
         f"    end_time = {end:.1f},",
         "    create_disturbances = .T., dt_disturb = 20.0, disturbance_amplitude = 0.25,",
         f"    disturbance_level_b = {3 * st['dz']:.1f}, disturbance_level_t = 600.0,",
         "    dt_run_control = 600.0, dt_dots = 600.0,",
         "    data_output_pr = 'u', 'v',",
         f"    dt_dopr = {period:.1f}, averaging_interval_pr = {period:.1f}, dt_averaging_input_pr = 20.0, skip_time_dopr = {SPIN:.1f},",
         "    ! a small map so the run script sees output",
         "    data_output_masks(1,:) = 'u', 'v',",
         f"    mask_x_loop(1,:) = {dx / 2:.1f}, {PATCH * dx - dx / 2:.1f}, {dx:.1f},",
         f"    mask_y_loop(1,:) = {dx / 2:.1f}, {PATCH * dx - dx / 2:.1f}, {dx:.1f},",
         "    mask_k_over_surface(1,:) = 1,",
         f"    dt_domask(1) = 3600.0, skip_time_domask(1) = 0.0,",
         "/"]
    open(os.path.join(outdir, f"{run}_p3d"), "w").write("\n".join(R) + "\n")
    json.dump(dict(run=run, u10=u10, latitude=lat, patch_z0=pz0, start_guess=dict(ug=p["ug"], vg=p["vg"], G=p["G"], z0=z0e),
                   period=period, spin=SPIN, out_t=out_t, end=end, levels=levels(st)), open(os.path.join(outdir, "case.json"), "w"), indent=1)
    print(f"sea patch {run}: {PATCH} x {PATCH} x {st['nz']} at {dx:.0f} m, flat surface z0 {pz0}, latitude {lat}; "
          f"settle {SPIN:.0f} s then average one inertial period ({period:.0f} s), end {end:.0f} s; "
          f"start from Ekman (z0 {z0e}), upper wind {p['G']:.2f} m/s")
    return run


def open_nc(path):
    try:
        from netCDF4 import Dataset
        return Dataset(path)
    except ImportError:                                  # local checks: netCDF-3 stand-in files
        from scipy.io import netcdf_file
        return netcdf_file(path, "r", mmap=False)


def extract(outdir, job, out_json):
    sc = json.load(open(os.path.join(outdir, "case.json")))
    fs = sorted(glob.glob(os.path.join(job, "OUTPUT", "*_pr*")))
    if not fs:
        sys.exit(f"no profile output in {job}/OUTPUT - the sea patch did not finish")
    nc = open_nc(fs[0])
    U, V = np.array(nc.variables["u"][:], float), np.array(nc.variables["v"][:], float)
    zname = nc.variables["u"].dimensions[-1]
    z = np.array(nc.variables[zname][:], float)
    t = np.array(nc.variables["time"][:], float) if "time" in nc.variables else None
    nc.close()
    U, V = (U[-1], V[-1]) if U.ndim == 2 else (U, V)
    if t is not None and len(t) and t[-1] < sc["out_t"] - 60:
        sys.exit(f"profile output at {t[-1]:.0f} s, before the end of the averaging ({sc['out_t']:.0f} s)")
    ok = z > 0
    z, U, V = z[ok], U[ok], V[ok]
    s1 = math.hypot(U[0], V[0])
    th = math.atan2(V[0], U[0])                          # first-level wind angle in the patch frame
    cr, sr = math.cos(-th), math.sin(-th)
    k = sc["u10"] / s1
    u = (U * cr - V * sr) * k; v = (U * sr + V * cr) * k
    g = sc["start_guess"]
    ug = (g["ug"] * cr - g["vg"] * sr) * k; vg = (g["ug"] * sr + g["vg"] * cr) * k
    G = math.hypot(ug, vg)
    turn = math.degrees(math.atan2(vg, ug))              # as ekman.profile: + = surface wind clockwise of the upper wind
    res = dict(u10=sc["u10"], z0=sc.get("patch_z0", SEA_Z0), first_level=float(z[0]), z=[round(float(a), 2) for a in z],
               u=[round(float(a), 4) for a in u], v=[round(float(a), 4) for a in v],
               ug=round(ug, 4), vg=round(vg, 4), G=round(G, 4), turn=round(turn, 2),
               patch_first_level_speed=round(s1, 4), scale_applied=round(k, 4), turned_by_deg=round(math.degrees(th), 2))
    json.dump(res, open(out_json, "w"), indent=1)
    print(f"settled sea wind: first level ({z[0]:.0f} m) {s1:.2f} m/s in the patch, {math.degrees(th):+.1f} deg from the start; "
          f"scaled x{k:.3f} so it reads {sc['u10']:.1f} m/s along the named direction")
    print(f"upper wind {G:.2f} m/s, surface wind turned {turn:+.1f} deg from it")
    for zz, uu, vv in zip(z, u, v):
        if zz <= 2000:
            print(f"  {zz:7.0f} m  {math.hypot(uu, vv):6.2f} m/s  {math.degrees(math.atan2(vv, uu)):+6.1f} deg")
    return res


def lines(path, u10):
    """Namelist profile lines and turning info for build_region, from a settled.json, at inflow wind u10."""
    s = json.load(open(path))
    k = u10 / s["u10"]
    z0 = float(s.get("z0", SEA_Z0))                    # the patch's own surface
    z1, u1, v1 = s["z"][0], s["u"][0], s["v"][0]
    hs, us, vs = [0.0], [0.0], [0.0]
    for h in (2.0, 5.0, 10.0):                           # below the first level: log law over the patch's surface
        if h < z1:
            r = math.log(h / z0) / math.log(z1 / z0)
            hs.append(h); us.append(u1 * r * k); vs.append(v1 * r * k)
    for h, u, v in zip(s["z"], s["u"], s["v"]):
        hs.append(h); us.append(u * k); vs.append(v * k)
    if hs[-1] < 5000.0:
        hs.append(5000.0); us.append(s["ug"] * k); vs.append(s["vg"] * k)
    pl = ["    uv_heights = " + ", ".join(f"{h:.1f}" for h in hs) + ",",
          "    u_profile  = " + ", ".join(f"{u:.3f}" for u in us) + ",",
          "    v_profile  = " + ", ".join(f"{v:.3f}" for v in vs) + ","]
    ek = dict(u=us, v=vs, ug=s["ug"] * k, vg=s["vg"] * k, G=s["G"] * k, turn=s["turn"])
    return pl, ek


def selftest():
    import tempfile
    from scipy.io import netcdf_file
    d = tempfile.mkdtemp()
    info = dict(run="setas_s_s27", dx=100.0, inflow_profile=dict(u10=8.0, z0=0.05),
                setup=dict(turning=dict(latitude=-43.05), inflow_z0=0.0007),
                vertical=dict(stretch=dict(dz=40.0, start=400.0, factor=1.08, dz_max=120.0, nz=48)))
    json.dump(info, open(os.path.join(d, "case.json"), "w"))
    run = build(os.path.join(d, "case.json"), os.path.join(d, "sb"))
    p3d = open(os.path.join(d, "sb", f"{run}_p3d")).read()
    assert "bc_lr = 'cyclic'" in p3d and "nx = 63" in p3d and "nz = 48" in p3d
    sc = json.load(open(os.path.join(d, "sb", "case.json")))
    assert abs(sc["period"] - 63100) < 200, sc["period"]
    lv = sc["levels"]; assert abs(lv[0] - 20) < 1e-6 and abs(lv[10] - 420) > 0
    # stand-in profile: the patch settles 12% faster at the first level, turned 4 deg left of the start
    os.makedirs(os.path.join(d, "job", "OUTPUT"))
    zu = np.array([-20.0] + lv)
    sp = np.where(zu > 0, 1.12 * 8.0 * np.log(np.maximum(zu, 1) / SEA_Z0) / np.log(20 / SEA_Z0), 0)
    sp = np.minimum(sp, 13.0)
    ang = np.radians(4.0 + np.clip(zu, 0, 1000) / 1000 * 20)
    f = netcdf_file(os.path.join(d, "job", "OUTPUT", f"{run}_pr.nc"), "w")
    f.createDimension("time", None); f.createDimension("zu", len(zu))
    tv = f.createVariable("time", "f8", ("time",)); zv = f.createVariable("zu", "f8", ("zu",))
    uv = f.createVariable("u", "f4", ("time", "zu")); vv = f.createVariable("v", "f4", ("time", "zu"))
    zv[:] = zu; tv[0] = sc["out_t"]; uv[0, :] = sp * np.cos(ang); vv[0, :] = sp * np.sin(ang)
    f.close()
    res = extract(os.path.join(d, "sb"), os.path.join(d, "job"), os.path.join(d, "settled.json"))
    assert abs(res["u"][0] - 8.0) < 1e-3 and abs(res["v"][0]) < 1e-3, res["u"][:2]
    assert abs(res["scale_applied"] - 1 / 1.12) < 1e-3
    pl, ek = lines(os.path.join(d, "settled.json"), 8.0)
    hs = [float(x) for x in pl[0].split("=")[1].strip().rstrip(",").split(",")]
    us = [float(x) for x in pl[1].split("=")[1].strip().rstrip(",").split(",")]
    assert hs[0] == 0.0 and hs == sorted(hs) and len(hs) == len(us) and len(hs) < 200
    assert abs(us[hs.index(20.0)] - 8.0) < 1e-3
    pl2, ek2 = lines(os.path.join(d, "settled.json"), 4.0)
    assert abs(ek2["G"] * 2 - ek["G"]) < 1e-9
    print("selftest ok:", pl[0][:80], "...", f"G {ek['G']:.2f} turn {ek['turn']:+.1f}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        build(sys.argv[2], sys.argv[3])
    elif cmd == "extract":
        extract(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "selftest":
        selftest()
    else:
        sys.exit(__doc__)
