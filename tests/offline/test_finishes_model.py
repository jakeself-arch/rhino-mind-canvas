"""Offline test of siding and trim on walls: corners between walls, walls that end on others, openings, gables,
styles changed / picked / detached, and what happens when an edit fails (tests/offline/finishdoc.py).
Plain Python 3: python tests/offline/test_finishes_model.py"""
import math
import time

import finishdoc as fd

doc, lib = fd.install()
import System
from mindcanvas import engine, match, meta
from mindcanvas.finishes import build, edit, face, field, picture, preview, styles
from mindcanvas.joins import find
from mindcanvas.kinds import wall as wallkind
from mindcanvas.openings import core

near = lambda a, b, tol=0.01: abs(a - b) <= tol
get = lambda i: doc.Objects.FindId(i)
extras = lambda i: meta.params(get(i)).get("extras")


def ctx_of(i):
    o = get(i)
    return wallkind.make_context(doc, lib, o, meta.get(o, meta.ASSEMBLY), meta.params(o))


def sound(i):
    fs = fd.finishes(doc, i)
    for S, x in fs:
        assert S.open_edges() == 0 and S.volume() > 0, x
    return fs


def corner_points(i, xy, tol=1.2):
    """Points of a wall's siding on a corner's miter line, rounded."""
    out = set()
    for S, x in fd.finishes(doc, i, "siding|exterior"):
        out |= set(tuple(round(c, 3) for c in p) for p in S.pts if math.hypot(p[0] - xy[0], p[1] - xy[1]) < tol)
    return out


# a 20 x 14 ft house of four walls drawn on the inside face (exterior left), with a partition in the middle
a = fd.add_wall(doc, lib, (0, 0), (0, 14))
b = fd.add_wall(doc, lib, (0, 14), (20, 14))
c = fd.add_wall(doc, lib, (20, 14), (20, 0))
d = fd.add_wall(doc, lib, (20, 0), (0, 0))
t = fd.add_wall(doc, lib, (10, 0), (10, 14), assembly=fd.PART)
house = (a, b, c, d)
win = fd.add_opening(doc, lib, b, "Window - Casement", 60)
door = fd.add_opening(doc, lib, b, "Door - Wood Flush", 180)
OUT = [(i, "exterior") for i in house]

# -- siding on the house --------------------------------------------------------------------------------------
r = edit.apply(doc, lib, OUT, "Lap - Bevel 6 in")
assert r.walls == 4 and not r.warnings, r.warnings
assert doc.records[-1] == "Mind Canvas: siding" and doc.open is None
back = 7.21875                       # behind the fiber cement: 3/4 gap, WRB, sheathing, studs, gypsum
for i in house:
    fs = sound(i)
    assert len(fs) == 1 and fs[0][1]["mc.x.finish"] == "siding|exterior"
    # the wall's own cladding made room for it
    assert not [o for o in meta.parts_of(doc, i) if meta.get(o, meta.LAYER) == "Siding" and not meta.get(o, "mc.x.finish")]
# the four outside corners: both walls end on the same points
for i, j, xy in ((a, b, (-back, 168 + back)), (b, c, (240 + back, 168 + back)), (c, d, (240 + back, -back)), (d, a, (-back, -back))):
    on = lambda P, xy=xy: set(p for p in P if near(abs(p[0] - xy[0]), abs(p[1] - xy[1]), 1e-3))
    P, Q = on(corner_points(i, xy)), on(corner_points(j, xy))
    # (a wall with openings has extra points on the same edge, at the heights of the openings)
    extra = set(p[2] for p in P ^ Q)
    assert len(P & Q) > 60 and extra <= {31.625, 84.375, 85.375, 88.375, 96.375}, (len(P), len(Q), extra)
# the openings are left out: 3/8 clear around the units
S = fd.finishes(doc, b)[0][0]
F = face.of(ctx_of(b), "exterior")
run = F.runs[0]
w = core.merged_type(lib, "Window - Casement")
for o in F.opens[0]:
    hw, z0, z1 = o.clear
    for f in S.faces:
        u = sum(run.project(*S.pts[k][:2])[0] for k in f) / len(f)
        z = sum(S.pts[k][2] for k in f) / len(f)
        assert not (abs(u - o.u) < hw - 0.01 and max(z0, 0) + 0.01 < z < z1 - 0.01), "siding inside an opening"
