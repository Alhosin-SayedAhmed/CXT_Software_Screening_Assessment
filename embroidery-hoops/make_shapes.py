"""
Two-half hoops (flower frame or heart frame) with ANY inner opening shape and size.

  openings : round, oval (taller than wide), square (rounded corners), heart
  sizes    : 30, 40, 60, 80, 100 mm  = width of the fabric opening
  designs  : flower = two identical halves with petals + flowers/leaves/wavy line
             heart  = two identical puffy heart halves decorated with hearts
  same system everywhere: halves print flat (decoration up), 3 recessed pin holes, separate pins,
  snap ring whose bead clicks into a groove split at the mating plane, no supports.

The rim, ring, groove and the bore all follow the opening shape: they are sweeps of a 2D (offset, z)
profile along the opening curve (normal offsets), so every shape keeps the same snap fit.
"""
import math, os, sys
import numpy as np
import shapely
from manifold3d import Manifold, CrossSection
from shapely.geometry import Point, Polygon, LinearRing, box
from shapely.geometry.polygon import orient
from shapely.affinity import translate as T, rotate as R
from shapely.ops import unary_union
import trimesh
import make_hoops_v2 as v2
import make_hoops_split as fs
import make_heart_puffy as hp
import make_heart_round as hr
from make_heart_hoops import resample, normals, heart_curve, sweep, ray_outline, centre_line_y
from make_hoops_v2 import loft, fillet_pts, to_cs, to_tm, mini_flower, leaf_pair

SHAPES = ["round", "oval", "square", "heart"]
SIZES = [30, 40, 60, 80, 100]
DESIGNS = ["flower", "heart"]
OVAL_K = 1.3                      # oval height = 1.3 x width
G, RW, RT, PH = v2.FABRIC_GAP, v2.RIM_WIDTH, fs.RH, fs.PH
# thickness profiles: "normal" (rim 7.2 mm total) and "thin" (rim 5.2 mm total, thinner petals / dome)
PROFILES = {
    "normal": dict(RT=3.6, PH=1.2, F_PLATE=0.9, F_RIM=1.2, PIN_DEPTH=2.4, SUFFIX="",
                   DOME=(0.6, 3.4, 13.0, 2.0, 11.0), DECO=0.5),
    "thin":   dict(RT=2.6, PH=0.9, F_PLATE=0.6, F_RIM=1.0, PIN_DEPTH=1.6, SUFFIX="_thin",
                   DOME=(0.5, 2.3, 10.0, 1.4, 8.0), DECO=0.4),
}
PROFILE = PROFILES["normal"]
def use_profile(name):
    """Switch every thickness-related setting (also the pin depth used by the shared pins/holes)."""
    global RT, PH, PROFILE
    PROFILE = PROFILES[name]
    RT, PH = PROFILE["RT"], PROFILE["PH"]
    fs.PIN_DEPTH = PROFILE["PIN_DEPTH"]
D_RIM = G + RW                    # rim outer offset from the ring's outer surface
SIZE_SETS = {
    "regular": dict(RING_WALL=3.5, RW=5.0, PETAL_OFF=3.5, N_PETALS=12, PETAL_K=0.60, HEART_MARGIN=3.0,
                    HANG_D=4.0, PIN_D=2.5, PIN_HOLE=2.6, PIN_OFF=0.0, TAG="", FLOWER_K=1.05, FLOWER_OUT=0.30, FIT=False, EDGE_M=0.9, RIM_M=0.9),
    # 30 / 40 mm: thinner ring wall, narrower rim, petals tight to the rim, 14 small petals,
    # narrow heart border, smaller pins (1.8 mm) and hanging hole -> about a quarter smaller outside
    "compact": dict(RING_WALL=2.2, RW=4.2, PETAL_OFF=0.6, N_PETALS=14, PETAL_K=0.55, HEART_MARGIN=1.5,
                    HANG_D=2.6, PIN_D=1.8, PIN_HOLE=1.9, PIN_OFF=0.4, TAG="_small", FLOWER_K=0.82, FLOWER_OUT=0.10, FIT=True, EDGE_M=0.3, RIM_M=0.4),
}
SIZESET = SIZE_SETS["regular"]
def use_size(D):
    """Apply the size set for opening size D (compact for 30/40 mm)."""
    global SIZESET, RW, D_RIM, PETAL_K, HEART_MARGIN
    SIZESET = SIZE_SETS["compact" if D <= 40 else "regular"]
    RW = SIZESET["RW"]; D_RIM = G + RW
    PETAL_K = SIZESET["PETAL_K"]; HEART_MARGIN = SIZESET["HEART_MARGIN"]
    fs.PIN_D, fs.PIN_HOLE = SIZESET["PIN_D"], SIZESET["PIN_HOLE"]
