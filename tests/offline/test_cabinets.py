"""Cabinets without Rhino: the equal layout, styles, edits of pieces, dimensions, the elevation window, the
fixture hook, and engine.build / styles / failed edits on a stand-in document.
Plain Python 3: python tests/offline/test_cabinets.py"""
import collections
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cabinet_doc
import cabinet_solids
from mindcanvas import engine, library, meta, props
from mindcanvas.cabinets import catalog as cat
from mindcanvas.cabinets import dims, edit, elevation, fixtures, layout, pick, pieces, shapes, shelving
from mindcanvas.cabinets import style as cabstyle


def near(a, b, e=1e-3):
    return abs(a - b) <= e


def raises(fn, *words):
    try:
        fn()
    except ValueError as ex:
        for w in words:
            assert w in str(ex), "'{}' is not in '{}'".format(w, ex)
        return str(ex)
    raise AssertionError("nothing was refused")


def solve(pts, **prm):
    return layout.solve(pts, prm, prm.pop("_openings", ()))


def widths(run, row="base"):
    return [round(u.width, 4) for u in run.cabinets(row)]


def check(run):
    """Units of a row never overlap, stay on their leg and fill it (corners and openings aside)."""
    for row in ("base", "upper"):
        for leg in run.path.legs:
            us = sorted((u for u in run.units if u.row == row and u.leg == leg.index), key=lambda u: u.x0)
            for a, b in zip(us, us[1:]):
                assert b.x0 >= a.x1 - 1e-6, "{} overlaps {}".format(a, b)
            for u in us:
                assert u.width > 1e-6 and u.x0 >= -1e-6 and u.x1 <= leg.L + 1e-6, u


# -- equal layout -----------------------------------------------------------------------------------------
r = solve([(0, 0), (144, 0)], run="base")
assert len(set(widths(r))) == 1 and near(sum(widths(r)), 144) and max(widths(r)) <= 36
r = solve([(0, 0), (145.5, 0)], run="base", max_width=30)
assert len(set(widths(r))) == 1 and len(widths(r)) == 5, widths(r)
r = solve([(0, 0), (145.5, 0)], run="base", count=4)
assert widths(r) == [36.375] * 4
r = solve([(0, 0), (100, 0)], run="base", snap=1)
ws = widths(r)
assert len(set(ws)) == 1 and ws[0] == int(ws[0]) and near(sum(u.width for u in r.units), 100), r.units

# a range on its spot: both sides equal, and the cabinets fill the run exactly
r = solve([(0, 0), (150, 0)], run="base", pieces=[{"id": "r", "type": "range", "at": 75, "pin": True}])
u = [u for u in r.units if u.type == "range"][0]
assert near(u.mid, 75) and near(u.width, 30) and near(sum(widths(r)), 150)
assert len(set(widths(r))) <= 2 and widths(r) == widths(r)[::-1]
# not pinned: it slides to the nearest joint, all the others are equal
r = solve([(0, 0), (150, 0)], run="base", pieces=[{"id": "r", "type": "range", "at": 60}])
assert len(set(w for w, u in zip(widths(r), r.cabinets("base")) if u.type != "range")) == 1
check(r)
# longer run: everything follows
r2 = solve([(0, 0), (174, 0)], run="base", pieces=[{"id": "r", "type": "range", "at": 60}])
assert near(sum(widths(r2)), 174) and [u for u in r2.units if u.type == "range"][0].width == 30

# it does not fit: said, not built
raises(lambda: solve([(0, 0), (60, 0)], run="base", pieces=[{"type": "range", "at": 20}, {"type": "sink", "at": 40}]))
raises(lambda: solve([(0, 0), (0, 0)], run="base"), "length")
raises(lambda: solve([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)], run="base"), "open line")
raises(lambda: solve([(0, 0), (100, 0)], run="attic"), "attic")
raises(lambda: solve([(0, 0), (100, 0)], base_height="abc"), "abc", "not a length")
raises(lambda: solve([(0, 0), (100, 0)], base_height=-5), "between")
raises(lambda: solve([(0, 0), (100, 0)], count=2.5), "whole number")
raises(lambda: solve([(0, 0), (100, 0)], base=False, uppers=False), "neither")
for bad in (float("nan"), float("inf"), True, None, [], "1/0"):
    raises(lambda: layout.length(bad, "Width"))

