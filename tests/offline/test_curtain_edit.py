"""Curtain walls in the viewports: their lines before they are built, their handles and what a drag makes, doors that stay
in their bays, and drawing one. Plain Python 3: python tests/offline/test_curtain_edit.py"""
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
from mindcanvas import engine, meta, props
from mindcanvas.cmd import drawcurtain, ui
from mindcanvas.curtainwall import build as cwbuild, edit
from mindcanvas.kinds import curtainwall as kind
from mindcanvas.openings import core
from mindcanvas.viewport import curtain, shapes

G = Rhino.Geometry
CAP = "CW - Captured, Aluminum 2-1/2 x 6"
pd_curve = lambda pts: G.PolylineCurve([G.Point3d(x, y, 0) for x, y in pts])
near = lambda a, b, e=1e-3: abs(a - b) <= e
again = lambda d: doc.Objects.FindId(d.Id)
sh = lambda d: shapes.shape_of(doc, lib, again(d))
ctx_of = lambda d: kind.make_context(doc, lib, again(d), meta.get(again(d), meta.ASSEMBLY), meta.params(again(d)))


def wall(line, name=CAP, closed=False, **prm):
    d = pd.driver(doc, "curtain_wall", name, line, closed=closed, **dict({"height": 120}, **prm))
    engine.build(doc, d.Id, lib)
    return again(d)


def glass(d):
    """[(cell, x0, x1, z0, z1)] of the panes that are there, one per cell."""
    out = {}
    for o in meta.parts_of(doc, d.Id):
        if meta.get(o, meta.ROLE) in ("glass", "spandrel_glass"):
            idx, xf = o.Geometry
            bs = []
            for g in doc.InstanceDefinitions.items[idx].geoms:
                g = g.Duplicate()
                g.Transform(xf)
                bs.append(g.bb())
            lo, hi = lambda i: round(min(b[i] for b in bs), 3), lambda i: round(max(b[i] for b in bs), 3)
            out[meta.get(o, "mc.x.cell")] = (lo(0), hi(3), lo(2), hi(5))
    return out


def panes(polys):
    """The panes in the lines of a straight wall along X."""
    out = []
    for p in polys[4:]:
        xs, zs = [q.X for q in p], [q.Z for q in p]
        if max(xs) - min(xs) > 1e-6:
            out.append((min(xs), max(xs), min(zs), max(zs)))
    return out


# every recorded wall draws, and its box is the driver's: no pane outside it
for case, (k, name, line, prm, closed) in ac.curtain_walls().items():
    d = pd.driver(doc, k, name, line, closed=closed, **prm)
    s = sh(d)
    assert s is not None and len(s.outline) > 5, case
    c = ctx_of(d)
    assert len(s.outline) == 4 + sum(len(r) - 1 for r in c.grid.bay_hs.values()) + (0 if c.grid.closed else 2), case
    zs = [p.Z for poly in s.outline for p in poly]
    assert near(min(zs), c.base_z) and near(max(zs), c.base_z + c.height), case


def shown_is_built(d, drag):
    """Each pane that showed has its glass, which bears 1/2" into the frames around it."""
    want, got = sorted(panes(drag.ghost)), sorted(glass(d).values())
    assert len(want) == len(got), (len(want), len(got))
    for w, g in zip(want, got):
        assert all(abs(a - b) < 0.07 for a, b in zip(w, g)), (w, g)


def pull(d, key, inches, fine=False):
    h = sh(d).handle(key)
    assert h is not None, (key, [x.key for x in sh(d).handles])
    drag = h.at(inches / 12.0, fine)
    assert drag.changes, (key, drag.text)
    engine.update_params(doc, again(d), drag.changes, lib)
    shown_is_built(d, drag)
    return drag.text