def pin_offset():
    return G + RW / 2 + SIZESET["PIN_OFF"]             # pin centre line inside the rim (clear of the groove)
N = 720
PETAL_K = 0.60                    # petal size: petals overlap so a small flower fits in every gap

# ---------------------------------------------------------------- opening curve (= ring outer surface)
def opening(shape, D):
    use_size(D)
    W = D + 2 * SIZESET["RING_WALL"]
    if shape == "heart":
        base, P, Nn, L = heart_curve(W, None, 6.5, 5.0)       # dip rounding > rim offset, tip > ring wall
        P = symmetric(P)
        return Polygon(P), P, normals(P), L
    if shape == "round":
        poly = Point(0, 0).buffer(W / 2, 360)
    elif shape == "oval":
        t = np.linspace(0, 2 * math.pi, 720, endpoint=False)
        poly = Polygon(np.c_[W / 2 * np.cos(t), OVAL_K * W / 2 * np.sin(t)])
    elif shape == "square":
        rc = max(6.0, 0.16 * W)
        poly = box(-W / 2, -W / 2, W / 2, W / 2).buffer(-rc, 64).buffer(rc, 64)
    poly = shapely.segmentize(orient(poly, 1.0), 0.25)        # dense points so the top centre is found exactly
    P, L = resample(poly.exterior.coords, N)
    P = symmetric(P)
    return Polygon(P), P, normals(P), L