# corners both ways, on both sides of the line, all three inside corners
for side in ("left", "right"):
    for corner in cat.CORNERS:
        for pts in ([(0, 0), (120, 0), (120, 120)], [(0, 0), (120, 0), (120, -120)], [(0, 0), (120, 0), (120, 130), (0, 130)],
                    [(0, 0), (100, 0), (170, 70)]):
            r = solve(pts, run="kitchen", side=side, corner=corner)
            check(r)
            assert r.units and r.corners

# a window: no wall cabinet in front of it, the base row goes on under it
win = [(60, 0, 96, 0, 42, 84)]
r = layout.solve([(0, 0), (180, 0)], {"run": "kitchen"}, win)
assert near(sum(widths(r)), 180)
assert not [u for u in r.cabinets("upper") if u.x1 > 60 + 1e-6 and u.x0 < 96 - 1e-6]
r = layout.solve([(0, 0), (180, 0)], {"run": "kitchen", "openings": False}, win)
assert near(sum(widths(r, "upper")), 180)
# a door stops both rows
r = layout.solve([(0, 0), (180, 0)], {"run": "kitchen"}, [(60, 0, 96, 0, 0, 84)])
assert not [u for u in r.units if u.x1 > 60 + 1e-6 and u.x0 < 96 - 1e-6]
# every preset makes a run
for name in cat.RUN_NAMES:
    r = solve([(0, 0), (120, 0)], run=name)
    check(r)
    assert r.units and layout.describe(r)

# -- pieces ---------------------------------------------------------------------------------------------------
L = [(0, 0), (150, 0)]
p = {"run": "base"}
r = layout.solve(L, p)
q = pieces.set_type(p, r, r.cabinets("base")[2], "drawers")
assert "pieces" not in p and q["pieces"][0]["type"] == "drawers"
r2 = layout.solve(L, q)
assert widths(r2) == widths(r) and [u.type for u in r2.cabinets("base")].count("drawers") == 1      # still equal
q = pieces.set_width(q, r2, [u for u in r2.units if u.type == "drawers"][0], "2'-0\"")
r3 = layout.solve(L, q)
w = dict((u.type, round(u.width, 4)) for u in r3.cabinets("base"))
assert w["drawers"] == 24 and len(set(w.values())) == 2 and near(sum(widths(r3)), 150)
raises(lambda: pieces.set_width(q, r3, r3.units[0], "wide"), "wide")
d = [u for u in r3.units if u.type == "drawers"][0]
q2 = pieces.set_pin(pieces.move(q, r3, d, 100), layout.solve(L, pieces.move(q, r3, d, 100)),
                    [u for u in layout.solve(L, pieces.move(q, r3, d, 100)).units if u.type == "drawers"][0], True)
r4 = layout.solve([(0, 0), (190, 0)], q2)
r5 = layout.solve([(0, 0), (150, 0)], q2)
assert near([u for u in r4.units if u.type == "drawers"][0].mid, [u for u in r5.units if u.type == "drawers"][0].mid)
q = pieces.equalize(q)
assert len(set(widths(layout.solve(L, q)))) == 1
r6 = layout.solve(L, q)
assert "pieces" not in pieces.remove(q, r6, [u for u in r6.units if u.type == "drawers"][0])
raises(lambda: pieces.set_type(p, r, r.cabinets("base")[0], "hood"), "does not go")
# a run drawn right to left keeps a piece where it was placed on the line
for side in ("left", "right"):
    r = solve(L, run="base", side=side, pieces=[{"id": "a", "type": "sink", "at": 30, "pin": True}])
    u = [u for u in r.units if u.type == "sink"][0]
    assert near(r.at_drawn(u), 30) and near(r.path.legs[0].pt(u.mid)[0], 30)

