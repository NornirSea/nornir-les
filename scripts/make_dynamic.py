#!/usr/bin/env python3
"""Make the PALM dynamic driver that starts the fine (100 m) run from the end of the coarse warm-up run.

usage: make_dynamic.py PRE_CASE_JSON PRE_3D_NC MAIN_BUILD_DIR
  PRE_CASE_JSON  case.json of the warm-up run (build_region.py --stage pre)
  PRE_3D_NC      its 3-D output (DATA_3D_NETCDF: u, v, w [, theta] at the end)
  MAIN_BUILD_DIR the fine run's build (build_region.py --stage main); writes <run>_dynamic there

The fields are interpolated linearly in x, y and height onto the fine run's staggered grid (u on x faces, v on
y faces, w on z faces). Inside the coarse run's terrain the column is filled from the first level above it, so
values near the ground are not dragged towards zero; the fine run then blanks its own terrain. The fine grid's
heights are worked out exactly as PALM does (init_grid.f90), so PALM's check (within 0.1 dz) passes."""
import json, math, os, sys
import numpy as np
from netCDF4 import Dataset
from scipy.ndimage import map_coordinates


def palm_levels(dz, start, factor, dz_max, nz):
    """zu(0..nz+1), zw(0..nz+1) as PALM's init_grid builds them (one stretching level, no end level)."""
    s = int((start - dz / 2.0) / dz) * dz + dz / 2.0
    zu = np.zeros(nz + 2); zu[1] = dz / 2.0
    d = dz
    for k in range(2, nz + 2):
        if s <= zu[k - 1]:
            d = min(d * factor, dz_max) if dz < dz_max else max(d * factor, dz_max)
        zu[k] = zu[k - 1] + d
    zw = np.zeros(nz + 2)
    for k in range(1, nz + 1):
        zw[k] = (zu[k] + zu[k + 1]) / 2.0
    zw[nz + 1] = zw[nz] + 2.0 * (zu[nz + 1] - zw[nz])
    return zu, zw


def fill_below(a, fill_mask):
    """a: (z, y, x); fill_mask True where inside terrain or missing: take the first good value above."""
    a = a.copy()
    good = ~fill_mask
    nz = a.shape[0]
    for k in range(nz - 2, -1, -1):          # from the top down: a bad cell takes the value above it
        bad = ~good[k]
        a[k][bad] = a[k + 1][bad]
        good[k] = good[k] | good[k + 1]
    return a


def interp(a, src_z, src_y, src_x, dst_z, dst_y, dst_x):
    """Linear interpolation of a (z, y, x) on a regular x, y grid and any z levels onto dst coordinates."""
    def idx(src, dst):
        i = np.interp(dst, src, np.arange(len(src)))      # clamps outside the range
        return i
    iz, iy, ix = idx(src_z, dst_z), idx(src_y, dst_y), idx(src_x, dst_x)
    out = np.empty((len(dst_z), len(dst_y), len(dst_x)), np.float32)
    # interpolate in x and y on each source level, then in z (memory friendly)
    YY, XX = np.meshgrid(iy, ix, indexing="ij")
    tmp = np.empty((a.shape[0], len(dst_y), len(dst_x)), np.float32)
    for k in range(a.shape[0]):
        tmp[k] = map_coordinates(a[k], [YY, XX], order=1, mode="nearest")
    k0 = np.clip(np.floor(iz).astype(int), 0, a.shape[0] - 1); k1 = np.clip(k0 + 1, 0, a.shape[0] - 1); w = (iz - k0).astype(np.float32)
    for kk in range(len(dst_z)):
        out[kk] = tmp[k0[kk]] * (1 - w[kk]) + tmp[k1[kk]] * w[kk]
    return out


def main():
    pre = json.load(open(sys.argv[1])); nc = Dataset(sys.argv[2]); bdir = sys.argv[3]
    main_ = json.load(open(os.path.join(bdir, "case.json")))
    run = main_["run"]; st = main_["vertical"]["stretch"]
    dx, Nx, Ny = main_["root"]["dx"], main_["root"]["nx"], main_["root"]["ny"]
    zu, zw = palm_levels(st["dz"], st["start"], st["factor"], st["dz_max"], st["nz"])
    nz = st["nz"]
    Z_u, Z_w = zu[1:nz + 1], zw[1:nz]                     # what the file must hold: zu(1:nzt), zw(1:nzt-1)
    x = (np.arange(Nx) + 0.5) * dx; y = (np.arange(Ny) + 0.5) * dx
    xu = np.arange(1, Nx) * dx;      yv = np.arange(1, Ny) * dx
    v = nc.variables
    def coord(*names):
        for n in names:
            if n in v:
                return np.asarray(v[n][:], float)
        raise KeyError(names)
    px, pxu, py, pyv = coord("x"), coord("xu"), coord("y"), coord("yv")
    pzu, pzw = coord("zu_3d", "zu"), coord("zw_3d", "zw")
    t = coord("time"); it = len(t) - 1
    print(f"warm-up snapshot at t = {t[it]:.0f} s; coarse grid {len(px)} x {len(py)} x {len(pzu)}; fine grid {Nx} x {Ny} x {nz}")
    out = Dataset(os.path.join(bdir, f"{run}_dynamic"), "w", format="NETCDF4")
    out.title = "Nornir regional LES: start from the coarse warm-up run"; out.origin_z = 0.0
    for name, vals in (("x", x), ("xu", xu), ("y", y), ("yv", yv), ("z", Z_u), ("zw", Z_w)):
        out.createDimension(name, len(vals)); cv = out.createVariable(name, "f4", (name,)); cv[:] = vals; cv.units = "m"
    jobs = [("init_atmosphere_u", "u", ("z", "y", "xu"), (pzu, py, pxu), (Z_u, y, xu)),
            ("init_atmosphere_v", "v", ("z", "yv", "x"), (pzu, pyv, px), (Z_u, yv, x)),
            ("init_atmosphere_w", "w", ("zw", "y", "x"), (pzw, py, px), (Z_w, y, x))]
    if "theta" in v:
        jobs.append(("init_atmosphere_pt", "theta", ("z", "y", "x"), (pzu, py, px), (Z_u, y, x)))
    for oname, iname, dims, src, dst in jobs:
        a = np.ma.filled(np.ma.asarray(v[iname][it]), np.nan).astype(np.float32)   # (z, y, x) incl. k = 0
        sz = src[0]
        if a.shape[0] == len(sz) + 1:            # some PALM outputs include k = 0 at z = 0
            sz = np.concatenate([[0.0], sz])
        bad = ~np.isfinite(a) | (np.abs(a) > 1e5) | (a <= -9000.0)      # PALM's fill value is -9999
        if iname in ("u", "v", "w"):
            bad |= (a == 0.0)                     # PALM writes 0 inside terrain
        if iname == "w":
            a = np.where(bad, 0.0, a); bad[:] = False
        a = fill_below(np.where(bad, np.nan, a), bad)
        a = np.where(np.isfinite(a), a, 0.0).astype(np.float32)
        f = interp(a, sz, src[1], src[2], *dst)
        ov = out.createVariable(oname, "f4", dims, fill_value=np.float32(-9999.0)); ov.lod = np.int32(2); ov[:] = f
        print(f"  {oname}: {f.shape}, mean {np.nanmean(f):.2f}, min {np.nanmin(f):.2f}, max {np.nanmax(f):.2f}")
    out.close(); nc.close()
    print(f"wrote {run}_dynamic")


if __name__ == "__main__":
    main()