print("house: siding corners meet, openings clear")

# -- a partition splits the interior faces into two inside corners ---------------------------------------------
F = face.of(ctx_of(b), "interior")
assert [(q.left, q.right) for q in F.runs] == [("concave", "concave")] * 2
assert near(F.runs[0].pts[-1][0], 117.75) and near(F.runs[1].pts[0][0], 122.25)
r = edit.apply(doc, lib, [(i, "interior") for i in house] + [(t, "interior"), (t, "exterior")], "Craftsman")
assert r.walls == 5 and not r.warnings, r.warnings
for i in house + (t,):
    assert any(x["mc.x.finish"] == "trimset|interior" for _, x in sound(i))
# base of wall b left of the partition and base of the partition's face share their miter
low = lambda i, tag, xy: set(tuple(round(v, 3) for v in p) for S, x in fd.finishes(doc, i, tag) if x["mc.x.profile"] == "Trim - Flat 1x8"
                             for p in S.pts if near(abs(p[0] - xy[0]), abs(p[1] - xy[1]), 1e-3) and math.hypot(p[0] - xy[0], p[1] - xy[1]) < 1.2)
P, Q = low(b, "trimset|interior", (117.75, 168.0)), low(t, "trimset|exterior", (117.75, 168.0))
assert P == Q and len(P) >= 4, (P, Q)
# lower walls that end on a face leave a hole instead
k = fd.add_wall(doc, lib, (15, 7), (15, 14), assembly=fd.PART, height=48)
F = face.of(ctx_of(b), "interior")
assert len(F.runs) == 2 and len(F.holes[1]) == 1 and near(F.holes[1][0][3], 48), F.holes
engine.build(doc, b, lib)
sound(b)
doc.Objects.Delete(get(k), True)
engine.build(doc, b, lib)
print("partition: inside corners meet, a low wall leaves a hole")

# -- trim and siding together --------------------------------------------------------------------------------------
fd.BUILDS[:] = []
r = edit.apply(doc, lib, OUT, "Exterior - Flat 5/4")
assert r.walls == 4 and not r.warnings
ctx = ctx_of(b)
L = build.layout(ctx, "exterior")
P = L.plans[0]
assert near(P.lo, 7.75) and near(P.hi, 102.5) and near(P.u0, 3.5)
reg = build.region(L, 0, L.zones[0])
assert reg.z0 == P.lo and reg.u0 == P.u0 and len(reg.holes) > 2
for i in house:
    sound(i)
# corner boards: the two walls' boards meet at the edge
E = {}
for i in (a, b):
    E[i] = set(tuple(round(v, 3) for v in p) for S, x in fd.finishes(doc, i, "trimset|exterior") if near(float(x["mc.x.length"]), 94.75)
               for p in S.pts if near(p[0] + back, -(p[1] - 168 - back), 1e-3) and near(p[2], P.hi, 0.01))
assert E[a] & E[b], E

# -- a restyle touches only the finishes ------------------------------------------------------------------------------
fd.BUILDS[:] = []
gyp = [str(o.Id) for o in meta.parts_of(doc, a) if meta.get(o, meta.LAYER) == "Gypsum"]
r = edit.apply(doc, lib, OUT, "Shiplap 1x6")
assert r.rebuilt == 0 and fd.BUILDS == [], "a style of the same depth must not rebuild the walls"
assert gyp == [str(o.Id) for o in meta.parts_of(doc, a) if meta.get(o, meta.LAYER) == "Gypsum"]
assert len(fd.finishes(doc, a, "siding|exterior")) == 1

# and only the face that changed
keep = [o.Id for o in meta.parts_of(doc, a) if meta.get(o, "mc.x.finish") == "trimset|interior"]
r = edit.apply(doc, lib, OUT, "Vertical Shiplap 1x6")
assert keep and all(get(i) is not None for i in keep)
r = edit.apply(doc, lib, OUT, "Shiplap 1x6")

