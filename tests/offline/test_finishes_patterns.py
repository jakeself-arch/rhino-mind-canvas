"""Offline test of siding layouts and meshes (mindcanvas/finishes: patterns, field, solids, styles).
Plain Python 3: python tests/offline/test_finishes_patterns.py"""
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]
from mindcanvas import library
from mindcanvas.finishes import field, patterns, solids, styles, trimplan

lib = library.get()
near = lambda a, b, tol=1e-3: abs(a - b) <= tol
sid = dict((n, styles.siding(styles.record(lib, n))) for n in styles.names(lib, "siding"))
assert len(sid) >= 18, len(sid)


def box_run(L=240.0, left="end", right="end"):
    return field.Run([(0.0, 0.0), (L, 0.0)], [(0.0, -1.0)] * 2, left, right)


# -- layout: pieces cover the run without gaps, boards have the style's face --------------------------
for name, st in sid.items():
    if st["joint"] == "shingle":
        continue
    ps = patterns.pieces(st, 3.0, 111.3, 3.0)
    assert near(ps[0][0], 3.0) and near(ps[-1][1], 111.3), name
    assert all(near(a[1], b[0], 1e-6) for a, b in zip(ps, ps[1:])), name
    T = patterns.projection(st)
    assert near(max(max(p[2], p[3]) for p in ps if p[2] is not None), T), name
    assert all(p[2] is None or min(p[2], p[3]) > 0 for p in ps), name
b = [p for p in patterns.pieces(sid["Shiplap 1x6"], 0, 100, 0) if near(p[2], 0.75)]
assert near(b[0][1] - b[0][0], 5.125) and near(b[1][0] - b[0][0], 5.25)
lap = patterns.pieces(sid["Lap - Bevel 6 in"], 0, 45, 0)
assert len(lap) == 10 and all(near(p[1] - p[0], 4.5) and near(p[2] - p[3], 0.5) for p in lap)
bb = patterns.pieces(sid["Board and Batten 1x10"], 0, 97.5, 0)
bat = [p for p in bb if near(p[2], 1.5)]
assert near(bat[1][1] - bat[1][0], 2.5) and near(bat[1][0] + 1.25, 9.75)
mixed = [round(p[1] - p[0], 3) for p in patterns.pieces(sid["Vertical Shiplap, Mixed Widths"], 0, 60, 0) if near(p[2], 0.75)]
assert mixed[:5] == [5.125, 3.125, 6.875, 3.125, 5.125], mixed
# centered: both ends get the same board, and never a sliver when a wider pair is possible
for name in ("Vertical Shiplap 1x6", "Board and Batten 1x10", "Vertical V-Groove 1x6", "Vertical Slats 2x2"):
    st = sid[name]
    for L in (97.0, 120.0, 131.7, 240.0):
        ps = patterns.pieces(st, 0, L, patterns.centered(st, 0, L))
        m = [(round(L - b, 3), round(L - a, 3), y1, y0) for a, b, y0, y1 in reversed(ps)]
        assert all(near(p[0], q[0], 2e-3) and near(p[1], q[1], 2e-3) for p, q in zip(ps, m)), (name, L)

# -- shingles: joints stay clear of the course below; a longer wall keeps the ones already there --------
for name in ("Shingles 16 in", "Shakes 24 in, Staggered", "Shingles, Wide and Narrow"):
    st = sid[name]
    rows = patterns.shingles(st, 0, 400, 0, 110, 0)
    close = 0
    for lo, hi in zip(rows, rows[1:]):
        jl = [g.u0 for g in lo[1:]]
        for g in hi[1:]:
            close += min(abs(g.u0 - j) for j in jl) < st["offset"] - 1e-6
    n = sum(len(r) for r in rows)
    assert close <= 0.01 * n, (name, close, n)
    longer = patterns.shingles(st, 0, 460, 0, 110, 0)
    for r, s in zip(rows, longer):
        assert all(near(a.u0, b.u0) and near(a.u1, b.u1) for a, b in zip(r[:-3], s)), name
    for r in rows:
        assert near(r[0].u0, 0) and near(r[-1].u1, 400) and min(g.u1 - g.u0 for g in r) > 0.8, name


# -- meshes: closed, outward, right volume ------------------------------------------------------------
def expected(st, region, solid_only=True):
    """Volume by integrating the pieces over the free heights (straight run)."""
    v = 0.0
    if st["direction"] == "vertical":
        ps = patterns.pieces(st, region.u0, region.u1, patterns.centered(st, region.u0, region.u1))
    else:
        ps = patterns.pieces(st, region.z0, region.z1, region.z0)
    N = 1500
    du = (region.u1 - region.u0) / N
    for i in range(N):
        u = region.u0 + (i + 0.5) * du
        z, spans = region.z0, []
        for h in sorted((h for h in region.holes if h[0] < u < h[1]), key=lambda h: h[2]):
            spans.append((z, h[2]))
            z = max(z, h[3])
        spans.append((z, region.top_at(u)))
        for a, b in spans:
            if b <= a:
                continue
            if st["direction"] == "vertical":
                for s0, s1, y0, y1 in ps:
                    if s0 <= u < s1 and y0 is not None:
                        v += (b - a) * (y0 + (y1 - y0) * (u - s0) / (s1 - s0)) * du
            else:
                for s0, s1, y0, y1 in ps:
                    lo, hi = max(s0, a), min(s1, b)
                    if hi > lo and y0 is not None:
                        f = lambda s: y0 + (y1 - y0) * (s - s0) / (s1 - s0)
                        v += (hi - lo) * 0.5 * (f(lo) + f(hi)) * du
    return v