# -- clicking a cabinet -----------------------------------------------------------------------------------------
r = solve([(0, 0), (120, 0)], run="kitchen")
got = pick.ray(r, (20, -100, 20), (0, 1, 0))                                # from the room
assert got[1].row == "base" and got[1].x0 <= 20 <= got[1].x1
assert pick.ray(r, (20, -100, 70), (0, 1, 0))[1].row == "upper"
assert pick.ray(r, (20, -20, 300), (0, 0, -1))[1].row == "base"              # plan view, front half
assert pick.ray(r, (20, -6, 300), (0, 0, -1))[1].row == "upper"              # plan view, at the wall
assert pick.ray(r, (20, -100, 20), (0, -1, 0)) is None and pick.ray(r, (300, -20, 300), (0, 0, -1)) is None
assert pick.wall_side((0, 0), (100, 0), (50, 3)) == "right" and pick.wall_side((0, 0), (100, 0), (50, -3)) == "left"
assert pick.wall_side((0, 0), (100, 0), (50, 60)) is None

# -- styles ------------------------------------------------------------------------------------------------------
lib = library.get()
STYLES = edit.style_names(lib)
assert len(STYLES) >= 8
for n in STYLES:
    st = cabstyle.merged(lib.assembly(n))
    assert cabstyle.summary(lib.assembly(n))
    for k in ("front_material", "upper_material", "interior_material", "pull_material", "toe_material", "counter_material", "shelf_material"):
        assert st[k] is None or st[k] in lib.data["materials"], (n, k, st[k])
raises(lambda: cabstyle.edited({}, {"front": "round"}), "round")
raises(lambda: cabstyle.edited({}, {"toe_height": "tall"}), "tall")
raises(lambda: cabstyle.edited({}, {"counter_thickness": 40}), "between")
raises(lambda: cabstyle.edited({}, {"front_material": ""}), "needs a material")

# -- every piece of geometry is a closed solid, every style on every run --------------------------------------------
n_solids = 0
SHELVES = ("open", "cubbies", "drawer_open", "legs", "floating", "bracket", "hanging", "frame", "plate_rack", "tall_open", "frame_tall")
WHOLE = len(cat.RUN_NAMES) + len(cat.CORNERS)               # these with every style, the others with one
RUNS = [([(0, 0), (150, 0)], {"run": n}, ()) for n in cat.RUN_NAMES]
RUNS += [([(0, 0), (0, 132), (168, 132)], {"run": "kitchen", "corner": c, "pieces": [
    {"id": "a", "type": "fridge", "at": 10}, {"id": "b", "type": "range", "at": 230}, {"id": "c", "type": "sink", "at": 190},
    {"id": "d", "type": "dishwasher", "at": 170}]}, ()) for c in cat.CORNERS]
RUNS += [([(0, 0), (120, 0), (120, -120)], {"run": "kitchen", "left_end": a, "right_end": a}, ()) for a in cat.ENDS]
RUNS += [([(0, 0), (90, 0)], {"run": "kitchen", "pieces": [{"id": "x", "type": t.key, "at": 45, "row": t.rows[0]}]}, ()) for t in cat.TYPES]
RUNS += [([(0, 0), (180, 0)], {"run": "kitchen"}, win)]
# every open shelf type: alone, around both kinds of corner, at a window, few and many, thin and thick, each detail level
ELL, OUT = [(0, 0), (0, 100), (130, 100)], [(0, 0), (100, 0), (100, 130)]
for key in SHELVES:
    t = cat.type_of(key)
    fill_ = {"base_fill": key} if t.rows[0] == cat.BASE else {"upper_fill": key}
    for pts in ([(0, 0), (150, 0)], [(0, 0), (9, 0)], ELL, OUT, [(0, 0), (100, 0), (170, 70)]):
        for lod in cat.LODS:
            for n in (0, 1, 12):
                RUNS.append((pts, dict(fill_, run="kitchen", lod=lod, shelf_count=n), ()))
                if t.rows[-1] == cat.UPPER:
                    RUNS.append((pts, {"run": "shelves", "upper_fill": key, "lod": lod, "shelf_count": n}, win))