# edit once, follow everywhere: the model keeps it, the library file does not change
shipped = dict(lib.data["finishes"]["Shiplap 1x6"])
r = edit.restyle(doc, lib, "Shiplap 1x6", styles.edited(shipped, {"board": "6-7/8"}))
assert r.walls == 4 and lib.data["finishes"]["Shiplap 1x6"] == shipped
view = styles.library_of(doc, lib)
assert view.data["finishes"]["Shiplap 1x6"]["board"] == "6-7/8" and styles.library_of(doc, lib) is view
assert near(styles.siding(styles.record(view, "Shiplap 1x6"))["board"], 6.875)
v1 = fd.finishes(doc, a, "siding|exterior")[0][0].volume()
# Undo puts the table back (Rhino calls the custom undo event)
fn, tag = doc.custom[-1]
import types
fn(None, types.SimpleNamespace(Document=doc, Tag=tag))
assert styles.library_of(doc, lib).data["finishes"]["Shiplap 1x6"] == shipped
fn, tag = doc.custom[-1]
fn(None, types.SimpleNamespace(Document=doc, Tag=tag))        # Redo
assert styles.library_of(doc, lib).data["finishes"]["Shiplap 1x6"]["board"] == "6-7/8"

# detach: one wall keeps its look, later edits skip it
n = edit.detach(doc, lib, [(a, "exterior")], "siding")
assert n == "Shiplap 1x6 (detached)" and edit.style_at(meta.params(get(a)), "siding", "exterior") == n
assert edit.users(doc, "Shiplap 1x6") and a not in edit.users(doc, "Shiplap 1x6")
r = edit.reset(doc, lib, "Shiplap 1x6")
assert r.walls == 3 and near(fd.finishes(doc, a, "siding|exterior")[0][0].volume(), v1, 1e-6)
assert edit.usage(doc)["Shiplap 1x6"] == 3 and edit.usage(doc)[n] == 1
m = edit.new_style(doc, lib, "Wide", dict(shipped, board=10))
assert m == "Wide" and edit.new_style(doc, lib, "Wide", shipped) == "Wide (2)"
r = edit.apply(doc, lib, OUT, "Shiplap 1x6")
print("styles: edit follows, undo, detach, reset")

# -- zones: shakes above, boards below; courses line up between walls that start lower ---------------------------------
r = edit.apply(doc, lib, OUT, "Shingles 16 in", 72)
z = edit.zones(meta.params(get(a)), "exterior")
assert [(q[0], q[1], q[2]) for q in z] == [(0, 72, "Shiplap 1x6"), (72, None, "Shingles 16 in")]
S = fd.finishes(doc, a, "siding|exterior")
assert len(S) == 2 and near(max(p[2] for p in S[0][0].pts), 72) and near(min(p[2] for p in S[1][0].pts), 72)
assert face.covered(meta.params(get(a)))
p = edit.with_siding(meta.params(get(a)), "exterior", None, 0, 72)
assert not face.covered(p) and [q[0] for q in edit.zones(p, "exterior")] == [72]
assert edit.at_height(p, "exterior", 10) is None and edit.at_height(p, "exterior", 80)[2] == "Shingles 16 in"
p = edit.with_siding(meta.params(get(a)), "exterior", "Lap - Bevel 6 in", 36, 90)
assert [(q[0], q[1]) for q in edit.zones(p, "exterior")] == [(0, 36), (36, 90), (90, None)]
r = edit.remove(doc, lib, [(a, "exterior")], "siding", 80)
assert len(edit.zones(meta.params(get(a)), "exterior")) == 1 and r.rebuilt == 1      # the cladding is back on top
edit.apply(doc, lib, OUT, "Lap - Bevel 6 in")
low1 = fd.add_wall(doc, lib, (40, 0), (60, 0), base_offset=-30, height=138)
edit.apply(doc, lib, [(low1, "exterior")], "Lap - Bevel 6 in")
ctx = ctx_of(low1)
L = build.layout(ctx, "exterior")
zs = [q[0] for q in build.patterns.pieces(L.zones[0].style, L.face.z0, 100, build.origin(L, L.zones[0]))]
assert near(min(abs(q) for q in zs), 0), "a course line at the house's base"
print("zones and course lines: OK")