run = box_run()
holes = [(40.0, 76.0, 32.0, 88.0), (120.3, 156.3, -1.0, 84.0), (170.0, 180.0, 40.0, 60.0)]
flat = field.Region(0, 240, 0, 108.0, holes)
gable = field.Region(0, 240, 0, [(0, 108.0), (120, 168.0), (240, 108.0)], holes + [(110, 130, 120, 140)])
print("%-32s %6s %6s %6s %7s" % ("pattern (20 x 9 ft, 3 openings)", "faces", "points", "gable", "ms"))
for name, st in sorted(sid.items()):
    t = time.time()
    S = field.cover(run, flat, st)
    ms = (time.time() - t) * 1000
    G = field.cover(run, gable, st)
    for s, r in ((S, flat), (G, gable)):
        assert s.open_edges() == 0, (name, s.open_edges())
        assert s.volume() > 0, name
        if st["joint"] != "shingle":
            e = expected(st, r)
            assert abs(s.volume() - e) < 0.004 * e, (name, s.volume(), e)
        us = [p[0] for p in s.pts]
        assert min(us) > -1e-6 and max(us) < 240 + 1e-6 and max(p[1] for p in s.pts) < 1e-6
    print("%-32s %6d %6d %6d %7.1f" % (name, len(S.faces), len(S.pts), len(G.faces), ms))
    assert len(S.faces) < 14000, name
    d = field.cover(run, flat, st, lod="schematic")
    assert d.open_edges() == 0 and len(d.faces) < 120

# nothing of the siding is left inside an opening
for name in ("Shiplap 1x6", "Shingles 16 in", "Vertical V-Groove 1x6"):
    S = field.cover(run, flat, sid[name])
    for t in S.triangles():
        c = [sum(S.pts[i][k] for i in t) / 3.0 for k in range(3)]
        assert not any(h[0] + .01 < c[0] < h[1] - .01 and h[2] + .01 < c[2] < h[3] - .01 for h in holes), name

# -- corners: a closed box of four runs, mitered: neighbours share their end points --------------------
def ends(S, u_pt, tol=2.5):
    return set((round(p[0], 3), round(p[1], 3), round(p[2], 3)) for p in S.pts if math.hypot(p[0] - u_pt[0], p[1] - u_pt[1]) < tol)

house = field.Path([(0, 0), (240, 0), (240, 168), (0, 168)], closed=True)
runs = house.runs()
assert len(runs) == 4 and all(r.left == "convex" and r.right == "convex" for r in runs)
for name in ("Lap - Bevel 6 in", "Dutch Lap 1x8", "Shiplap 1x6"):
    st = sid[name]
    A, B = [field.cover(r, field.Region(0, r.length, 0, 108.0), st) for r in runs[:2]]
    assert A.open_edges() == 0 and B.open_edges() == 0
    pa = set(p for p in ends(A, (240, 0)) if near(p[0] - 240, -p[1]))
    pb = set(p for p in ends(B, (240, 0)) if near(p[0] - 240, -p[1]))
    assert pa == pb and len(pa) > 20, (name, len(pa), len(pb))
# an L-shaped plan has one inside corner; vertical boards stay clear of folding over there
ell = field.Path([(0, 0), (240, 0), (240, 100), (120, 100), (120, 200), (0, 200)], closed=True).runs()
assert sorted(r.left for r in ell).count("concave") == 1
for name, st in sid.items():
    for r in ell:
        S = field.cover(r, field.Region(0, r.length, 0, 60.0), st)
        assert S.open_edges() == 0 and S.volume() > 0, (name, r.index)
# odd angles and a curved wall (faceted, smooth points)
odd = field.Path([(0, 0), (100, 0), (150, 80), (90, 160)], closed=False).runs()
arc = [(200 * math.sin(a), 200 - 200 * math.cos(a)) for a in [i * math.radians(6) for i in range(16)]]
bow = field.Path(arc, smooth=range(1, 15)).runs()
assert len(bow) == 1 and len(odd) == 3
for name, st in sid.items():
    for r in odd + bow:
        S = field.cover(r, field.Region(0, r.length, 0, 60.0, [(20, 50, 20, 45)]), st)
        assert S.open_edges() == 0 and S.volume() > 0, (name, r.index)

