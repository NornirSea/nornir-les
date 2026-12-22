#!/usr/bin/env python3
"""Turn a finished PALM case into results: wind at each sensor, and maps 10/30/50 m above the surface.

usage: post_case.py BUILD_DIR PALM_JOB_DIR OUT_DIR
Speeds are given relative to the inflow wind at 10 m (u10 in cases.json), so they apply to any wind speed.
Directions are geographic (degrees the wind comes from).
"""
import glob, json, math, os, sys
import numpy as np


def open_nc(path):
    try:
        import netCDF4
        return netCDF4.Dataset(path)
    except ImportError:
        from scipy.io import netcdf_file
        return netcdf_file(path, "r", mmap=False)


def arr(v):
    a = v[:]
    a = np.ma.filled(a, np.nan) if np.ma.isMaskedArray(a) else np.asarray(a)
    a = a.astype(float)
    a[np.abs(a) > 1e6] = np.nan          # PALM fill values
    return a


def geo(u, v, fr):
    """Model u (along wind) / v (across) -> speed and direction the wind comes from (deg)."""
    xh, yh = fr["xh"], fr["yh"]
    e = u * xh[0] + v * yh[0]
    n = u * xh[1] + v * yh[1]
    return np.hypot(e, n), (np.degrees(np.arctan2(-e, -n)) + 360.0) % 360.0, e, n


def describe(nc):
    return "; ".join(f"{k}{tuple(nc.variables[k].dimensions)}" for k in nc.variables)


NEST = ""          # "" = root domain, "N02" = first child
SPEED_ONLY = {"John Garrow"}   # (22 Dec 2026) its wind vane is off: its speed is compared, never its direction


def mask_files(job, av, nest=None):
    nest = NEST if nest is None else nest
    pat = "*_av_masked*.nc" if av else "*_masked*.nc"
    fs = sorted(glob.glob(os.path.join(job, "OUTPUT", pat)))
    if not av:
        fs = [f for f in fs if "_av_masked" not in f]
    if nest:
        fs = [f for f in fs if nest in os.path.basename(f)]
    else:
        fs = [f for f in fs if "_N0" not in os.path.basename(f)]
    return fs


def mask_number(path):
    import re
    m = re.search(r"M(\d+)", os.path.basename(path))
    return int(m.group(1)) if m else None