for i, (pts, prm, op) in enumerate(RUNS):
    run = layout.solve(pts, prm, op)
    for n in (STYLES if i < WHOLE else STYLES[i % len(STYLES)::len(STYLES)]):
        st = cabstyle.merged(lib.assembly(n))
        placed, warnings = shapes.run_solids(run, st)
        assert placed and not warnings, warnings
        for pl in placed:
            for role, solids in pl.groups.items():
                shapes.material_of(role, st, pl.row)
                for s in solids:
                    bad = cabinet_solids.problem(s)
                    assert bad is None, "{} {} {}: {} in {}".format(n, pl.label, role, bad, s)
                    n_solids += 1
for lod in cat.LODS:
    counts = sum(len(s) for pl in shapes.run_solids(solve([(0, 0), (150, 0)], run="kitchen", lod=lod), cabstyle.merged(
        lib.assembly(STYLES[0])))[0] for s in pl.groups.values())
    print("  a 12'-6\" kitchen wall at {}: {} solids".format(lod, counts))

# -- open shelves -----------------------------------------------------------------------------------------------------
W = cabstyle.merged(lib.assembly("Cabinet - Shaker White"))


def solids_of(run, role=None, label=None):
    return [(pl, s) for pl in shapes.run_solids(run, W)[0] for r, ss in pl.groups.items() for s in ss
            if (role is None or r == role) and (label is None or label in pl.label)]


# shelves by themselves: floating shelves are one board per level, evenly spaced from the bottom to the top of the row
r = solve([(0, 0), (150, 0)], run="shelves")
assert [u.type for u in r.units] == ["floating"] and near(r.units[0].width, 150)
bs = [s for _, s in solids_of(r)]
assert len(bs) == 3 and near(bs[0][3], 54) and near(bs[-1][4], 84) and near(bs[1][3] - bs[0][3], bs[2][3] - bs[1][3])
assert len(solids_of(solve([(0, 0), (150, 0)], run="shelves", shelf_count=5))) == 5
assert len(solids_of(solve([(0, 0), (150, 0)], run="shelves", shelf_count=20))) == 20 - 11      # never closer than they are thick + 2
raises(lambda: solve([(0, 0), (150, 0)], run="shelves", shelf_count=21), "shelves")
raises(lambda: solve([(0, 0), (150, 0)], run="shelves", shelf_count="many"), "many")
raises(lambda: solve([(0, 0), (150, 0)], run="shelves", upper_fill="legs"), "does not go")
# a typed number of bays: equal, on shelves with no cabinets under them too
assert widths(solve([(0, 0), (150, 0)], run="shelves", count=4), "upper") == [37.5] * 4
r = solve([(0, 0), (150, 0)], run="shelves", upper_fill="bracket", count=3)
assert widths(r, "upper") == [50.0] * 3
xs = shelving.supports(r, shelving.groups(r)[0][2][0], "bracket", "upper")
assert near(xs[0], 4) and near(xs[-1], 146) and 50.0 in xs and 100.0 in xs and max(b - a for a, b in zip(xs, xs[1:])) <= 32
# around a corner: one board per level, no crown, no filler, no corner cabinet
for pts in (ELL, OUT):
    for key in ("floating", "bracket", "hanging", "frame"):
        r = solve(pts, run="shelves", upper_fill=key, left_end="filler", right_end="panel")
        assert len(shelving.groups(r)) == 1 and not [u for u in r.units if u.strip], key
        placed = [pl.label for pl in shapes.run_solids(r, cabstyle.merged(lib.assembly("Cabinet - Inset Sage")))[0]]
        assert all(p.startswith(key) for p in placed), placed
