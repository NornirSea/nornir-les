#!/usr/bin/env python3
"""Build PALM inputs for one wind direction of a regional run: a single 100 m grid over a whole circle
(e.g. all of south-east Tasmania), turned so the wind blows along +x, for a big cloud machine.

Same inputs as the outer grid of the nested Hobart cases (build_nested.py: LiDAR / Copernicus terrain,
ESA WorldCover roughness, tree canopy, LIST buildings, the Tasman Bridge) and the same tuned set-up per
direction (measured upper winds, stable air where measured). Extra outputs:
  - the wind at every sensor every 2 s (sensor masks)
  - mask 1: 10-min snapshots near the surface for the speed maps
  - a gust map: u, v on the first level every 2 s over the whole grid for the last `gust_window` seconds
  - optionally (`edge_box`, not used by SE Tasmania since 19 Dec 2026) the wind on the edges of a box over the racing water, for a 50 m grid inside it
    later (offline nesting) without running the 100 m grid again

usage:
  build_region.py REGION DIRECTION OUTDIR [--synthetic] [--scale F]
    REGION      key under "regional" in cases/cases.json (e.g. setas)
    DIRECTION   key under that region's "directions" (e.g. NW)
    --synthetic made-up terrain (testing anywhere)
    --scale F   shrink the circle by F (e.g. 0.15) for a quick test of the whole chain
    --end S     run for S seconds instead of end_time (skip and gust window scaled to match)
    --stage pre|main  two-stage run: 'pre' = coarse warm-up (precursor dx/dz/end_time) ending in a 3-D snapshot;
                'main' = the fine run started from it (needs <run>_dynamic made by make_dynamic.py)
writes OUTDIR/<run>_static, <run>_p3d, [<run>_stg], case.json, water.npy
"""
import json, math, os, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs
import build_nested as bn
import ekman

ROOT = bs.ROOT
INFLOW_EDGE, OUTFLOW_EDGE, SIDE_EDGE = 3500.0, 3000.0, 1500.0   # tapered strips outside the circle (m)


def arg(name, default=None):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default


def region_domain(reg, scale, block):
    """Domain length/width (multiples of `block` m) holding the circle plus the tapered edges, and where the
    circle centre sits in it."""
    R = reg["radius"] * scale
    need_L, need_W = 2 * R + INFLOW_EDGE + OUTFLOW_EDGE, 2 * R + 2 * SIDE_EDGE
    L = math.ceil(need_L / block) * block
    W = math.ceil(need_W / block) * block
    Xc = INFLOW_EDGE + R + (L - need_L) / 2
    return L, W, Xc, W / 2, R


GEO_MAX_TURN = 35.0      # deg: above this the measured upper wind is not a plain geostrophic wind (sea breezes etc.)
GEO_MIN_RATIO = 1.5      # upper wind / 10 m wind: below this the surface wind isn't pressure-driven (sea breeze, low-level jet)


def geostrophic(u10, points, max_turn=GEO_MAX_TURN):
    """The large-scale (geostrophic) wind that drives the flow, from a direction's measured profile points
    [height m, speed / u10, direction offset deg (negative = backed from the surface direction)].
    Above the boundary layer the measured wind is taken as geostrophic: its value at the point nearest 1.45 km
    (about 850 hPa) from the ground up to that height, then changing linearly to the 3 km point (thermal wind), constant
    above. Same frame as the inflow profile: 10 m wind along +x, a backed wind has +v. None when the upper wind is
    turned too far from the surface wind, or not clearly stronger than it, to be a simple pressure-driven wind (then the
    run has no rotation)."""
    if not points:
        return None
    pts = sorted(points)
    top = min(pts, key=lambda p: abs(p[0] - 1450.0))
    if abs(top[2]) > max_turn or top[0] < 900.0 or top[1] < GEO_MIN_RATIO:
        return None
    vec = lambda r, d: (u10 * r * math.cos(math.radians(d)), -u10 * r * math.sin(math.radians(d)))
    ug, vg = vec(top[1], top[2])
    g = dict(ug=ug, vg=vg, level=top[0], speed=u10 * top[1], turn=-top[2])
    hi = [p for p in pts if p[0] > top[0] + 500.0]
    if hi and abs(hi[-1][2] - top[2]) <= 60.0:
        u2, v2 = vec(hi[-1][1], hi[-1][2]); dz = hi[-1][0] - top[0]
        g.update(level2=hi[-1][0], dug=(u2 - ug) / dz * 100.0, dvg=(v2 - vg) / dz * 100.0)   # PALM: per 100 m
    return g


