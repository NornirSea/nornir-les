#!/usr/bin/env python3
"""Neutral Ekman boundary-layer profile: how the wind turns and strengthens with height.

Solves the steady 1-D boundary layer (Coriolis + pressure gradient + mixing-length turbulence)
over a surface of roughness z0, then returns it in the model frame with the 10 m wind along +x.
The geostrophic (upper) wind is scaled so the 10 m wind is u10.
"""
import math
import numpy as np
from scipy.linalg import solve_banded

OMEGA = 7.292115e-5
KAPPA = 0.4


def _solve(G, z0, f, top=4000.0, n=240, steps=None):
    """Geostrophic wind G along +x. Returns z, u, v at steady state."""
    z = z0 * (top / z0) ** (np.arange(n) / (n - 1))           # log-spaced, z[0] = z0 (u = v = 0)
    lam = 0.00027 * G / abs(f)                                 # Blackadar asymptotic mixing length
    zm = 0.5 * (z[1:] + z[:-1]); dzm = np.diff(z)
    dzc = np.empty(n); dzc[1:-1] = 0.5 * (z[2:] - z[:-2]); dzc[0] = dzc[-1] = 1.0
    l = KAPPA * zm / (1 + KAPPA * zm / lam)
    u = G * np.clip(np.log(z / z0) / np.log(1000 / z0), 0, 1); v = np.zeros(n)
    dt = 0.05 / abs(f)
    steps = steps or int(40 * 2 * math.pi / abs(f) / dt)        # ~40 inertial periods
    for _ in range(steps):
        # Coriolis: rotate the ageostrophic part exactly over dt
        a = f * dt
        du, dv = u - G, v
        u, v = G + du * math.cos(a) + dv * math.sin(a), -du * math.sin(a) + dv * math.cos(a)
        # implicit vertical mixing, K from current shear
        S = np.hypot(np.diff(u), np.diff(v)) / dzm
        K = l ** 2 * np.maximum(S, 1e-6)
        lo = np.zeros(n); di = np.ones(n); up = np.zeros(n)
        cu = dt * K / dzm                                      # flux coefficients at half levels
        di[1:-1] += (cu[1:] + cu[:-1]) / dzc[1:-1]
        up[2:] = -cu[1:] / dzc[1:-1]                            # super-diagonal (shifted for solve_banded)
        lo[:-2] = -cu[:-1] / dzc[1:-1]                          # sub-diagonal
        ab = np.vstack([up, di, lo])
        bu, bv = u.copy(), v.copy()
        bu[0] = bv[0] = 0.0; bu[-1] = G; bv[-1] = 0.0            # ground: no slip at z0; top: geostrophic
        u = solve_banded((1, 1), ab, bu); v = solve_banded((1, 1), ab, bv)
    return z, u, v


def profile(u10, z0, latitude, heights):
    """Wind profile at `heights` in the model frame (10 m wind along +x, speed u10).
    Returns dict(u, v, ug, vg, G, turn) where turn = how far the surface wind is turned
    from the upper wind (deg, + = surface wind direction is clockwise of the upper wind's)."""
    f = 2 * OMEGA * math.sin(math.radians(latitude))
    G = u10 * 2.0
    for _ in range(6):                                          # scale G so |U(10 m)| = u10
        z, u, v = _solve(G, z0, f)
        u10_, v10_ = np.interp(10.0, z, u), np.interp(10.0, z, v)
        s10 = math.hypot(u10_, v10_)
        G *= u10 / s10
        if abs(s10 - u10) < 0.01:
            break
    th = math.atan2(v10_, u10_)                                 # 10 m wind angle (math sense) relative to G
    c, s = math.cos(-th), math.sin(-th)                         # rotate so the 10 m wind lies along +x
    ur, vr = u * c - v * s, u * s + v * c
    ug, vg = G * c, G * s
    h = np.asarray(heights, float)
    U = np.where(h <= z0, 0.0, np.interp(h, z, ur)); V = np.where(h <= z0, 0.0, np.interp(h, z, vr))
    U = np.where(h > z[-1], ug, U); V = np.where(h > z[-1], vg, V)
    # math-sense angle th of the surface wind relative to the upper wind; a compass direction turns the other way
    return dict(u=U, v=V, ug=ug, vg=vg, G=G, turn=-math.degrees(th), z=z, ur=ur, vr=vr)


if __name__ == "__main__":
    hs = [0, 2, 5, 10, 20, 50, 100, 200, 300, 400, 600, 800, 1000, 1500, 2000, 3000, 5000]
    p = profile(8.0, 0.05, -42.88, hs)
    print(f"upper wind {p['G']:.1f} m/s; surface wind turned {p['turn']:+.1f} deg from it (compass, + = clockwise)")
    for h, u, v in zip(hs, p["u"], p["v"]):
        d = math.degrees(math.atan2(v, u))
        print(f"  {h:6.0f} m  speed {math.hypot(u, v):5.2f} m/s  angle from 10 m wind {d:+6.1f} deg (math sense, + = to the left)")