raises(lambda: solve([(0, 0), (8, 0), (8, 100)], run="shelves", side="left"), "too short")
# a window splits them; a range leaves its hood free
r = layout.solve([(0, 0), (180, 0)], {"run": "kitchen", "upper_fill": "floating"}, win)
assert len(shelving.groups(r)) == 2 and all(u.x1 <= 57 + 1e-6 or u.x0 >= 99 - 1e-6 for u in r.row("upper"))
r = solve([(0, 0), (150, 0)], run="kitchen", upper_fill="hanging", pieces=[{"id": "r", "type": "range", "at": 75, "pin": True}])
assert [u.type for u in r.row("upper")].count("hood") == 1 and len(shelving.groups(r)) == 2
assert max(max(s[1][2], s[2][2]) for _, s in solids_of(r, "metal")) == 96                      # rods end at the ceiling
r = solve([(0, 0), (150, 0)], run="kitchen", upper_fill="hanging", ceiling="9'")
assert max(s[2][2] for _, s in solids_of(r, "metal")) == 108
# one shelf unit between wall cabinets: only it changes, and it keeps its equal width
r = solve([(0, 0), (150, 0)], run="kitchen")
q = pieces.set_type({"run": "kitchen"}, r, r.row("upper")[2], "floating")
r2 = layout.solve([(0, 0), (150, 0)], q)
assert widths(r2, "upper") == widths(r, "upper") and [u.type for u in r2.row("upper")].count("floating") == 1
assert len(solids_of(r2, "shelf")) == 3
# their finish is the style's own, or the wall cabinets' when it has none
assert shapes.material_of("shelf", W, "upper") == "Cabinet Wood - White Oak"
navy = cabstyle.merged(dict(lib.assembly("Cabinet - Two Tone Navy"), shelf_material=None))
assert shapes.material_of("shelf", navy, "upper") == "Cabinet Paint - White"
assert not cabstyle.edited({}, {"shelf_material": ""}).get("shelf_material")
raises(lambda: cabstyle.edited({}, {"shelf_thickness": 9}), "between")
# heights: the elevation dimensions reach every shelf
r = solve([(0, 0), (150, 0)], run="shelves")
hs = [d for d in dims.strings(r, W, "elevation") if d.what == "height"]
got = set(round(p[2], 3) for d in hs for p in (d.a, d.b))
assert got >= set(round(z, 3) for z in shelving.unit_levels(r.units[0], r.st, W)[0]), got
# a click between two shelves means the shelves; the ghost and the window draw them
assert pick.ray(r, (20, -100, 62), (0, 1, 0))[1].type == "floating" and len(pick.outline(r)) >= 6
for key in SHELVES:
    t = cat.type_of(key)
    c = elevation.Controller(ELL, {"run": "kitchen", ("base_fill" if t.rows[0] == cat.BASE else "upper_fill"): key}, W, (), 900, 420)
    assert all(o[3] >= 0 and o[4] >= 0 for o in elevation.picture(c) if o[0] == "rect"), key
c = elevation.Controller([(0, 0), (150, 0)], {"run": "kitchen"}, W, (), 900, 420)
assert c.set("upper_fill", "bracket") and c.set("shelf_count", "2") and not c.set("shelf_count", "two") and c.error
assert c.run.st["shelf_count"] == 2 and c.undo() and c.undo() and c.params == {"run": "kitchen"}

# -- dimensions add up ------------------------------------------------------------------------------------------------
run = layout.solve([(0, 0), (0, 132), (168, 132)], {"run": "kitchen"})
st = cabstyle.merged(lib.assembly(STYLES[0]))
for which in ("plan", "elevation"):
    ds = dims.strings(run, st, which)
    assert ds and all(d.value > 0 for d in ds)
run = layout.solve([(0, 0), (150, 0)], {"run": "kitchen"})
by = collections.defaultdict(float)
for d in dims.strings(run, st, "plan"):
    by[d.what] += d.value
assert any(near(v, 150) for v in by.values()), dict(by)
assert len(dims.strings(run, st, "both")) == len(dims.strings(run, st, "plan")) + len(dims.strings(run, st, "elevation"))