def symmetric(P):
    """Make the curve exactly mirror-symmetric about the Y axis (sample 0 is the top centre),
    so the turned-over half lines up perfectly (pins, holes, rim)."""
    n = len(P)
    mirror = P[(-np.arange(n)) % n] * np.array([-1.0, 1.0])
    Q = (P + mirror) / 2
    Q[0, 0] = 0.0
    if n % 2 == 0: Q[n // 2, 0] = 0.0
    return Q

def offset(P, Nn, d):
    return Polygon(P + d * Nn)

def rim_profile(top, f=1.2, arc=8):
    prof = [(G, 0.0), (D_RIM, 0.0)]
    for a in np.linspace(0, math.pi / 2, arc + 1):
        prof.append((D_RIM - f + f * math.cos(a), top - f + f * math.sin(a)))
    for a in np.linspace(math.pi / 2, math.pi, arc + 1)[1:]:
        prof.append((G + f + f * math.cos(a), top - f + f * math.sin(a)))
    return prof

def ring(shape, D):
    base, P, Nn, L = opening(shape, D)
    c, H, b = v2.RING_CHAMF, 2 * RT, v2.BEAD
    m = H / 2
    w = SIZESET["RING_WALL"]
    prof = [(-w, 0), (-c, 0), (0, c), (0, m - 2 * b), (b, m - b), (b, m + b), (0, m + 2 * b),
            (0, H - c), (-c, H), (-w, H)]
    return sweep(P, Nn, prof)

def common_cuts(body, P, Nn, hole_c):
    """bore, hanging hole, half of the snap groove at the mating face, 3 recessed pin holes."""
    body = body - Manifold.extrude(to_cs(offset(P, Nn, G)), 40).translate([0, 0, -1])
    body = body - Manifold.cylinder(40, SIZESET["HANG_D"] / 2, SIZESET["HANG_D"] / 2, 32).translate([hole_c[0], hole_c[1], -1])
    Gr = v2.GROOVE
    body = body - sweep(P, Nn, [(G - 0.2, -Gr - 0.5), (G + Gr, -0.3), (G + Gr, 0.3), (G - 0.2, Gr + 0.5)])
    mid = P + pin_offset() * Nn                       # pins on the rim centre line at 1/6, 1/2, 5/6 (symmetric)
    for frac in (1 / 6, 1 / 2, 5 / 6):
        x, y = mid[int(round(frac * len(mid))) % len(mid)]
        body = body - Manifold.cylinder(fs.PIN_DEPTH + 1, fs.PIN_HOLE / 2, fs.PIN_HOLE / 2, 32).translate([x, y, -1])
    return body

def pin_positions(shape, D):
    base, P, Nn, L = opening(shape, D)
    mid = P + pin_offset() * Nn
    return [tuple(mid[int(round(f * len(mid))) % len(mid)]) for f in (1 / 6, 1 / 2, 5 / 6)]

def star_outline(poly):
    minx, miny, maxx, maxy = poly.bounds
    for cy in [(miny + maxy) / 2, (miny + maxy) / 2 - 0.08 * (maxy - miny), poly.centroid.y, 0.0]:
        try:
            return ray_outline(poly, (0.0, cy)), (0.0, cy)
        except AssertionError:
            continue
    raise RuntimeError("outline not star-shaped")

# ---------------------------------------------------------------- flower half
def flower_half(shape, D):
    base, P, Nn, L = opening(shape, D)
    rim_out = base.buffer(D_RIM, 64)
    d_sc = D_RIM + SIZESET["PETAL_OFF"]
    sc_poly = orient(base.buffer(d_sc, 64), 1.0)
    S, Ls = resample(sc_poly.exterior.coords, 2400)
    S = symmetric(S)
    SN = normals(S)
    n_p = SIZESET["N_PETALS"]
    idx = (np.arange(n_p) * len(S) / n_p).astype(int)
    rp = PETAL_K * 0.989 * Ls / n_p
    outline = unary_union([sc_poly] + [Point(*S[i]).buffer(rp, 64) for i in idx])
    if outline.geom_type != "Polygon":                     # drop tiny slivers, keep the flower
        outline = max(outline.geoms, key=lambda g: g.area)
    outline = Polygon(outline.exterior)
    out, ctr = star_outline(outline)
    Rtip = np.linalg.norm(out, axis=1).max()
    F = PROFILE["F_PLATE"]
    plate = loft(out, [(0.0, 1.0)] + [(PH - F + dz, 1 - ins / Rtip) for dz, ins in fillet_pts(F)]).translate([ctr[0], ctr[1], 0])
    body = plate + sweep(P, Nn, rim_profile(RT, PROFILE["F_RIM"]))
    hole_c = tuple(S[idx[0]])
    body = common_cuts(body, P, Nn, hole_c)
    # decoration
    hole = Point(*hole_c).buffer(SIZESET["HANG_D"] / 2 + 1.2, 24)
    plate_face = outline.buffer(-(F + SIZESET["EDGE_M"])).difference(rim_out.buffer(SIZESET["RIM_M"], 64)).difference(hole)
    e = PROFILE["F_RIM"] + 0.4
    rim_face = base.buffer(D_RIM - e, 64).difference(offset(P, Nn, G + e))
    shapes_ = []
    for k, i in enumerate(idx):
        a = math.atan2(SN[i, 1], SN[i, 0])
        if k:
            if SIZESET["FIT"]:     # small frames: flower sized and centred in the free band of the petal
                lo = SIZESET["RIM_M"] - SIZESET["PETAL_OFF"]; hi = rp - (F + SIZESET["EDGE_M"])
                fsz = min(SIZESET["FLOWER_K"] * rp, 0.96 * (hi - lo) / 1.14)
                shapes_.append(mini_flower(*(S[i] + (lo + hi) / 2 * SN[i]), fsz, a))
            else:
                shapes_.append(mini_flower(*(S[i] + SIZESET["FLOWER_OUT"] * rp * SN[i]), SIZESET["FLOWER_K"] * rp, a))
        j = (i + len(S) // (2 * n_p)) % len(S)
        # small flower in every gap between two petals (more flowers, also on small frames):
        # the overlapping petals leave a band from the rim (inside) to the petal crossing (outside)
        ov = math.sqrt(max(rp ** 2 - (Ls / n_p / 2) ** 2, 0.0))      # how far the petal crossing sits outside S
        lo, hi = -(SIZESET["PETAL_OFF"] - SIZESET["RIM_M"]), ov - (F + SIZESET["EDGE_M"])
        if hi - lo > 3.0:
            sz = min(0.62 * rp, 0.92 * (hi - lo) / 1.14)
            shapes_.append(mini_flower(*(S[j] + SN[j] * (lo + hi) / 2), sz, math.atan2(SN[j, 1], SN[j, 0]) + math.pi / 5))
    clean = lambda g: unary_union([x for x in getattr(g, "geoms", [g]) if x.area > 1.0]).simplify(0.03)
    pf = clean(unary_union(shapes_).intersection(plate_face))
    n_w = max(10, int(round(L / 12.0)))
    s_ = np.linspace(0, 2 * math.pi * n_w, len(P), endpoint=False)
    wave = LinearRing(P + (G + RW / 2 + 0.9 * np.sin(s_))[:, None] * Nn).buffer(0.5, 4)
    rf = clean(wave.intersection(rim_face))
    if not pf.is_empty: body = body + Manifold.extrude(to_cs(pf), v2.TEX_H + 0.05).translate([0, 0, PH - 0.05])
    if not rf.is_empty: body = body + Manifold.extrude(to_cs(rf), v2.TEX_H + 0.05).translate([0, 0, RT - 0.05])
    flower_half.footprint = outline
    return body

# ---------------------------------------------------------------- heart half
def outer_heart_around(target):
    """Smallest classic heart (fuller proportions) that contains the polygon `target`."""
    hr.LOBE_K, hr.TIP_RATIO = 0.45, 1.95
    minx, miny, maxx, maxy = target.bounds
    rl0 = max(maxx - minx, maxy - miny) / 2.6 / 1.0
    for rl in np.arange(rl0 * 0.8, rl0 * 3, 0.4):
        h = hr.classic_heart(rl)
        hb = h.bounds
        # vertical placements that could fit, best clearance first
        best = None
        for dy in np.arange((maxy - hb[3]) , (miny - hb[1]) + 0.01, 0.5) if (miny - hb[1]) >= (maxy - hb[3]) else []:
            hh = T(h, 0, dy)
            if hh.contains(target):
                c = hh.exterior.distance(target)
                if best is None or c > best[0]: best = (c, hh)
        if best: return orient(best[1], 1.0), rl
    raise RuntimeError("no heart found")

HEART_MARGIN = 3.0
def heart_half(shape, D):
    base, P, Nn, L = opening(shape, D)
    rim_out = base.buffer(D_RIM, 64)
    heart, rl = outer_heart_around(rim_out.buffer(HEART_MARGIN, 64))
    out, ctr = star_outline(heart)
    hp.Z_EDGE, hp.Z_PEAK, hp.EDGE_W, hp.Z_RIMJOIN, hp.INNER_W = PROFILE["DOME"]
    hp.heightfield_solid.rim_poly = rim_out
    outer = loft(out, [(0.0, 1.0), (20.0, 1.0)]).translate([ctr[0], ctr[1], 0])
    body = (outer ^ hp.heightfield_solid(heart, False)) + sweep(P, Nn, rim_profile(RT, 1.2))
    off = (G + D_RIM + HEART_MARGIN) / 2 if SIZESET is SIZE_SETS["compact"] else G + RW / 2 + 1.5
    hole_c = tuple(P[0] + off * Nn[0])                 # top of the rim (compact: centred between bore and heart edge)
    hole = Point(*hole_c).buffer(SIZESET["HANG_D"] / 2 + 1.4, 24)
    clean = lambda g: unary_union([x for x in getattr(g, "geoms", [g]) if x.area > 1.0]).simplify(0.03)
    pf = clean(hp.rich_decoration(heart, None, hole, rl, rim_poly=rim_out))
    if not pf.is_empty:
        body = body + (Manifold.extrude(to_cs(pf), 20.0) ^ hp.heightfield_solid(heart, False, lift=PROFILE["DECO"]))
    body = common_cuts(body, P, Nn, hole_c)
    heart_half.footprint = heart
    return body

# ---------------------------------------------------------------- packing on the A1 bed
def pack(items, BED=256.0, M=3.0, step=4.0):
    """items: [(name, mesh, footprint polygon)] -> list of plates [(name, mesh, dx, dy, rot)]"""
    plates = []
    for name, mesh, fp in items:
        placed = False
        for plate in plates:
            for rot in (0, 180):
                f = R(fp, rot, origin=(0, 0))
                b = f.bounds
                for y in np.arange(M - b[1], BED - M - b[3] + 1e-6, step):
                    for x in np.arange(M - b[0], BED - M - b[2] + 1e-6, step):
                        g = T(f, x, y)
                        if all(g.buffer(2).disjoint(o) for o in plate["occ"]):
                            plate["occ"].append(g); plate["items"].append((name, mesh, x, y, rot)); placed = True
                            break
                    if placed: break
                if placed: break
            if placed: break
        if not placed:
            b = fp.bounds
            x, y = M - b[0], M - b[1]
            assert b[2] - b[0] <= BED - 2 * M and b[3] - b[1] <= BED - 2 * M, (name, b)
            plates.append({"occ": [T(fp, x, y)], "items": [(name, mesh, x, y, 0)]})
    return [p["items"] for p in plates]

def build(design, shape, D, out):
    half = flower_half if design == "flower" else heart_half
    m = half(shape, D)
    assert m.status().name == "NoError" and len(m.decompose()) == 1, (design, shape, D, "not one solid")
    th = to_tm(m); assert th.is_watertight
    rname = os.path.join(out, f"shp_ring_{shape}_{D}mm{PROFILE["SUFFIX"]}.stl")
    if not os.path.exists(rname):
        to_tm(ring(shape, D)).export(rname)
    tr = trimesh.load(rname, process=False)
    pname = os.path.join(out, f"split_pins{PROFILE["SUFFIX"]}{SIZESET["TAG"]}.stl")
    if not os.path.exists(pname):
        to_tm(fs.pins()).export(pname)
    tp = trimesh.load(pname, process=False)
    th.export(os.path.join(out, f"shp_{design}_{shape}_{D}mm{PROFILE["SUFFIX"]}_half.stl"))
    fp = half.footprint
    ring_fp = shapely.MultiPoint(np.asarray(tr.vertices)[:, :2]).convex_hull
    pins_fp = box(*tp.bounds[0][:2], *tp.bounds[1][:2])
    plates = pack([("half_1", th, fp), ("half_2", th, fp), ("ring", tr, ring_fp), ("pins", tp, pins_fp)])
    for k, items in enumerate(plates, 1):
        sc = trimesh.Scene()
        for name, mesh, x, y, rot in items:
            mm = mesh.copy()
            if rot: mm.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot), [0, 0, 1]))
            sc.add_geometry(mm.apply_translation([x - 128, y - 128, 0]), node_name=name)
        sc.export(os.path.join(out, f"shp_{design}_{shape}_{D}mm{PROFILE["SUFFIX"]}_plate_{k}.3mf"))
    # ONE STL with every part (both halves, ring, pins) laid out like the plates; extra plates sit next
    # to the first one (in Bambu Studio: Split to objects, then Arrange)
    allparts = []
    for k, items in enumerate(plates):
        for name, mesh, x, y, rot in items:
            mm = mesh.copy()
            if rot: mm.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot), [0, 0, 1]))
            allparts.append(mm.apply_translation([x - 128 + k * 262, y - 128, 0]))
    trimesh.util.concatenate(allparts).export(os.path.join(out, f"shp_{design}_{shape}_{D}mm{PROFILE["SUFFIX"]}_all.stl"))
    e = th.bounds[1] - th.bounds[0]
    return f"{design:6s} {shape:6s} {D:3d}mm {PROFILE['SUFFIX'] or 'normal':6s}  {e[0]:.0f} x {e[1]:.0f} mm  plates {len(plates)}"

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stl"); os.makedirs(out, exist_ok=True)
    designs = [a[2:] for a in sys.argv[1:] if a.startswith("d:")] or DESIGNS      # e.g. d:flower
    shapes = [a[2:] for a in sys.argv[1:] if a.startswith("s:")] or SHAPES       # e.g. s:oval
    sizes = [int(a) for a in sys.argv[1:] if a.isdigit()] or SIZES
    use_profile("thin" if "thin" in sys.argv[1:] else "normal")
    for design in designs:
        for shape in shapes:
            for D in sizes:
                print(build(design, shape, D, out), flush=True)
