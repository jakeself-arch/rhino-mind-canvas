"""Stairs in the viewports: the lines of a stair before it is built, its handles, what a drag makes, drawing one and
placing one on a curve. Plain Python 3: python tests/offline/test_stair_edit.py"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly_cases as ac
import partsdoc as pd

doc, lib = pd.install()
import fakeinput as fi
fi.install()
import Rhino
from mindcanvas import commit, engine, meta, props
from mindcanvas.cmd import drawstair, ui
from mindcanvas.kinds import stair as kind
from mindcanvas.stairs import build as sbuild, path
from mindcanvas.viewport import shapes

G = Rhino.Geometry
CONC, OPEN = "Stair - Concrete", "Stair - Open Wood Treads"
near = lambda a, b, e=1e-3: abs(a - b) <= e


def refused(fn):
    try:
        fn()
    except commit.Refused as ex:
        return str(ex)
    raise AssertionError("nothing was refused")


# -- the line: ends, legs, landings on it
LL = [(0, 0), (144, 0), (144, 108)]
assert path.reach(LL, 0, 12) == [(-12, 0), (144, 0), (144, 108)] and path.reach(LL, -1, -8) == [(0, 0), (144, 0), (144, 100)]
refused(lambda: path.reach(LL, -1, -103))
assert path.slide(LL, 1, -24) == [(0, 0), (168, 0), (168, 108)], path.slide(LL, 1, -24)        # to its left is -x
assert path.slide(LL, 0, 24) == [(0, 24), (144, 24), (144, 108)]
UU = [(0, 0), (144, 0), (144, 108), (0, 108)]
assert path.slide(UU, 1, 24) == [(0, 0), (120, 0), (120, 108), (0, 108)]
refused(lambda: path.slide(UU, 1, 140)), refused(lambda: path.slide(UU, 1, 200))
refused(lambda: path.slide([(0, 0), (10, 0), (20, 0)], 0, 5))
# a landing keeps its place on its own leg
assert path.landings(LL, path.reach(LL, 0, 12), [60, 200]) == [72, 212]
assert path.landings(LL, path.slide(LL, 1, -24), [60, 200]) == [60, 224]
assert path.landings(LL, path.slide(LL, 0, 24), [60, 200]) == [60, 176]
assert path.landings(UU, path.slide(UU, 1, 24), [60, 200, 300]) == [60, 176, 252]


# -- in the model
def stair(line, name=CONC, closed=False, **prm):
    d = pd.driver(doc, "stair", name, line, closed=closed, **dict({"height": 120, "width": 42}, **prm))
    engine.build(doc, d.Id, lib)
    return doc.Objects.FindId(d.Id)


again = lambda d: doc.Objects.FindId(d.Id)
sh = lambda d: shapes.shape_of(doc, lib, again(d))


def box(polys):
    ps = [p for poly in polys for p in poly]
    return [round(f(getattr(p, a) for p in ps), 3) for f in (min, max) for a in "XYZ"]


def solids(d):
    bs = [o.Geometry.GetBoundingBox(True) for o in meta.parts_of(doc, d.Id)]
    return [round(f(getattr(getattr(b, end), a) for b in bs), 3) for f, end in ((min, "Min"), (max, "Max")) for a in "XYZ"]


# the lines are where the solids are, for every recorded stair
for case, (k, name, line, prm, closed) in ac.stairs().items():
    d = pd.driver(doc, k, name, line, closed=closed, **prm)
    engine.build(doc, d.Id, lib)
    a, b = box(sh(d).outline), solids(d)
    assert all(near(x, y, 0.02) for x, y in zip(a, b)), (case, a, b)
    treads = sum(f.treads for f in kind.make_context(doc, lib, again(d), name, prm).layout.flights)
    assert len(sh(d).outline) >= min(treads, 10), case


def handle(d, key):
    h = sh(d).handle(key)
    assert h is not None, (key, [x.key for x in sh(d).handles])
    return h


def pull(d, key, inches, fine=False):
    """Drags a handle and lets go: what is built is what was shown."""
    drag = handle(d, key).at(inches / 12.0, fine)
    assert drag.changes, (key, drag.text)
    engine.update_params(doc, again(d), drag.changes, lib)
    assert all(near(x, y, 0.02) for x, y in zip(box(drag.ghost), solids(d))), (key, box(drag.ghost), solids(d))
    return drag.text


s = stair([(0, 0), (15, 0)])
assert sorted(h.key for h in sh(s).handles) == ["bottom", "elevation", "height", "side", "top", "turn", "width"]
assert "18 risers" in sh(s).lines[1] and "3'-6\" wide" in sh(s).lines[2], sh(s).lines
assert "Width 4'" in pull(s, "width", 6)
assert "9'" in pull(s, "height", -12) and "16 risers" in sh(s).lines[1]
assert "Elevation -1'" in pull(s, "elevation", 12)
# the top end catches where the treads are 11": 15 of them
t = pull(s, "top", -16)
assert "15 treads @ 11\"" in t and near(again(s).Geometry.GetLength() * 12, 165), t
assert "Run" in pull(s, "bottom", 5.3, True) and near(again(s).Geometry.GetLength() * 12, 170.25)
before = solids(s)
pull(s, "turn", 0)
assert solids(s) == before and meta.params(again(s))["flip"] is True and meta.params(again(s))["side"] == "right"
t = pull(s, "top", 12)                                    # now the end on the left
assert solids(s)[0] < before[0] - 0.8 and "@ 1'-0" in t and near(solids(s)[3], before[3], 0.02)
pull(s, "side", 0)
assert solids(s)[1] > -0.01, "on the other side of its line"
assert "too steep" in handle(s, "top").at(-5.0, False).text and "deep" in handle(s, "top").at(6.0, False).text
bad = handle(s, "top").at(-14.7, False)
assert not bad.changes and "short" in bad.text, bad.text

# an L with a landing clicked on its first leg: the legs move sideways, away from the stair is outward
e = stair([(0, 0), (16, 0), (16, 9)], side="right", landings=[70])
keys = [h.key for h in sh(e).handles]
assert "leg0" in keys and "leg1" in keys and "landing0" in keys
assert handle(e, "leg0").axis.Y < -0.99 and handle(e, "leg1").axis.X > 0.99
pull(e, "leg1", 12)
assert near(solids(e)[3], 17, 0.01) and meta.params(again(e))["landings"] == [70]
pull(e, "leg0", 12)
assert near(solids(e)[1], -1, 0.01) and near(solids(e)[4], 9, 0.01)
pull(e, "landing0", 20)
assert meta.params(again(e))["landings"] == [90]
pull(e, "bottom", 12)
assert meta.params(again(e))["landings"] == [102]

# around a closed line: no ends, its start slides
o = stair(pd.arc(0, 0, 12, 0, 360), width=48, side="right", laps=0.5)
assert "start" in [h.key for h in sh(o).handles] and "top" not in [h.key for h in sh(o).handles]
assert handle(o, "start").at(1.0, False).changes == {"start": 12.0}

# a change that can't be built changes nothing
was = (meta.params(again(e)), solids(e), again(e).Geometry.GetLength())
for bad in ({"width": 400}, {"style": "glass"}, {"reach": [0, -500]}, {"height": -1}, {"leg": [7, 3]}):
    try:
        engine.update_params(doc, again(e), bad, lib)
    except Exception:
        pass
    else:
        raise AssertionError("built: {}".format(bad))
    assert (meta.params(again(e)), solids(e), again(e).Geometry.GetLength()) == was, bad
real, sbuild.piece_mesh = sbuild.piece_mesh, lambda *a, **k: 1 / 0
try:
    engine.update_params(doc, again(e), {"leg": [1, -12]}, lib)
except ZeroDivisionError:
    pass
else:
    raise AssertionError("built")
finally:
    sbuild.piece_mesh = real
assert (meta.params(again(e)), solids(e), again(e).Geometry.GetLength()) == was
assert props._batches(doc, [again(s), again(e)])

type(doc.Objects).UnselectAll = lambda self: None

# -- drawing one: it shows from the second point on, and two in a row
ui.set_current_assembly("stair", CONC, doc)
tags = lambda: [str(a[0]) for n, a in fi.DRAWN if n == "Draw2dText"]
n0 = len(meta.all_drivers(doc, "stair"))
fi.script(("Width", 4.0), (100, 0), (102, 0), "undo", (116, 0), "enter", ("Side", 1), (100, 20), (112, 20), (112, 30), "enter", "esc")
assert drawstair.run(None) == 0
new = meta.all_drivers(doc, "stair")[n0:]
assert len(new) == 2, len(new)
assert [meta.params(d)["side"] for d in new] == ["left", "right"] and all(meta.params(d)["width"] == 48 for d in new), [meta.params(d) for d in new]
assert any("18 risers" in t for t in tags()), tags()
assert len([1 for n, a in fi.DRAWN if n == "DrawPolyline"]) > 40
fi.script("FitCurve")
assert drawstair.run(lambda: "fitted") == "fitted"

# -- placing one on a curve: the end near the mouse is the bottom, the stair is on the mouse's side
line = G.PolylineCurve([G.Point3d(x, y, 0) for x, y in [(0, 0), (15, 0)]])
pl = drawstair.Placing(doc, lib, line, CONC, {"height": 120, "width": 42})
for p, want in (((1, 2), (False, "right")), ((1, -2), (False, "left")), ((14, 2), (True, "left")), ((14, -2), (True, "right"))):
    got = pl.params(G.Point3d(p[0], p[1], 0))
    assert (got["flip"], got["side"]) == want, (p, got)
    ctx = kind.context(doc, lib, line, CONC, got)
    assert (box(kind.lines(ctx))[1] < -1) == (p[1] < 0) and (ctx.layout.cuts[0].mid[0] < 90) == (p[0] < 8)
fi.script(("ClickLandings", True), (14, 2))
got, more = pl.pick()
assert got["flip"] and more is True and tags()
ring = pd.curve(pd.arc(0, 0, 12, 0, 360)) if hasattr(pd, "curve") else again(o).Geometry
pl = drawstair.Placing(doc, lib, ring, CONC, {"height": 120, "width": 42, "laps": 0.5})
at = lambda r, a: (r * math.cos(math.radians(a)), r * math.sin(math.radians(a)))
for second, flip in ((40, False), (-40, True)):
    pl.start = None
    fi.script(at(13, 0), at(12, second))
    got, more = pl.pick()
    ctx = kind.context(doc, lib, ring, CONC, got)
    assert got["flip"] is flip and more is False
    assert max(math.hypot(*c.o) for c in ctx.layout.cuts) > 150, "outside, where the first click was"
fi.script("esc")
pl.start = None
assert pl.pick() is None
print("OK")