# -- the window ----------------------------------------------------------------------------------------------------------
c = elevation.Controller([(0, 0), (150, 0)], {"run": "kitchen"}, st, (), 900, 420)
assert elevation.picture(c)
u = c.run.cabinets("base")[1]
x, y, w, h = c.box(u)
assert c.mouse_down(x + w / 2, y + h / 2) == "unit" and c.unit() is u
assert c.set_type("sink") and c.info()["type"] == "sink" and c.info()["width"] == "3'-0\""
assert c.set_width("30") and c.info()["width"] == "2'-6\""
assert not c.set_width("thirty") and c.error and "thirty" in c.status and c.info()["width"] == "2'-6\""
assert not c.set_width("20'") and c.error                      # does not fit
x, y, w, h = c.box(c.unit())
c.mouse_down(x + w / 2, y + h / 2)
c.mouse_move(x + w / 2 + 60 * c.scale(), y + h / 2)
assert elevation.picture(c)
assert c.mouse_up(x + w / 2 + 60 * c.scale(), y + h / 2)
assert c.info()["type"] == "sink" and c.unit().mid > u.mid + 20
assert c.set_pin(True) and c.info()["pin"] and c.set_pin(False)
c.step(1)
assert c.info()["type"] != "sink"
assert c.set("max_width", "30") and c.run.st["max_width"] == 30 and not c.set("max_width", "x") and c.error
n = 0
while c.undo():
    n += 1
assert n == 6 and c.params == {"run": "kitchen"}, (n, c.params)
while c.redo():
    pass
assert c.run.st["max_width"] == 30 and c.equalize() is not None
assert c.mouse_down(5, 5) is None and c.unit() is None and not c.set_type("sink") and c.error
for n in STYLES:
    assert elevation.style_picture(lib.assembly(n), (200, 190, 180))

# -- colors: the design guide's when the plugin has them, the other windows' when a token is missing
from mindcanvas.cabinets import look


class Theme(object):
    class ThemeError(Exception):
        pass

    def rgb(self, name):
        if name == "color.state.locked":
            raise self.ThemeError(name)
        return (1, 2, 3)

    num = lambda self, name: 10.0
    canvas = lambda self, bg: {"halo": bg, "structure": 1, "selected": 2, "measure": 3}


real, look._theme = look._theme, Theme
assert look.Colors().ink == (1, 2, 3) and look.Colors().held == look.FALLBACK["held"] and look.font("note") is None
assert look.canvas((9, 9, 9)) == {"halo": (9, 9, 9), "preview": 2, "hover": 3, "blocked": 1}
assert elevation.style_picture(lib.assembly(STYLES[0]), (200, 190, 180), 52, 36)[-1][5] == (200, 190, 180)
look._theme = lambda: None
assert look.Colors().ink == look.FALLBACK["ink"] and look.canvas((9, 9, 9))["halo"] is None
look._theme = real

# -- fixtures plug in later -------------------------------------------------------------------------------------------------
prm = {"run": "kitchen", "pieces": [{"id": "k", "type": "sink", "at": 60}, {"id": "r", "type": "range", "at": 110}]}
run = layout.solve([(0, 0), (180, 0)], prm)
slots = dict((s.name, s) for s in fixtures.slots(run, st))
assert set(slots) == {"sink", "range", "hood"} and near(slots["range"].width, 30) and slots["range"].counter is None
assert slots["sink"].id == "k" and near(slots["sink"].counter, 36)


def farm_sink(slot, style):
    f = fixtures.Fit()
    f.solids["Fireclay"] = [shapes.box(2, slot.width - 2, -slot.depth, -5, 26, 36)]
    f.counter_cut = (3, slot.width - 3, -slot.depth + 3, -6)
    return f


before = sum(len(v) for pl in shapes.run_solids(run, st)[0] for v in pl.groups.values())
fixtures.register("sink", farm_sink)
placed, warnings = shapes.run_solids(run, st)
assert not warnings and any("=Fireclay" in pl.groups for pl in placed)
assert any(len(s[2]) == 2 for pl in placed if pl.label == "counter" for v in pl.groups.values() for s in v)   # the cut-out
fixtures.register("sink", lambda slot, style: 1 / 0)
placed, warnings = shapes.run_solids(run, st)
assert warnings and before == sum(len(v) for pl in placed for v in pl.groups.values())        # its opening stays empty
fixtures.unregister("sink")

# -- in a model ----------------------------------------------------------------------------------------------------------------
doc = cabinet_doc.install()
A, B = "Cabinet - Shaker White", "Cabinet - Flat White Oak"