w = wall([(0, 0), (20, 0)], transoms=[36])
assert [h.key for h in sh(w).handles] == ["height", "base", "flip", "start", "end", "line1", "line2", "line3", "transom0"], [h.key for h in sh(w).handles]
assert "4 bays @ 5'" in sh(w).lines[1] and "2 rows" in sh(w).lines[1], sh(w).lines
assert "Height 11'" in pull(w, "height", 12)
assert "3'-2\" above" in pull(w, "transom0", 2) and meta.params(again(w))["transoms"] == [38] and "grid" not in meta.params(again(w))
# the end catches on whole bays while the grid is even
t = pull(w, "end", 58)
assert "5 bays @ 5'" in t and near(again(w).Geometry.GetLength(), 25), t
t = pull(w, "line2", 7)
assert "5'-7\" and 4'-5\"" in t, t
assert meta.params(again(w))["verticals"] == [60, 127, 180, 240]
# pulling the start: the lines stay where they are in the model
before = sorted(v[0] for v in glass(w).values())
pull(w, "start", 12)
after = sorted(v[0] for v in glass(w).values())
assert meta.params(again(w))["verticals"] == [72, 139, 192, 252]
assert all(near(a, b) for a, b in zip(before[2:], after[2:])) and near(after[0], before[0] - 1)
bad = sh(w).handle("line2").at(-30.0, False)
assert near(bad.changes["move_line"][1], 72 + 5), "stops before the next line"
assert "Flip" in pull(w, "flip", 0) and meta.params(again(w))["flip"] is True

# a door stays in its bay when the lines beside it move, and when the start moves
w = wall([(0, 0), (20, 0)])
door = core.create(doc, w, [n for n in core.type_names(lib, "door") if "Aluminum" in n][0], {"station": 90.0}, lib=lib)
engine.build(doc, w.Id, lib)
station = lambda: meta.params(doc.Objects.FindId(door.Id))["station"]
bay = lambda: ctx_of(w).grid.cell_at(ctx_of(w).openings[0].plane.Origin)[0]
assert bay() == 1
engine.update_params(doc, again(w), sh(w).handle("line1").at(25 / 12.0, False).changes, lib)
assert bay() == 1 and near(station(), 0.5 * (85 + 120)), station()
engine.update_params(doc, again(w), sh(w).handle("start").at(24 / 12.0, False).changes, lib)
assert bay() == 1 and near(station(), 102.5 + 24)

# the dots do what the arrows do: the edited lines, a transom of one bay and the door stay where they are in the model
from mindcanvas import moved, selection, wallnet
from mindcanvas.viewport import press


def ray(x, y):
    """Straight down, as a mouse in the Top view points."""
    return type("Ray", (), {"From": G.Point3d(x, y, 100), "Direction": G.Vector3d(0, 0, -200)})()


def dot(d, k, dx, dy=0.0):
    """Drag point k of its line by feet."""
    selection.touch_model()
    q = [x for x in sh(d).dots if x.k == k][0].point
    body = press.dot(doc, lib, again(d), k, ray(q.X, q.Y))
    got = body.move(ray(q.X + dx, q.Y + dy), False, 0.01)
    assert got is not None and got.changes, got and got.text
    wallnet.apply(doc, lib, got.changes["move"], "Move end of wall")


def spots(d):
    """Where its interior lines are in plan."""
    return sorted((round(v.P.X, 3), round(v.P.Y, 3)) for v in ctx_of(d).grid.vertices[1:-1])


def edited(line, **prm):
    d = wall(line, grid="custom", **prm)
    o = core.create(doc, d, meta.get(doc.Objects.FindId(door.Id), meta.ASSEMBLY), {"station": prm["verticals"][0] + 30.0}, lib=lib)
    engine.build(doc, d.Id, lib)
    return d, o