# -- a gable: the siding runs up to the roof --------------------------------------------------------------------------------
class Roof(object):
    faces, ceiling_bands, tol = (), None, 0.001


real = find.zb_at
try:
    find.zb_at = lambda rc, p: (108 + 6.0 * (10 - abs(p[0] - 10))) / 12.0        # ridge over x = 10 ft
    ctx = ctx_of(b)
    ctx.joins.roofs = [Roof()]
    F = face.of(ctx, "exterior")
    top = F.tops[0]
    # level past the eaves (7.22 in. each side), then up to the ridge
    want = [(0, 108), (back, 108), (120 + back, 168), (240 + back, 108), (240 + 2 * back, 108)]
    assert len(top) == 5 and all(near(p[0], q[0], 0.05) and near(p[1], q[1], 0.05) for p, q in zip(top, want)), top
    ctx.finishes = {}
    found = build.solids(ctx, "exterior", "siding")
    assert found[0][0].open_edges() == 0 and near(max(p[2] for p in found[0][0].pts), 168, 0.1)
    assert all(m.role != "crown" for m in build.layout(ctx, "exterior").plans[0].members)
finally:
    find.zb_at = real
f = lambda u: max(100.0, min(100 + (u - 40) * 0.5, 140 - (u - 150) * 0.7))
tl = face.top_line(f, 300.0)
assert all(near(field.Region(0, 300, 0, tl).top_at(u), f(u), 0.05) for u in range(0, 300, 7)), tl
print("gable: OK")

# -- one closed driver, a wall that ends on it, a free-standing wall --------------------------------------------------------
ring = fd.add_wall(doc, lib, (100, 0), (100, 20), (130, 20), (130, 8), (115, 8), (115, 0), (100, 0))
F = face.of(ctx_of(ring), "exterior")
assert len(F.runs) == 6 and sorted(q.left for q in F.runs).count("concave") == 1
F = face.of(ctx_of(ring), "interior")
assert len(F.runs) == 6 and sorted(q.left for q in F.runs).count("convex") == 1
inner = fd.add_wall(doc, lib, (100, 12), (130, 12), assembly=fd.PART)
F = face.of(ctx_of(ring), "interior")
assert len(F.runs) == 8 and all(q.length > 1 for q in F.runs), [(q.length, q.left, q.right) for q in F.runs]
total = sum(q.length for q in F.runs)
G_ = face.of(ctx_of(inner), "exterior")
assert (G_.runs[0].left, G_.runs[0].right) == ("concave", "concave")
r = edit.apply(doc, lib, [(ring, "exterior")], "Vertical Shiplap 1x6")
r = edit.apply(doc, lib, [(ring, "interior"), (inner, "interior"), (inner, "exterior")], "Kerf Line")
assert not r.warnings
sound(ring), sound(inner)
assert face.connected(doc, lib, a, "exterior") == [(a, "exterior"), (d, "exterior"), (b, "exterior"), (c, "exterior")] or \
    set(face.connected(doc, lib, a, "exterior")) == set(OUT)

# -- every style on the house, both faces ---------------------------------------------------------------------------------------
t0, n = time.time(), 0
for type_, f in (("siding", "exterior"), ("trim", None)):
    for name in styles.names(lib, type_):
        fc = f or styles.default_face(styles.record(lib, name))
        r = edit.apply(doc, lib, [(i, fc) for i in house], name)
        assert not r.warnings, (name, r.warnings)
        for i in house:
            assert sound(i)
        n += 4
print("{} walls restyled in {:.2f} s, checks included".format(n, time.time() - t0))

# -- things go wrong: nothing changes -----------------------------------------------------------------------------------------
def state():
    return (dict((i, meta.params(get(i))) for i in house), styles.raw(doc),
            dict((i, sorted(str(o.Id) for o in meta.parts_of(doc, i))) for i in house))