def write_namelists(outdir, run, c, root, sr, prof, sensors, reg, box, stage="single"):
    """Single-grid version of build_nested.write_namelists, plus the gust and edge-box masks.
    stage: 'single' = one run from rest; 'pre' = coarse warm-up run that ends with a 3-D snapshot of the flow;
    'main' = the fine run, started from that snapshot (initializing_actions = 'read_from_file')."""
    start = math.ceil((sr["zt_max"] + 400.0) / root.dz) * root.dz
    n, z, d = int(start / root.dz), start, root.dz
    while z < max(start + 1000.0, 2800.0):
        d = min(d * 1.08, 120.0); z += d; n += 1
    nzr = bn.nz16(n + 2)
    if c.get("u10"):
        prof = dict(prof, u10=float(c["u10"]))
    if c.get("profile_points"):
        prof = dict(prof, points=c["profile_points"])
    if c.get("inflow_z0"):                 # roughness the inflow profile is balanced for (eg the sea's, so wind arriving
        prof = dict(prof, z0=float(c["inflow_z0"]))   # from open sea stays steady over open sea)
    end, skip = float(reg["end_time"]), float(reg["skip_time"])
    if stage == "pre":
        end, skip = float(reg["precursor"]["end_time"]), 0.0
    elif stage == "main":
        end, skip = float(reg["main"]["end_time"]), float(reg["main"]["skip_time"])
    if arg("--end"):                       # quick tests: shorter run, same proportions
        f = float(arg("--end")) / end
        end, skip = end * f, skip * f
        reg = dict(reg, gust_window=float(reg.get("gust_window", 1800.0)) * f)
    gust_from = max(skip, end - float(reg.get("gust_window", 1800.0)))
    plines, ek = bn.profile_lines(prof, c.get("turning"))
    if c.get("_settled"):                  # the wind as the model settles to over open sea (settle_profile.py)
        import settle_profile
        plines, ek = settle_profile.lines(c["_settled"], prof["u10"])
        print(f"  inflow: settled sea wind from {c['_settled']} (upper wind {ek['G']:.2f} m/s, surface turned {ek['turn']:+.1f} deg)")
        if c.get("upper_range"):             # (20 Dec 2026) stop before a paid run if the settled upper wind is off target
            lo, hi = c["upper_range"]; rr = ek["G"] / prof["u10"]
            if not lo <= rr <= hi:
                sys.exit(f"settled upper wind is {rr:.2f} x the 10 m wind, outside the wanted {lo}-{hi}: stopping before the run")
            print(f"  upper wind {rr:.2f} x the 10 m wind: inside the wanted {lo}-{hi}")
    geo = None
    if reg.get("coriolis") and not ek and c.get("coriolis", True):
        geo = geostrophic(prof["u10"], prof.get("points"))
        if geo and c.get("geo_scale"):        # tests: a weaker or stronger large-scale push (e.g. so wind arriving from the
            for k in ("ug", "vg", "dug", "dvg", "speed"):   # open sea stays steady over open sea instead of building)
                if k in geo:
                    geo[k] *= float(c["geo_scale"])
    if geo:
        # Earth's rotation plus the large-scale pressure push (the geostrophic wind): over long stretches of land the
        # push keeps replacing what surface drag takes out, and the wind near the ground turns as in the real atmosphere
        sb = c.get("stable")
        rot = ([f"    neutral = .F., omega = {ekman.OMEGA:.6E}, latitude = {reg['centre'][0]:.3f},",
                f"    pt_surface = {sb['pt_surface']:.2f}, pt_vertical_gradient = {sb['gradient']:.3f}, pt_vertical_gradient_level = 0.0,",
                "    bc_pt_b = 'neumann', surface_heatflux = 0.0,"] if sb else
               [f"    neutral = .T., omega = {ekman.OMEGA:.6E}, latitude = {reg['centre'][0]:.3f},"])
        rot.append(f"    ug_surface = {geo['ug']:.3f}, vg_surface = {geo['vg']:.3f},")
        if "level2" in geo:
            rot += [f"    ug_vertical_gradient = {geo['dug']:.4f}, 0.0, ug_vertical_gradient_level = {geo['level']:.1f}, {geo['level2']:.1f},",
                    f"    vg_vertical_gradient = {geo['dvg']:.4f}, 0.0, vg_vertical_gradient_level = {geo['level']:.1f}, {geo['level2']:.1f},"]
    elif ek:
        rot = [f"    neutral = .T., omega = {ekman.OMEGA:.6E}, latitude = {c['turning']['latitude']:.3f},",
               f"    ug_surface = {ek['ug']:.3f}, vg_surface = {ek['vg']:.3f},"]
    elif c.get("stable"):
        sb = c["stable"]
        rot = ["    neutral = .F., omega = 0.0,",
               f"    pt_surface = {sb['pt_surface']:.2f}, pt_vertical_gradient = {sb['gradient']:.3f}, pt_vertical_gradient_level = 0.0,",
               "    bc_pt_b = 'neumann', surface_heatflux = 0.0,"]
    else:
        rot = ["    neutral = .T., omega = 0.0,"]
    if c.get("push") and not geo and not ek:
        # a steady push along the wind in the lowest layer (needs Nornir patch p2: dp_smooth = push below dp_level_b).
        # For shallow winds with no large-scale driver in the model (sea breezes): without it, surface drag wears
        # the wind down over a long fetch even over open sea. dpdx in Pa/m along the wind (negative = pushes it on).
        pu = c["push"]
        rot.append(f"    dp_external = .T., dpdxy = {float(pu['dpdx']):.3E}, 0.0, dp_smooth = .T., dp_level_b = {float(pu['top']):.1f},")
        print(f"  push along the wind: {-float(pu['dpdx']) / 1.2:.2E} m/s2 below {0.5 * float(pu['top']):.0f} m, easing to none at {float(pu['top']):.0f} m")
    out_vars = "'u', 'v', 'w'" + ("" if not c.get("stable") else ", 'theta'")
    R = ["&initialization_parameters",
         f"    nx = {root.nx - 1}, ny = {root.ny - 1}, nz = {nzr},",
         f"    dx = {root.dx}, dy = {root.dx}, dz = {root.dz},",
         f"    dz_stretch_level_start = {start:.1f}, dz_stretch_factor = 1.08, dz_max = 120.0,",
         "    initializing_actions = " + ("'read_from_file'," if stage == "main" else "'set_constant_profiles',"), *plines, *rot,
         "    topography = 'read_from_file',",
         "    psolver = 'multigrid', cycle_mg = 'w', mg_cycles = 2,", "    call_psolver_at_all_substeps = .T.,",
         "    roughness_length = 0.02,",
         "    bc_lr = 'dirichlet/radiation', bc_ns = 'cyclic', bc_uv_t = 'neumann',",
         "    inflow_disturbance_begin = 5, inflow_disturbance_end = 20,",
         f"    outflow_damping_factor = 0.05, outflow_damping_width = {bs.OUTFLOW_FLAT:.1f},",
         f"    rayleigh_damping_height = {start + 300:.1f}, rayleigh_damping_factor = 0.01,",
         "/",
         *(["&plant_canopy_parameters", f"    canopy_mode = 'read_from_file', canopy_drag_coeff = {bn.CD_CANOPY},", "/"] if c.get("_canopy", True) else []),
         *(["&stg_par", f"    boundary_layer_depth = {c['stg']['bl_depth']:.1f},", "/"] if c.get("stg") else []),
         "&runtime_parameters",
         f"    end_time = {end:.1f},",
         "    create_disturbances = .T., dt_disturb = 20.0, disturbance_amplitude = 0.25,",
         f"    disturbance_level_b = {3 * root.dz:.1f}, disturbance_level_t = 600.0,",
         "    dt_run_control = 60.0, dt_dots = 60.0,",
         *(["    ! the flow at the end, to start the fine run from",
            f"    data_output = {out_vars}, dt_do3d = {end:.1f}, skip_time_do3d = 0.0,"] if stage == "pre" else []),
         "    ! mask 1: speed maps, 1-3 levels above the surface (every map_dt s, default 5 min)",
         "    data_output_masks(1,:) = 'u', 'v', 'w',",
         f"    mask_x_loop(1,:) = {root.dx / 2:.1f}, {root.L - root.dx / 2:.1f}, {root.dx:.1f},",
         f"    mask_y_loop(1,:) = {root.dx / 2:.1f}, {root.W - root.dx / 2:.1f}, {root.dx:.1f},",
         "    mask_k_over_surface(1,:) = 1, 2, 3,",
         f"    dt_domask(1) = {float(reg['precursor'].get('map_dt', 1200.0) if stage == 'pre' else reg.get('map_dt', 300.0)):.1f}, skip_time_domask(1) = {skip:.1f},"]
    if stage == "pre":                    # warm-up run: maps only (to check it has settled), no sensors, gusts or box edges
        sensors, box = [], None
        m = 1
    else:
        R += [l.replace(f"skip_time_domask(2) = {skip:.1f}", f"skip_time_domask(2) = {gust_from:.1f}") for l in bn.gust_mask(2, root, skip)]
        m = 2
    for s in sensors:
        if not s["inside"]:
            continue
        m += 1
        xs = ", ".join(f"{s['X'] + o:.1f}" for o in (-root.dx, 0.0, root.dx))
        ys = ", ".join(f"{s['Y'] + o:.1f}" for o in (-root.dx, 0.0, root.dx))
        R += [f"    ! mask {m}: {s['name']}", f"    data_output_masks({m},:) = 'u', 'v', 'w',",
              f"    mask_x({m},:) = {xs},", f"    mask_y({m},:) = {ys},",
              f"    mask_k_over_surface({m},:) = " + ", ".join(str(k) for k in s["ks"]) + ",",
              f"    dt_domask({m}) = 2.0, skip_time_domask({m}) = {skip:.1f},"]
        s["mask"] = m
    edge = None
    if box:
        # the 5 faces of the box (4 sides, 2 grid columns each so values can be interpolated onto a finer grid, and the top)
        x0, x1, y0, y1, top, dt = box["x0"], box["x1"], box["y0"], box["y1"], box["top"], box["dt"]
        zl = f"{root.dz / 2:.1f}, {top:.1f}, {root.dz:.1f}"
        faces = {"west": (f"mask_x({{m}},:) = {x0 - root.dx / 2:.1f}, {x0 + root.dx / 2:.1f},", f"mask_y_loop({{m}},:) = {y0 - root.dx / 2:.1f}, {y1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_z_loop({{m}},:) = {zl},"),
                 "east": (f"mask_x({{m}},:) = {x1 - root.dx / 2:.1f}, {x1 + root.dx / 2:.1f},", f"mask_y_loop({{m}},:) = {y0 - root.dx / 2:.1f}, {y1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_z_loop({{m}},:) = {zl},"),
                 "south": (f"mask_x_loop({{m}},:) = {x0 - root.dx / 2:.1f}, {x1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_y({{m}},:) = {y0 - root.dx / 2:.1f}, {y0 + root.dx / 2:.1f},", f"mask_z_loop({{m}},:) = {zl},"),
                 "north": (f"mask_x_loop({{m}},:) = {x0 - root.dx / 2:.1f}, {x1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_y({{m}},:) = {y1 - root.dx / 2:.1f}, {y1 + root.dx / 2:.1f},", f"mask_z_loop({{m}},:) = {zl},"),
                 "top": (f"mask_x_loop({{m}},:) = {x0 - root.dx / 2:.1f}, {x1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_y_loop({{m}},:) = {y0 - root.dx / 2:.1f}, {y1 + root.dx / 2:.1f}, {root.dx:.1f},", f"mask_z({{m}},:) = {top - root.dz / 2:.1f}, {top + root.dz / 2:.1f},")}
        edge = {}
        for face, lines in faces.items():
            m += 1
            R += [f"    ! mask {m}: edge of the 50 m box, {face}", f"    data_output_masks({m},:) = {out_vars},",
                  *["    " + l.format(m=m) for l in lines], f"    dt_domask({m}) = {dt:.1f}, skip_time_domask({m}) = {skip:.1f},"]
            edge[face] = m
    R.append("/")
    open(os.path.join(outdir, f"{run}_p3d"), "w").write("\n".join(R) + "\n")
    if c.get("stg"):
        us = bn.stg_profiles(os.path.join(outdir, f"{run}_stg"), nzr, root.dz, start, prof["u10"], c["stg"], plines)
        print(f"  synthetic inflow turbulence: u* {us:.2f} m/s, layer {c['stg']['bl_depth']:.0f} m")
    turn = None
    if ek:
        turn = dict(upper_wind=ek["G"], surface_turned_deg=ek["turn"], upper_from=(c["direction"] - ek["turn"]) % 360)
    if geo:
        turn = dict(geostrophic=True, upper_wind=geo["speed"], surface_turned_deg=geo["turn"],
                    upper_from=(c["direction"] - geo["turn"]) % 360, level=geo["level"], level2=geo.get("level2"))
        print(f"  Earth's rotation on: geostrophic wind {geo['speed']:.1f} m/s from {(c['direction'] - geo['turn']) % 360:.0f} deg "
              f"(surface wind turned {geo['turn']:+.0f} deg from it)" + (f", changing to the {geo['level2']:.0f} m value" if 'level2' in geo else ""))
    return dict(nz_root=nzr, root_stretch_start=start, root_top=z, turning=turn, end_time=end, skip_time=skip,
                gust_masks=dict(root=2) if stage != "pre" else {}, gust_from=gust_from, edge_masks=edge, masks=m, stage=stage,
                stretch=dict(dz=root.dz, start=start, factor=1.08, dz_max=120.0, nz=nzr))