for flip in (False, True):
    d, o = edited([(0, 0), (20, 0)], verticals=[50, 110, 200], transoms=[{"z": 40, "at": [80]}], flip=flip,
                  infill={"rows": ["vision"], "cells": {"1,0": "spandrel"}})
    was_at, was_bay = spots(d), ctx_of(d).grid.cell_at(ctx_of(d).openings[0].plane.Origin)[0]
    assert was_at == [(round(50 / 12.0, 3), 0), (round(110 / 12.0, 3), 0), (round(200 / 12.0, 3), 0)]
    dot(d, 0, -2)
    assert near(again(d).Geometry.GetLength(), 22) and spots(d) == was_at, (spots(d), was_at)
    assert meta.params(again(d))["verticals"] == [74, 134, 224] and meta.params(again(d))["transoms"] == [{"z": 40, "at": [104]}]
    assert ctx_of(d).grid.cell_at(ctx_of(d).openings[0].plane.Origin)[0] == was_bay, "the door is in its bay"
    assert near(meta.params(doc.Objects.FindId(o.Id))["station"], 80 + 24)
    dot(d, 1, 3)
    assert near(again(d).Geometry.GetLength(), 25) and spots(d) == was_at
    core.update(doc, doc.Objects.FindId(o.Id), {"station": 190.0})
    # the arrow and the dot agree, also when a line falls off the start: the bays keep their glass
    def panel(d):
        """Which stretch of the wall has the spandrel (feet along X)."""
        c = ctx_of(d)
        (i,) = [int(k.split(",")[0]) for k, v in c.cw["infill"]["cells"].items() if v == "spandrel"]
        xs = sorted((c.grid.bays[i].world(0, 0, 0).X, c.grid.bays[i].world(c.grid.bays[i].c, 0, 0).X))
        return tuple(round(x, 2) for x in xs)
    want = panel(d)
    x0 = again(d).Geometry.PointAtStart.X
    dot(d, 0, 5.0 - x0) if not flip else engine.update_params(doc, again(d), {"reach": [0, -(5.0 - x0) * 12]}, lib)
    assert spots(d) == was_at[1:], spots(d)
    assert panel(d)[1] == want[1], (panel(d), want)

# a corner turned: the lines on both legs keep their distance to the ends that stay
d = wall([(0, 0), (20, 0), (20, 15)], grid="custom", verticals=[50, 110, 300, 360])
dot(d, 1, 3)
L1, L2 = 23 * 12.0, 12 * (15 ** 2 + 3 ** 2) ** 0.5
v = meta.params(again(d))["verticals"]
assert v[:2] == [50, 110] and near(v[2], L1 + L2 - (420 - 300), 0.01) and near(v[3], L1 + L2 - 60, 0.01), v

# mirrored: the special panes are mirrored too
d = wall([(0, 0), (20, 0)], grid="custom", verticals=[50, 110, 200], infill={"rows": ["vision"], "cells": {"1,0": "spandrel"}})
want = panel(d)


class Mirror(object):
    M00, M11, M22, M01, M10, M20, M21, M02, M12 = -1.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0


doc.Objects.Replace(d.Id, pd_curve([(0, 0), (-20, 0)]))
moved.settle(doc, lib, again(d), Mirror)
engine.build(doc, d.Id, lib)
assert meta.params(again(d))["flip"] is True and panel(d) == (-want[1], -want[0]), (panel(d), want)

# a change that can't be built changes nothing, the door included
was = lambda: (meta.params(again(w)), glass(w), again(w).Geometry.GetLength(), station())
old = was()
for bad in ({"style": "glass"}, {"spacing": 0, "grid": "equal"}, {"reach": [0, -900]}, {"move_line": [0, 5]}, {"move_line": [77, 5]}, {"lod": "best"}):
    try:
        engine.update_params(doc, again(w), bad, lib)
    except Exception:
        pass
    else:
        raise AssertionError("built: {}".format(bad))
    assert was() == old, bad
real, cwbuild.Builder.run = cwbuild.Builder.run, lambda self: 1 / 0
try:
    engine.update_params(doc, again(w), {"move_line": [1, 70]}, lib)
except ZeroDivisionError:
    pass
else:
    raise AssertionError("built")
finally:
    cwbuild.Builder.run = real
assert was() == old
assert props._batches(doc, [again(w), again(w)])

# -- drawing: every pane under the mouse
type(doc.Objects).UnselectAll = lambda self: None
type(doc.Objects).GetSelectedObjects = lambda self, a, b: []
ui.set_current_assembly("curtain_wall", CAP, doc)
n0 = len(meta.all_drivers(doc, "curtain_wall"))
fi.script((0, 50), (20, 50), "enter", "esc")
assert drawcurtain.run() == 0 and len(meta.all_drivers(doc, "curtain_wall")) == n0 + 1
tags = [str(a[0]) for n, a in fi.DRAWN if n == "Draw2dText"]
assert any("4 bays @ 5'" in t for t in tags), tags
assert len([1 for n, a in fi.DRAWN if n == "DrawPolyline"]) > 8
band = curtain.Band(doc, lib, CAP, {"height": 120, "spacing": 0})
band.points = [G.Point3d(0, 0, 0)]
assert curtain.look(doc, lib, band.line(G.Point3d(9, 0, 0)), CAP, band.params)[0] is None, "says why and draws the line"
print("OK")