def gust_stats(path, u10, block_s=600.0):
    """Gust map from 2-s snapshots of u, v on one level: per cell, the mean over 10-min blocks of
    (highest ~4-s gust / block mean speed), the turbulence intensity (std / mean) and the mean speed / inflow.
    Reads the file one block at a time, so whole-region grids fit in memory."""
    nc = open_nc(path)
    vu, vv = nc.variables["u"], nc.variables["v"]
    nt = vu.shape[0]
    t = arr(nc.variables["time"]) if "time" in nc.variables else np.arange(nt) * 2.0
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 2.0
    nb = max(1, int(round(block_s / dt)))

    def speed(a, b):
        U, V = arr(vu[a:b]), arr(vv[a:b])
        while U.ndim < 4:
            U, V = U[None], V[None]
        return np.hypot(U[:, 0], V[:, 0]).astype(np.float32)          # (time, y, x)
    s1 = s2 = cnt = gsum = gcnt = None
    blocks, last = 0, 0
    for b0 in range(0, max(1, nt - 1 - nb // 2), nb):                  # blocks at least half full (at least one block)
        S = speed(b0, min(nt, b0 + nb + 1))
        g = (S[1:] + S[:-1]) / 2                                       # ~4-s gust from 2-s samples, as at the sensors
        with np.errstate(invalid="ignore", divide="ignore"):
            gf = np.nanmax(g, 0) / np.nanmean(S, 0)
        Sb = S[:-1] if b0 + nb + 1 <= nt and len(S) > nb else S      # each sample counted once in the overall stats
        if s1 is None:
            s1 = np.zeros(S.shape[1:]); s2 = np.zeros(S.shape[1:]); cnt = np.zeros(S.shape[1:])
            gsum = np.zeros(S.shape[1:]); gcnt = np.zeros(S.shape[1:])
        ok = np.isfinite(Sb)
        s1 += np.where(ok, Sb, 0).sum(0); s2 += np.where(ok, Sb * Sb, 0).sum(0); cnt += ok.sum(0)
        okg = np.isfinite(gf); gsum[okg] += gf[okg]; gcnt[okg] += 1
        blocks += 1
        last = b0 + len(Sb)
    if s1 is not None and last < nt:                                  # samples after the last block still count in the mean
        S = speed(last, nt); ok = np.isfinite(S)
        s1 += np.where(ok, S, 0).sum(0); s2 += np.where(ok, S * S, 0).sum(0); cnt += ok.sum(0)
    nc.close()
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s1 / cnt
        ti = np.sqrt(np.maximum(s2 / cnt - mean * mean, 0)) / mean
        gfm = gsum / gcnt
    return dict(gust_factor=gfm.astype(np.float32), turbulence=ti.astype(np.float32),
                speed_ratio=(mean / u10).astype(np.float32), samples=int(nt), dt=dt, blocks=blocks)


def gust_maps(info, build, job, out, res, u10):
    """Gust maps for both grids of a nested case run with gust_map (masks listed in case.json)."""
    gm = (info.get("vertical") or {}).get("gust_masks")
    if not gm:
        return
    fr = info["frame"]
    panels = []
    grids = [("root", "", gm["root"], "water.npy", info["root"])]
    if gm.get("child"):
        grids.append(("child", "N02", gm["child"], "water_N02.npy", info["child"]))
    for lab, nest, mnum, wfile, dom in grids:
        fs = [f for f in mask_files(job, av=False, nest=nest) if mask_number(f) == mnum]
        if not fs:
            res["notes"].append(f"no gust output for the {lab} grid (mask {mnum})")
            continue
        st = gust_stats(fs[0], u10)
        water = np.load(os.path.join(build, wfile)).astype(np.float32)
        name = "gust_root.npz" if lab == "root" else "gust.npz"
        np.savez_compressed(os.path.join(out, name), water=water, dx=dom["dx"], frame=json.dumps(fr),
                            height=dom["dz"] / 2, **{k: v for k, v in st.items() if isinstance(v, np.ndarray)})
        wm = (water > 0.5) & np.isfinite(st["gust_factor"])
        q = lambda a, p: float(np.nanpercentile(a[wm], p)) if wm.any() else None
        summ = dict(grid=lab, dx=dom["dx"], height_m=dom["dz"] / 2, samples=st["samples"], dt_s=st["dt"], blocks=st["blocks"],
                    water_gust_factor_p10=q(st["gust_factor"], 10), water_gust_factor_median=q(st["gust_factor"], 50),
                    water_gust_factor_p90=q(st["gust_factor"], 90), water_turbulence_median=q(st["turbulence"], 50))
        res.setdefault("gust_maps", []).append(summ)
        print(f"gust map, {lab} grid ({dom['dx']:.0f} m, {dom['dz'] / 2:.0f} m up): {st['samples']} samples every {st['dt']:.1f} s, "
              f"{st['blocks']} blocks; over water gust factor 10-50-90% {summ['water_gust_factor_p10']:.2f} "
              f"{summ['water_gust_factor_median']:.2f} {summ['water_gust_factor_p90']:.2f}")
        ext = (dom["x0"], dom["x0"] + dom["L"], dom["y0"], dom["y0"] + dom["W"]) if lab == "child" else (0, fr["L"], 0, fr["W"])
        panels.append((lab, dom["dx"], st["gust_factor"], water, ext))
    try:
        import matplotlib; matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axs = plt.subplots(1, len(panels), figsize=(8 * len(panels), 7), squeeze=False)
        for ax, (lab, dx, gf, water, ext) in zip(axs[0], panels):
            e = [v / 1000 for v in ext]
            im = ax.imshow(gf, origin="lower", cmap="magma_r", extent=e, vmin=1.1, vmax=2.0)
            ax.contour(np.linspace(e[0], e[1], water.shape[1]), np.linspace(e[2], e[3], water.shape[0]),
                       water, levels=[0.5], colors="c", linewidths=0.6)
            for s in info["sensors"]:
                ax.plot(s["X"] / 1000, s["Y"] / 1000, "g^")
            ax.set_xlim(e[0], e[1]); ax.set_ylim(e[2], e[3])
            ax.set_title(f"{info['case']} gust factor, {dx:.0f} m grid - wind blows left to right")
            plt.colorbar(im, ax=ax, label="gust / mean speed (10-min blocks)", shrink=0.8)
        fig.savefig(os.path.join(out, "gust_map.png"), dpi=100, bbox_inches="tight")
    except Exception as ex:
        res["notes"].append(f"gust image skipped: {ex}")


MAP_HEIGHTS = (10.0, 30.0, 50.0)       # the heights the app offers
Z0_LAND = 0.3                           # land roughness for the wind under the top map level: bush, farms and towns (m)


def land_from_top(U, V, zs, out, land, z0=Z0_LAND):
    """(20 Dec 2026) Over land the model's lowest layers are not usable: on a 40 m grid the hills are 40 m steps, and
    the first layers sit against them (and in the ground's drag), so the wind there is near calm (SE run 19 Dec: land
    median 0.05 of the inflow at 10 m). Over land, each map height takes the top map level's wind (100 m on a 40 m grid,
    clear of the steps; it still carries the ridges and the shelter behind hills), brought down with the log profile over
    rough ground: speed x ln(z / z0) / ln(z_top / z0), in the top level's direction. Water is left as it is."""
    if land is None or U.shape[0] < 3 or land.shape != U.shape[1:]:
        return out
    zt = zs[-1]
    for i, z in enumerate(out["z"]):
        if z > zt + 1e-6:
            continue
        f = math.log(z / z0) / math.log(zt / z0)
        out["U"][i] = np.where(land, U[-1] * f, out["U"][i]); out["V"][i] = np.where(land, V[-1] * f, out["V"][i])
    return out


def at_heights(U, V, dz, targets=MAP_HEIGHTS, land=None):
    """The map levels are the model's first grid levels above the ground: (k - 0.5) * dz for k = 1, 2, 3 (20, 60 and
    100 m on a 40 m grid; 10, 30 and 50 m on a 20 m grid). -> U, V at the app's heights (10, 30, 50 m) and those heights.
    Between levels: each wind component interpolated in log(height). Below the first level (10 m on a 40 m grid): the
    speed follows the log profile set by the first two levels (so the local roughness and shelter carry through), kept
    between 40% and 100% of the first level's, in the first level's direction. Up to (2 Dec 2026) the levels were just
    labelled 10, 30, 50 m whatever the grid, which on the 40 m regional grid meant 20, 60 and 100 m."""
    nk = U.shape[0]; zs = (np.arange(nk) + 0.5) * dz
    if nk == len(targets) and np.allclose(zs, targets):
        return U, V, list(targets)
    lz = np.log(zs); Uo, Vo, out = [], [], []
    s1 = np.hypot(U[0], V[0])
    for z in targets:
        if z > zs[-1] + 1e-6:
            continue                                   # above the highest level: not offered
        if z <= zs[0] + 1e-6:
            if nk > 1:
                s2 = np.hypot(U[1], V[1])
                sz = s1 + (s2 - s1) * (math.log(z) - lz[0]) / (lz[1] - lz[0])
                f = np.clip(np.where(s1 > 1e-6, sz / np.maximum(s1, 1e-6), 1.0), 0.4, 1.0)
            else:
                f = math.log(z / 0.03) / math.log(zs[0] / 0.03)
            Uo.append(U[0] * f); Vo.append(V[0] * f)
        else:
            k = int(np.searchsorted(zs, z)) - 1; t = (math.log(z) - lz[k]) / (lz[k + 1] - lz[k])
            Uo.append(U[k] + (U[k + 1] - U[k]) * t); Vo.append(V[k] + (V[k + 1] - V[k]) * t)
        out.append(z)
    print(f"  map levels {', '.join(f'{z:.0f}' for z in zs)} m -> {', '.join(f'{z:.0f}' for z in out)} m")
    if land is not None:
        o = land_from_top(U, V, zs, dict(U=Uo, V=Vo, z=out), land)
        Uo, Vo = o["U"], o["V"]
        print(f"  over land: from the {zs[-1]:.0f} m level with z0 {Z0_LAND} m")
    return np.array(Uo), np.array(Vo), out


def main():
    build, job, out = sys.argv[1:4]
    maps_only = "--maps-only" in sys.argv[4:]          # rebuild maps.npz and the map image only (from a saved run)
    os.makedirs(out, exist_ok=True)
    global NEST
    info = json.load(open(os.path.join(build, "case.json")))
    fr, u10 = info["frame"], info["inflow_profile"]["u10"]
    nested = bool(info.get("nested"))
    NEST = "N02" if nested else ""
    wfile = "water_N02.npy" if nested else "water.npy"
    ext_L = info["child"]["L"] if nested else fr["L"]
    ext_W = info["child"]["W"] if nested else fr["W"]
    sx, sy = ("Xc", "Yc") if nested else ("X", "Y")
    print("output files:", sorted(os.path.basename(f) for f in glob.glob(os.path.join(job, "OUTPUT", "*"))))
    res = dict(case=info["case"], direction=info["direction"], u10_inflow=u10, sensors=[], notes=[])

    # ---------------- sensors: instantaneous masks every 2 s
    inst = {mask_number(f): f for f in mask_files(job, av=False)}
    print("instantaneous mask files:", {k: os.path.basename(v) for k, v in inst.items()})
    for s in ([] if maps_only else info["sensors"]):
        m = s.get("mask")
        if m is None or m not in inst:
            print(f"  {s['name']}: no mask output")
            continue
        nc = open_nc(inst[m])
        print(f"  {s['name']} ({os.path.basename(inst[m])}): {describe(nc)}")
        U, V = arr(nc.variables["u"]), arr(nc.variables["v"])        # (time, k, y, x) expected
        while U.ndim < 4:
            U, V = U[None], V[None]
        uc, vc = U[:, :, U.shape[2] // 2, U.shape[3] // 2], V[:, :, V.shape[2] // 2, V.shape[3] // 2]
        spd, _, e, n = geo(uc, vc, fr)
        levels = []
        nt = spd.shape[0]
        blk = max(1, min(nt, 300))                                   # 10-min blocks of 2-s samples
        for k, kk in enumerate(s["ks"][:spd.shape[1]]):
            z = kk * info["dz"] - info["dz"] / 2
            me, mn = np.nanmean(e[:, k]), np.nanmean(n[:, k])
            mean_spd = float(np.nanmean(spd[:, k]))
            gusts = []
            for b0 in range(0, nt - blk + 1, blk):
                seg = spd[b0:b0 + blk, k]
                if np.isfinite(seg).sum() > 10:
                    g3 = np.convolve(np.nan_to_num(seg), np.ones(2) / 2, mode="valid")   # ~3-4 s gust from 2-s samples
                    gusts.append(np.nanmax(g3) / max(np.nanmean(seg), 1e-6))
            levels.append(dict(z=z, speed_ratio=mean_spd / u10,
                               direction=float((math.degrees(math.atan2(-me, -mn)) + 360) % 360),
                               gust_factor=float(np.mean(gusts)) if gusts else None,
                               samples=int(np.isfinite(spd[:, k]).sum())))
        # value at the assumed sensor height: log interpolation in z between model levels
        h = s["height"]
        zs = np.array([l["z"] for l in levels]); rs = np.array([l["speed_ratio"] for l in levels])
        if h <= zs[0]:
            at_h = rs[0] * math.log(h / 0.0005) / math.log(zs[0] / 0.0005)    # over water, z0 ~ 0.5 mm
        else:
            at_h = float(np.interp(math.log(h), np.log(zs), rs))
        k_near = int(np.argmin(np.abs(zs - h)))
        res["sensors"].append(dict(id=s["id"], name=s["name"], height=h, speed_ratio=at_h,
                                   direction=levels[k_near]["direction"], gust_factor=levels[k_near]["gust_factor"],
                                   levels=levels))
        nc.close()

    # ---------------- maps: mask 1 (averaged file if present, else mean of the snapshots)
    av = [f for f in mask_files(job, av=True) if mask_number(f) == 1]
    snap = [f for f in mask_files(job, av=False) if mask_number(f) == 1]
    if av or snap:
        path = av[0] if av else snap[0]
        nc = open_nc(path)
        print("map file:", os.path.basename(path), describe(nc))
        un, vn = ("u_av", "v_av") if av else ("u", "v")
        U, V = arr(nc.variables[un]), arr(nc.variables[vn])
        while U.ndim < 4:
            U, V = U[None], V[None]
        print(f"  {U.shape[0]} time(s) in the map file")
        U, V = np.nanmean(U, axis=0), np.nanmean(V, axis=0)       # time mean
        water = np.load(os.path.join(build, wfile))
        U, V, zlev = at_heights(U, V, float(info["dz"]), land=(water < 0.5) if water.shape == U.shape[1:] else None)
        spd, dirn, _, _ = geo(U, V, fr)
        ratio = spd / u10
        np.savez_compressed(os.path.join(out, "maps.npz"), speed_ratio=ratio.astype(np.float32),
                            direction=dirn.astype(np.float32), water=water.astype(np.float32),
                            heights=np.array(zlev), dx=info["dx"], frame=json.dumps(fr))
        for k, zl in enumerate(zlev):
            r = ratio[k]
            wm = (water > 0.5) & np.isfinite(r)
            if wm.any():
                print(f"  {zl} m above water: speed ratio median {np.nanmedian(r[wm]):.2f}, "
                      f"10-90% {np.nanpercentile(r[wm], 10):.2f}-{np.nanpercentile(r[wm], 90):.2f}")
            lm = (water < 0.5) & np.isfinite(r)
            if lm.any():
                print(f"  {zl} m above land:  speed ratio median {np.nanmedian(r[lm]):.2f}, "
                      f"10-90% {np.nanpercentile(r[lm], 10):.2f}-{np.nanpercentile(r[lm], 90):.2f}")
        try:
            import matplotlib; matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(10, 7))
            im = ax.imshow(np.where(water > 0.5, ratio[0], np.nan), origin="lower", cmap="viridis",
                           extent=[0, ext_L / 1000, 0, ext_W / 1000], vmin=0.3, vmax=1.3)
            ax.contour(np.linspace(0, ext_L / 1000, water.shape[1]), np.linspace(0, ext_W / 1000, water.shape[0]),
                       water, levels=[0.5], colors="k", linewidths=0.5)
            for s in info["sensors"]:
                ax.plot(s[sx] / 1000, s[sy] / 1000, "r^"); ax.annotate(s["name"], (s[sx] / 1000, s[sy] / 1000), fontsize=7)
            plt.colorbar(im, label="speed / inflow wind at 10 m (over water, 10 m up)")
            ax.set_title(f"{info['case']}: wind from {info['direction']} deg - model frame, wind blows left to right")
            fig.savefig(os.path.join(out, "map_10m.png"), dpi=110, bbox_inches="tight")
        except Exception as ex:
            res["notes"].append(f"map image skipped: {ex}")
        nc.close()
    else:
        res["notes"].append("no map output")
    if maps_only:
        return

    if nested:
        rs = [f for f in mask_files(job, av=False, nest="") if mask_number(f) == 1]
        if rs:
            nc = open_nc(rs[0])
            U, V = arr(nc.variables["u"]), arr(nc.variables["v"])
            while U.ndim < 4:
                U, V = U[None], V[None]
            spd, dirn, _, _ = geo(np.nanmean(U, 0), np.nanmean(V, 0), fr)
            np.savez_compressed(os.path.join(out, "maps_root.npz"), speed_ratio=(spd / u10).astype(np.float32),
                                direction=dirn.astype(np.float32), water=np.load(os.path.join(build, "water.npy")).astype(np.float32),
                                dx=info["root"]["dx"], frame=json.dumps(fr))
            print(f"root map saved ({U.shape[0]} snapshots)")
            nc.close()
        else:
            res["notes"].append("no root map output")
    if nested or info.get("regional"):
        try:
            gust_maps(info, build, job, out, res, u10)
        except Exception as ex:
            res["notes"].append(f"gust maps failed: {ex}"); print("gust maps failed:", ex)
    json.dump(res, open(os.path.join(out, "results.json"), "w"), indent=1)
    print(f"\n{info['case']} - wind from {info['direction']} deg; speeds relative to the inflow wind at 10 m")
    print(f"{'sensor':22s}{'height':>7s}{'speed':>7s}{'dir':>6s}{'gust':>6s}   by level (z: ratio/dir)")
    for s in res["sensors"]:
        lv = "  ".join(f"{l['z']:.0f}:{l['speed_ratio']:.2f}/{l['direction']:.0f}" for l in s["levels"])
        g = f"{s['gust_factor']:.2f}" if s["gust_factor"] else "  -"
        nd = s["name"] in SPEED_ONLY          # its measured direction is not used, so the comparison shows none
        if nd:
            lv = "  ".join(f"{l['z']:.0f}:{l['speed_ratio']:.2f}" for l in s["levels"])
        print(f"{s['name']:22s}{s['height']:6.0f}m{s['speed_ratio']:7.2f}{'-' if nd else format(s['direction'], '.0f'):>6s}{g:>6s}   {lv}")
    names = {s["name"]: s for s in res["sensors"]}
    ref = names.get("Tasman Bridge South")
    if ref:
        print("\nrelative to Tasman Bridge South (speed ratio, turning in deg; + = clockwise):")
        for s in res["sensors"]:
            if s is ref:
                continue
            turn = "" if s["name"] in SPEED_ONLY else f"{(s['direction'] - ref['direction'] + 540) % 360 - 180:+5.0f}"
            print(f"  {s['name']:22s} {s['speed_ratio'] / ref['speed_ratio']:5.2f}  {turn}")


if __name__ == "__main__":
    main()