def main():
    args = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith("--") and sys.argv[i] not in ("--scale", "--end", "--stage", "--variant", "--settled")]
    stage = arg("--stage", "single")
    synthetic = "--synthetic" in sys.argv
    scale = float(arg("--scale", 1.0))
    region, dname, outdir = args[0], args[1], args[2]
    cfg = json.load(open(os.path.join(ROOT, "cases", "cases.json")))
    reg = cfg["regional"][region]
    c = dict(reg["directions"][dname])
    if arg("--variant"):                   # set-up tests: override settings, e.g. '{"stable": {"gradient": 0.1}, "lai_tree": 1.25}'
        for k, v in json.loads(arg("--variant")).items():
            c[k] = dict(c.get(k) or {}, **v) if isinstance(v, dict) and isinstance(c.get(k), dict) else v
        print(f"  variant settings: {arg('--variant')}")
    c["direction"] = float(c["direction"])
    if arg("--settled"):
        if not c.get("turning"):
            sys.exit("--settled needs the balanced set-up (turning latitude)")
        c["_settled"] = arg("--settled")
    bn.LAI_TREE = c.get("lai_tree", bn.LAI_TREE)
    bn.CD_CANOPY = c.get("cd_canopy", bn.CD_CANOPY)
    dx, dz = reg["dx"], reg["dz"]
    block = reg.get("block_cells", 64) * dx
    L, W, Xc, Yc, Rr = region_domain(reg, scale, block)      # the same domain for the warm-up and the fine run
    if stage == "pre":
        dx, dz = float(reg["precursor"]["dx"]), float(reg["precursor"]["dz"])
    tag = "" if scale == 1.0 else f"_s{int(round(scale * 100))}"
    run = f"{region}_{dname.lower()}{tag}" + ("_pre" if stage == "pre" else "")
    os.makedirs(outdir, exist_ok=True)
    # a shrunken test circle is centred on the Hobart reach (small_test_centre), so the Derwent sensors are inside it
    small = reg.get("small_test_centre") or (reg.get("edge_box") or {}).get("centre")
    cll = reg["centre"] if scale == 1.0 or not small else small
    if c.get("test_centre"):               # set-up tests: a test circle somewhere else (eg over open sea), no 50 m box
        cll = [float(v) for v in c["test_centre"]]
    centre = dict(lat=cll[0], lon=cll[1])
    fr = bs.Frame(dict(direction=c["direction"], length=L, width=W, centre_from_inflow=Xc), centre)
    fr.Yc = Yc
    root = bn.Dom(fr, 0.0, 0.0, L, W, dx, dz)
    print(f"{run}: wind from {c['direction']} deg; circle radius {Rr / 1000:.1f} km; grid {L / 1000:.1f} x {W / 1000:.1f} km at {dx:.0f} m "
          f"({root.nx} x {root.ny} columns)")
    base = bs.Base(fr.en_bbox(), res=reg.get("base_res", 25.0))
    print(f"  base grid {base.nx} x {base.ny} at {base.res:.0f} m")
    layers = bs.synthetic_layers(base, fr) if synthetic else bs.real_layers(base, fr)
    lnz0 = bn.z0_layer(base, fr, synthetic, layers)
    if c.get("z0_scale"):                  # set-up tests: scale the land roughness (water unchanged)
        lnz0 = np.where(layers["water"] > 0.5, lnz0, lnz0 + math.log(float(c["z0_scale"])))
    lon1, lat1 = bs.en_to_ll(base.xmin, base.ymin, fr.lat0, fr.lon0)[::-1]
    lon2, lat2 = bs.en_to_ll(base.xmax, base.ymax, fr.lat0, fr.lon0)[::-1]
    polys = bn.synthetic_buildings(fr) if synthetic else bn.fetch_buildings(fr, (lon1, lat1, lon2, lat2))
    H, chm_pack = bn.building_heights(polys, fr, synthetic)
    if chm_pack is not None:
        bn.list_trees(base, fr, chm_pack, layers)
    E, N, A, large = [], [], [], []
    for (ring, _), h in zip(polys, H):
        e, n, a, ce, cn = bn.poly_metrics(ring, fr)
        E.append(ce); N.append(cn); A.append(a)
        if a >= bn.SMALL_BUILDING:
            ne = max(4, int(math.sqrt(a) / 5))
            ge, gn = np.meshgrid(np.linspace(e.min(), e.max(), ne), np.linspace(n.min(), n.max(), ne))
            inside = bn.Path(np.column_stack([e, n])).contains_points(np.column_stack([ge.ravel(), gn.ravel()]))
            if inside.any():
                large.append((ge.ravel()[inside], gn.ravel()[inside], a, h))
    bld = dict(E=np.array(E), N=np.array(N), A=np.array(A), H=np.asarray(H, float), large=large)
    print(f"  buildings: {len(A)} ({len(large)} large ones spread over their footprints)")
    fl, sr = bn.build_domain(root, base, layers, lnz0, bld, True, chm_pack)
    # outside the circle (beyond the tapered edges) the terrain is real too; nothing to cut
    bn.write_static(os.path.join(outdir, f"{run}_static"), fl, fr, None)
    np.save(os.path.join(outdir, "water.npy"), fl["water"])
    sensors = []
    for s in cfg["sensors"]:
        e, n = bs.ll_to_en(s["lat"], s["lon"], fr.lat0, fr.lon0)
        X, Y = fr.en_to_model(e, n)
        kmax = max(2, int(math.ceil((s["height_range"][1] + dz) / dz)))
        sensors.append(dict(s, X=float(X), Y=float(Y), ks=list(range(1, kmax + 1)),
                            inside=bool(INFLOW_EDGE < X < L - OUTFLOW_EDGE and SIDE_EDGE < Y < W - SIDE_EDGE)))
    box = None
    if reg.get("edge_box") and not c.get("test_centre"):
        eb = reg["edge_box"]
        e, n = bs.ll_to_en(eb["centre"][0], eb["centre"][1], fr.lat0, fr.lon0)
        bX, bY = fr.en_to_model(e, n)
        half = eb["size"] * (1.0 if scale == 1.0 else max(scale, 0.25)) / 2
        snap = lambda v: round(v / dx) * dx
        box = dict(x0=snap(bX - half), x1=snap(bX + half), y0=snap(bY - half), y1=snap(bY + half),
                   top=math.floor(eb["top"] / dz) * dz, dt=eb["dt"])
        if not (INFLOW_EDGE < box["x0"] and box["x1"] < L - OUTFLOW_EDGE and SIDE_EDGE < box["y0"] and box["y1"] < W - SIDE_EDGE):
            sys.exit(f"the 50 m box {box} reaches outside the circle's grid")
    c["_canopy"] = bool(np.asarray(fl["lad"]).any())   # PALM stops if its tree model is on with no trees (eg open-sea tests)
    if not c["_canopy"]:
        print("  no trees, buildings or bridge in the circle: tree model off")
    vert = write_namelists(outdir, run, c, root, sr, reg["inflow_profile"], sensors, reg, box, stage)
    inflow = dict(reg["inflow_profile"], **({"u10": float(c["u10"])} if c.get("u10") else {}))
    info = dict(run=run, case=f"{region}/{dname}", region=region, direction=c["direction"], nested=False, regional=True,
                source="synthetic" if synthetic else "real", scale=scale,
                frame=dict(lat0=fr.lat0, lon0=fr.lon0, L=fr.L, W=fr.W, Xc=fr.Xc, Yc=fr.Yc, xh=fr.xh.tolist(), yh=fr.yh.tolist()),
                root=dict(dx=root.dx, dz=root.dz, nx=root.nx, ny=root.ny), dx=root.dx, dz=root.dz,
                circle=dict(lat=cll[0], lon=cll[1], radius=Rr), edge_box=box,
                stats_root=sr, vertical=vert, sensors=sensors, inflow_profile=inflow, setup=c)
    json.dump(info, open(os.path.join(outdir, "case.json"), "w"), indent=1)
    pts = root.nx * root.ny * vert["nz_root"]
    print(f"  grid {root.nx} x {root.ny} x {vert['nz_root']} = {pts / 1e6:.1f} M points; uniform to {vert['root_stretch_start']:.0f} m, "
          f"top {vert['root_top']:.0f} m; end {vert['end_time']:.0f} s, averaging from {vert['skip_time']:.0f} s, gusts from {vert['gust_from']:.0f} s")
    print(f"  terrain max {sr['zt_max']:.0f} m; LiDAR {sr['lidar_share'] / max(1e-6, 1 - sr['water_share']) * 100:.0f}% of the land; water {sr['water_share'] * 100:.0f}%, "
          f"treed {sr['tree_share'] * 100:.0f}%, building cells {sr['building_cells']}; bridge {sr['bridge']}")
    print(f"  {sum(s['inside'] for s in sensors)} of {len(sensors)} sensors inside; 50 m box {box}; {vert['masks']} masks")
    if not synthetic and scale == 1.0:
        probs = []
        if sr["zt_max"] < 900:
            probs.append(f"terrain max only {sr['zt_max']:.0f} m - kunanyi missing?")
        # 5 m LiDAR covers only part of the region (mostly around Hobart); elsewhere Copernicus 30 m is used,
        # which is plenty for a 100 m grid - reported, not a reason to stop
        if sum(s["inside"] for s in sensors) < len(sensors) - 1:
            probs.append("sensors outside the grid")
        if probs:
            sys.exit("Inputs look wrong: " + "; ".join(probs))


if __name__ == "__main__":
    main()