def snapshot(d):
    d = doc.Objects.FindId(d.Id)
    return (meta.get(d, meta.ASSEMBLY), meta.params(d), round(d.Geometry.GetLength(), 6), len(meta.parts_of(doc, d.Id)))


def create(*xy, **prm):
    o = cabinet_doc.line(doc, *xy)
    engine.create(doc, o, prm.pop("style", A), dict({"run": "kitchen"}, **prm), lib)
    return doc.Objects.FindId(o.Id)


def field(key):
    return [f for f in props.FIELDS["cabinet"] if f.key == key][0]


def look(d):
    return edit.style_of(lib, doc.Objects.FindId(d.Id))


d1, d2, d3 = create((0, 0), (150, 0)), create((0, 300), (150, 300)), create((0, 600), (96, 600), run="vanity")
n = len(doc.InstanceDefinitions.items)
assert len(meta.parts_of(doc, d1.Id)) > 10
d4 = create((0, 900), (150, 900))
assert len(doc.InstanceDefinitions.items) == n, "an identical run made new block definitions"
prmst = props.settings(lib, d1)
assert near(prmst["length"], 150) and prmst["base_height"] == 34.5

# typed fields: the run's length, a height; a bad one changes nothing
props.apply(doc, lib, [d1], field("length"), 180.0)
assert near(edit.run_length(doc.Objects.FindId(d1.Id), doc), 180)
ctx = edit.context(doc, lib, doc.Objects.FindId(d1.Id))
assert near(sum(widths(ctx.run)), 180)
props.apply(doc, lib, [doc.Objects.FindId(d1.Id)], field("base_height"), 30.0)
assert meta.params(doc.Objects.FindId(d1.Id))["base_height"] == 30
old = snapshot(d1)
for key, v in (("base_height", 500.0), ("length", 1.0), ("upper_bottom", 10.0), ("count", 2.5)):
    try:
        props.apply(doc, lib, [doc.Objects.FindId(d1.Id)], field(key), v)
    except Exception as ex:
        assert snapshot(d1) == old, (key, ex)
    else:
        raise AssertionError(key)
    assert doc.open is None
props.apply(doc, lib, [doc.Objects.FindId(d1.Id)], field("run"), "vanity")      # another preset brings its own sizes
assert "base_height" not in meta.params(doc.Objects.FindId(d1.Id)) and not props.settings(lib, doc.Objects.FindId(d1.Id))["uppers"]
props.apply(doc, lib, [doc.Objects.FindId(d1.Id)], field("run"), "kitchen")

# a build that fails puts the run back, line and all
old = snapshot(d2)
cabinet_doc.FAIL.add(1)
for fn in (lambda: edit.change(doc, lib, d2, {"length": 200}), lambda: edit.change(doc, lib, d2, {"max_width": 24})):
    raises(fn)
cabinet_doc.FAIL.clear()
engine.build(doc, d2.Id, lib)
assert snapshot(d2) == old
doc.Objects.locked.add(str(d2.Id))
raises(lambda: edit.change(doc, lib, d2, {"length": 200}), "locked")
doc.Objects.locked.clear()
assert snapshot(d2) == old

# styles: edit once, every run follows; a detached one keeps its look; undoing the edits works too
if edit._model_styles() is None:
    lib.saved = {}

    def save_assembly(name, definition):
        lib.saved.setdefault(name, lib.data["assemblies"].get(name))
        lib.data["assemblies"][name] = json.loads(json.dumps(definition))
        lib.sources[("assemblies", name)] = "zz_user_assemblies.json"

    def remove_entry(section, name, filename):
        was = lib.saved.pop(name)
        if was is None:
            del lib.data["assemblies"][name]
        else:
            lib.data["assemblies"][name] = was
        lib.sources[("assemblies", name)] = "cabinets.json"
    lib.save_assembly, lib.remove_entry = save_assembly, remove_entry      # the library's files stay as they are