# -- anything a wall can throw at it: random openings, gables, odd sizes stay watertight ----------------
rng = random.Random(7)
t = time.time()
N = 400
for k in range(N):
    L, H = rng.uniform(4, 400), rng.uniform(4, 130)
    r = box_run(L, rng.choice(["end", "convex", "concave"]), rng.choice(["end", "convex", "concave"]))
    if r.left != "end":
        r.outs[0] = (-1.0 if r.left == "convex" else 1.0, -1.0)
    if r.right != "end":
        r.outs[1] = (1.0 if r.right == "convex" else -1.0, -1.0)
    hs = []
    for _ in range(rng.randint(0, 4)):
        u, z = rng.uniform(3, max(3.1, L - 3)), rng.uniform(-5, H)
        hs.append((u, min(u + rng.uniform(1, 90), max(u + .5, L - 3)), z, z + rng.uniform(1, 90)))
    m = rng.uniform(0.2, 0.8) * L
    top = H if rng.random() < 0.5 else [(0, H), (m, H + rng.uniform(0, 80)), (L, H + rng.choice([0, 1e-4, 3.3]))]
    name = rng.choice(sorted(sid))
    st = dict(sid[name])
    if rng.random() < 0.5:
        st["board"] = [w * rng.uniform(0.7, 1.4) for w in patterns.widths(st)]
    S = field.cover(r, field.Region(0, L, 0, top, hs), st, origin=rng.choice([None, 0.0, -2.2]))
    assert S.open_edges() == 0, (k, name, L, H, hs, top, S.open_edges())
    assert not S.faces or S.volume() > -1e-6, (k, name)
print("%d random walls watertight in %.1f s" % (N, time.time() - t))

# -- styles: bad values are caught with a message, good ones are read ------------------------------------
def bad(**ch):
    try:
        styles.siding(dict(styles.record(lib, ch.pop("base", "Shiplap 1x6")), **ch))
    except styles.StyleError as ex:
        return str(ex)
    raise AssertionError("accepted {}".format(ch))

for ch in ({"board": 0}, {"board": -3}, {"board": "abc"}, {"board": None}, {"board": []}, {"board": float("nan")},
           {"gap": "1/0"}, {"gap": 90}, {"gap_depth": 0.75}, {"thickness": "0"}, {"joint": "batten"}, {"direction": "up"},
           {"base": "Lap - Bevel 6 in", "step": 2}, {"base": "Board and Batten 1x10", "batten": "1/2"},
           {"base": "Shakes 24 in, Staggered", "stagger": 3, "board": 5}, {"base": "Shingles 16 in", "shingle": 4}):
    msg = bad(**ch)
    assert msg and "Traceback" not in msg, msg
assert near(styles.siding({"board": "1'-0\"", "joint": "lap", "step": "1/2"})["board"], 12)

# -- member profiles: ear clipping keeps the area, kerfs included ----------------------------------------
for n, d in lib.data["profiles"].items():
    if d.get("family") != "trim":
        continue
    sh = styles.shape(lib, n, down=max(styles.outline(d), key=lambda p: p[1])[1] <= 0)
    A = sum(abs(solids.area([sh[i] for i in t])) for t in solids.triangulate(sh))
    assert near(A, abs(solids.area(sh)), 1e-6), n
    S = solids.loft(sh, [[(y, a, z) for a, y in sh] for z in (0.0, 10.0)])
    assert S.open_edges() == 0 and near(S.volume(), 10 * A, 1e-4), (n, S.volume(), 10 * A, S.open_edges())

# -- trim plans: every member is a sound solid, and none stands in the opening -------------------------------
O = trimplan.Open
faces = [field.Run([(0, 0), (240, 0)], [(-1, -1), (1, -1)], a, b) for a, b in (("convex", "convex"), ("end", "end"))]
faces.append(field.Run([(0, 0), (240, 0)], [(1, -1), (-1, -1)], "concave", "concave"))
opens = [O(60, 18, 32, 88, (18.4, 31.6, 88.4), id="a", stool=(31.25, 0.75)), O(130, 18, 0, 84, (18.4, 0, 84.4), door=True, id="b"),
         O(222, 8, 40, 60, (8.4, 39.6, 60.4), id="c")]
for name in styles.names(lib, "trim"):
    st = styles.trim(lib, styles.record(lib, name))
    for r in faces:
        P = trimplan.plan(r, 0, 108, st, opens, [(180, 186, 0, 60)])
        assert P.members, name
        for m in P.members:
            S = m.solid
            assert S.open_edges() == 0 and S.volume() > 0, (name, m.role, m.profile)
            us, ys, zs = zip(*[(p[0], -p[1], p[2]) for p in S.pts])
            assert min(zs) > -1e-6 and max(zs) < 108.001 and max(ys) < 6, (name, m.role, m.profile)
            lap = 1.0          # a casing may line the jamb, never cross the opening
            for o in opens:
                assert not (min(us) < o.u < max(us) and min(zs) < o.zt - lap and max(zs) > o.zb + lap), (name, m.role, m.profile)
            if m.role == "base":
                assert not any(min(us) < o.u < max(us) for o in opens if o.door), name
        if st.get("casing") and st["casing"]["window"] == "stool":
            assert sum(m.role == "stool" for m in P.members) == 2, name
print("test_finishes_patterns: OK ({} siding styles)".format(len(sid)))