before = state()
def fails(fn, *args):
    try:
        fn(doc, lib, *args)
    except (edit.EditError, styles.StyleError) as ex:
        assert state() == before, "an edit that failed left something behind: {}".format(ex)
        assert doc.open is None
        return str(ex)
    raise AssertionError("should have failed: {}".format(args))


name = edit.style_at(before[0][a], "siding", "exterior")
print(" ", fails(edit.restyle, name, dict(styles.record(lib, name), thickness="abc")))
print(" ", fails(edit.apply, OUT, "No such style"))
print(" ", fails(edit.apply, OUT, name, 40, 41))
print(" ", fails(edit.detach, [(low1, "interior")], "trim"))
cover = field.cover
field.cover = lambda *x, **k: 1 / 0
print(" ", fails(edit.apply, OUT, "Lap - Bevel 8 in"))
field.cover = cover
count = [0]
def refuse(attrs):
    count[0] += attrs is not None and attrs.GetUserString("mc.x.finish") is not None
    return count[0] == 3
doc.Objects.refuse = refuse
try:
    edit.apply(doc, lib, OUT, "Lap - Bevel 8 in")
    raise AssertionError("should have failed")
except edit.EditError as ex:
    print(" ", ex)
doc.Objects.refuse = None
assert dict((i, meta.params(get(i))) for i in house) == before[0]
for i in house:
    assert len(fd.finishes(doc, i, "siding|exterior")) == 1

# a wall whose style is gone still builds, with its own cladding, and says why
o = get(a)
meta.write_driver(doc, o, "wall", fd.WOOD, edit.with_siding(meta.params(o), "exterior", "Gone"))
r = engine.build(doc, a, lib)
assert any("not in the library" in w for w in r.warnings), r.warnings
assert [q for q in meta.parts_of(doc, a) if meta.get(q, meta.LAYER) == "Siding"]
engine.update_params(doc, get(a), {"extras": before[0][a]["extras"]}, lib)

# undo inside the command
r = edit.apply(doc, lib, OUT, "Open Joint 1x4")
edit.restore(doc, lib, r.before)
assert dict((i, meta.params(get(i))) for i in house) == before[0]

# match copies them, an own profile stays in the model
match.match(doc, lib, get(a), get(low1))
assert edit.style_at(meta.params(get(low1)), "siding", "exterior") == name
rec = styles.edited(styles.record(lib, "Kerf Line"), {"base": {"profile": "Mine"}})
mine = {"type": "custom", "family": "trim", "points": [[0, 0], [1, 0], [0.5, 3], [0, 3]]}
edit.new_style(doc, lib, "With mine", rec, {"Mine": mine})
r = edit.apply(doc, lib, [(a, "interior")], "With mine")
assert any(x.get("mc.x.profile") == "Mine" for _, x in fd.finishes(doc, a)) and "Mine" not in lib.data["profiles"]

# schematic: a plain slab and no trim
engine.update_params(doc, get(a), {"lod": "schematic"}, lib)
fs = fd.finishes(doc, a)
assert [x["mc.x.finish"] for _, x in fs] == ["siding|exterior"] and len(fs[0][0].faces) < 60

# -- preview lines and swatches are only lines ------------------------------------------------------------------------------------
for type_ in ("siding", "trim"):
    for name in styles.names(lib, type_):
        lines, polys = picture.swatch(styles.record(lib, name), lib, 52.0, 36.0)
        assert lines or polys, name
        assert all(-0.6 <= p[0] <= 52.6 and -0.6 <= p[1] <= 36.6 for s in list(lines) + list(polys) for p in s), name
        t0 = time.time()
        q = preview.face_lines(doc, lib, b, styles.default_face(styles.record(lib, name)), type_, name)
        assert 4 < len(q) < 2 * picture.MAX_LINES + 400 and time.time() - t0 < 1.0, (name, len(q))
assert len(preview.face_lines(doc, lib, b, "exterior", "siding", None)) >= 4
assert len(preview.face_lines(doc, lib, b, "interior", "trim", None)) >= 8
print("test_finishes_model: OK")