edit.detach(doc, lib, doc.Objects.FindId(d4.Id))
assert edit.is_detached(doc.Objects.FindId(d4.Id))
out = edit.edit_style(doc, lib, A, {"front": "slab", "toe_height": "4"})
assert look(d1)["front"] == look(d2)["front"] == look(d3)["front"] == "slab" and look(d4)["front"] == "shaker"
assert set(str(r.driver_id) for r in out) >= set(str(d.Id) for d in (d1, d2, d3))
assert edit.is_changed(lib, A) and not edit.is_changed(lib, B)
raises(lambda: edit.edit_style(doc, lib, A, {"toe_height": "x"}))
cabinet_doc.FAIL.add(1)
try:
    edit.edit_style(doc, lib, A, {"front": "louver"})
    raise AssertionError("a failed style edit went through")
except AssertionError:
    raise
except Exception:
    pass
cabinet_doc.FAIL.clear()
assert lib.assembly(A)["front"] == "slab" and look(d1)["front"] == "slab"
edit.detach(doc, lib, doc.Objects.FindId(d4.Id), {"pull": "knob"})
assert look(d4)["pull"] == "knob" and look(d1)["pull"] == "bar"
edit.copy_style(doc, lib, doc.Objects.FindId(d4.Id), [doc.Objects.FindId(d3.Id)])      # pick the look of another run
assert look(d3)["pull"] == "knob" and edit.is_detached(doc.Objects.FindId(d3.Id))
edit.attach(doc, lib, doc.Objects.FindId(d4.Id))
assert look(d4)["front"] == "slab" and not edit.is_detached(doc.Objects.FindId(d4.Id))
edit.set_style(doc, lib, [doc.Objects.FindId(d.Id) for d in (d3, d4)], B)
assert meta.get(doc.Objects.FindId(d3.Id), meta.ASSEMBLY) == B and not edit.is_detached(doc.Objects.FindId(d3.Id))
edit.reset_style(doc, lib, A)
assert lib.assembly(A)["front"] == "shaker" and look(d1)["front"] == "shaker"
raises(lambda: edit.reset_style(doc, lib, A), "no edits")
new = edit.new_style(doc, lib, A, "Cabinet - Test", {"front": "beadboard"})
assert lib.assembly(new)["front"] == "beadboard" and lib.assembly(new)["kind"] == "cabinet"
raises(lambda: edit.new_style(doc, lib, A, "Cabinet - Test"), "already")
edit.set_style(doc, lib, [doc.Objects.FindId(d1.Id)], new)
assert look(d1)["front"] == "beadboard"

# dimensions on, off
n = len(meta.parts_of(doc, d2.Id))
edit.change(doc, lib, d2, {"dims": "both"})
assert len([p for p in meta.parts_of(doc, d2.Id) if p.Attributes.GetUserString(meta.ROLE) == "dimension"]) > 5
edit.change(doc, lib, d2, {"dims": None})
assert len(meta.parts_of(doc, d2.Id)) == n

# the viewport: outline, handles, what a drag does
from mindcanvas.viewport import shapes as vshapes
sh = vshapes.shape_of(doc, lib, doc.Objects.FindId(d2.Id))
assert sh is not None and sh.outline and set(h.key for h in sh.handles) == {"length", "base_depth", "upper_height", "upper_bottom", "side"}
drag = sh.handle("length").at(12.0 / 12, False)
assert near(drag.changes["length"], 162) and drag.ghost
engine.update_params(doc, doc.Objects.FindId(d2.Id), drag.changes, lib)
assert near(edit.run_length(doc.Objects.FindId(d2.Id), doc), 162)
engine.update_params(doc, doc.Objects.FindId(d2.Id), sh.handle("side").at(0, False).changes, lib)
assert meta.params(doc.Objects.FindId(d2.Id))["side"] == "left"

# speed (this machine, without Rhino's own work)
t = time.perf_counter()
for _ in range(100):
    layout.solve([(0, 0), (0, 132), (168, 132)], {"run": "kitchen"})
solve_ms = (time.perf_counter() - t) * 10
assert solve_ms < 20, solve_ms
print("cabinets: {} solids checked, a kitchen lays out in {:.2f} ms. OK".format(n_solids, solve_ms))
