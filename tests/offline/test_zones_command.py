"""The edits of a wall's parts (zones/edit.py), the drag handles of their lines, and what other tools do with a wall of
several wall types (split, longer and shorter, match, styles, siding). MCZones itself: test_wall_parts.py, the panel:
test_wall_parts_panel.py. The walls are built by stand-in layers
(finishdoc); tests/offline/test_zones_build.py checks the real ones. Plain Python 3:
python tests/offline/test_zones_command.py"""
import types

import finishdoc as fd

doc, lib = fd.install()
import Rhino

said = []
Rhino.RhinoApp.WriteLine = said.append
fd.Obj.RuntimeSerialNumber = 1
fd.Obj.Visible = True
fd.Obj.Document = property(lambda self: doc)


Rhino.RhinoMath = types.SimpleNamespace(UnitScale=lambda a, b: 1.0 / 12)
doc.Objects.UnselectAll = lambda: None
doc.Objects.Select = lambda i, on: True
doc.Objects.GetSelectedObjects = lambda x, y: []
doc.Views = types.SimpleNamespace(Redraw=lambda: None, RedrawEnabled=True)

from mindcanvas import launch, match, meta, props, runs, safe, selection, styles, wallnet
from mindcanvas.finishes import edit as fedit
from mindcanvas.viewport import overlay, shapes
from mindcanvas.zones import edit, joints, model
joints.build = lambda ctx: []

props.selected = lambda d: []


G = fd.G
FC, RE, LS, CO = "Ext - 2x6 Wood, Fiber Cement", "Ext - Rammed Earth, 18\" Solid", "Ext - Limestone Veneer / 2x6 Wood", "Ext - Concrete, 10\""
obj = lambda i: doc.Objects.FindId(i)
raw = lambda i: meta.params(obj(i)).get("zones")
lines = lambda i: [z["line"] for z in raw(i) or []]


def do(i, change, *a, **k):
    """change(wall, ...) -> zones, given to the wall."""
    w = edit.Wall(doc, lib, obj(i))
    return edit.commit(w, change(w, *a, **k))


def refused(words, i, change, *a, **k):
    was = raw(i)
    try:
        do(i, change, *a, **k)
    except (model.ZoneError, safe.EditFailed) as ex:
        assert words in str(ex), ex
    else:
        assert False, "it went through"
    assert raw(i) == was


def with_(**values):
    return lambda w, i=0: model.change(w.raw, i, **values)


a = fd.add_wall(doc, lib, (0, 0), (20, 0), height=120)
b = fd.add_wall(doc, lib, (20, 0), (20, -15), height=120)
win = fd.add_opening(doc, lib, a, "Window - Fixed", 120, width=36, height=48, sill=30)

# a base, its height, another part, one out again
do(a, edit.based, LS, 24)
assert lines(a) == [[[0.0, 24.0]]] and raw(a)[0]["style"] == LS
do(b, edit.based, RE, 5)
do(b, lambda w: edit.another(w, LS)[0])
assert lines(b) == [[[0.0, 5.0]], [[0.0, 29.0]]], lines(b)
refused("below the top", b, lambda w: edit.lifted(w, w.raw, 1, 480))
refused("below the top", a, lambda w: model.move(w.raw, 0, 10, 120, w.length, w.height))          # one level line, dragged to the top
do(b, lambda w: model.remove(w.raw, 0)[0])
do(b, edit.lifted, *[raw(b), 0, 41])
assert lines(b) == [[[0.0, 41.0]]]
# a window's sill and a jamb are where a line and a step snap
assert edit.Wall(doc, lib, obj(a)).snap_height(31.7, 110) == 30 and edit.Wall(doc, lib, obj(a)).snap_station(101) == 102
# steps: put in by the button, taken out, level again, and two places with a height
do(a, edit.stepped, 0)
n = [s for s, _ in lines(a)[0]]
assert len(n) == 2 and lines(a)[0][1][1] > 24, lines(a)
do(a, edit.unstepped, 0, 1)
assert lines(a) == [[[0.0, 24.0]]]
do(a, edit.stepped, 0)
do(a, edit.level, 0)
assert lines(a) == [[[0.0, 24.0]]]
do(a, lambda w: model.step(w.raw, 0, 102, 200, 48, w.length, w.height))
assert lines(a) == [[[0.0, 24.0], [102.0, 48.0], [200.0, 24.0]]]
refused("at least", a, lambda w: model.step(w.raw, 0, 10, 12, 36, w.length, w.height))
# a new height for the line keeps its steps
do(a, edit.based, LS, 30)
assert lines(a) == [[[0.0, 30.0], [102.0, 54.0], [200.0, 30.0]]]
do(a, edit.based, LS, 24)
# joint, in and out, styles, the window's part
do(a, with_(joint="gap", shift=-1.5))
assert raw(a)[0]["align"] == "exterior" and raw(a)[0]["shift"] == -1.5
assert [edit.typed_shift(t) for t in ("-1-1/2", "+2", "", "3")] == [-1.5, 2.0, 0.0, 3.0]
do(a, with_(joint="none"))
edit.restyle([edit.Wall(doc, lib, obj(a))], 0, CO)
edit.restyle([edit.Wall(doc, lib, obj(b))], 1, FC.replace("2x6 Wood, Fiber Cement", "6\" Metal Stud, Fiber Cement"))
assert raw(a)[0]["style"] == CO and meta.get(obj(b), meta.ASSEMBLY).startswith("Ext - 6\"") and lines(b) == [[[0.0, 41.0]]]
w = edit.Wall(doc, lib, obj(a))
assert [(str(o.Id), low) for o, _, low in edit.crossing(w, 0)] == [(str(win), False)]
edit.lead(w, [obj(win)], True)
assert meta.params(obj(win)).get("zone") == "lower" and edit.crossing(w, 0)[0][2]
edit.lead(w, [obj(win)], False)
assert "zone" not in meta.params(obj(win))
# a failed build leaves the wall as it was
from mindcanvas.kinds import wall as wallkind
real = wallkind.build
wallkind.build = lambda ctx: (_ for _ in ()).throw(ValueError("no"))
refused("Nothing changed", b, edit.lifted, *[raw(b), 0, 80])
wallkind.build = real

# the handles: one per level stretch, one per step; a drag past the next line does nothing
sh = shapes.shape_of(doc, lib, obj(a))
keys = [h.key for h in sh.handles if h.key.startswith(("zone", "step"))]
assert keys == ["zone0.0", "zone0.1", "step0.1", "zone0.2", "step0.2"], keys
d = sh.handle("zone0.1").at(0.5, False)
assert d.changes["zones"][0]["line"] == [[0.0, 24.0], [102.0, 54.0], [200.0, 24.0]] and "4'-6\"" in d.text, d.text
d = sh.handle("step0.1").at(-1.0, False)
assert d.changes["zones"][0]["line"][1] == [90.0, 48.0]
assert sh.handle("step0.1").at(12.0, False).changes == {} and "next one" in sh.handle("step0.1").at(12.0, False).text
overlay.state = lambda: {"snap": True, "dirty": False}
r = overlay.apply(doc, obj(a).Id, d.changes, "Step")
assert r is not None and lines(a)[0][1] == [90.0, 48.0]
assert any("wall types" in s for s in sh.lines) and shapes.shape_of(doc, lib, obj(b)).handle("zone0.0") is not None

# a longer wall keeps its steps in place, a wall cut in two keeps its parts
net = wallnet.net(doc, lib)
wallnet.apply(doc, lib, runs.stretch(net, a, 0, 24), "longer")
assert lines(a) == [[[0.0, 24.0], [114.0, 48.0], [224.0, 24.0]]] and meta.params(obj(win))["station"] == 144, lines(a)
wallnet.apply(doc, lib, runs.stretch(wallnet.net(doc, lib), a, 0, -24), "shorter")
assert lines(a) == [[[0.0, 24.0], [90.0, 48.0], [200.0, 24.0]]]
fd.Attrs.DeleteUserString = lambda self, k: self.d.pop(k, None)
_, c = wallnet.split(doc, lib, obj(a), 170)
assert lines(a) == [[[0.0, 24.0], [90.0, 48.0]]] and lines(c) == [[[0.0, 48.0], [30.0, 24.0]]]
# match copies the parts, not the places of the steps
match.match(doc, lib, obj(c), obj(b))
assert lines(b) == [[[0, 48.0]]] and raw(b)[0]["style"] == CO

# styles: a lower part counts as use, follows a rename, and can be saved with the wall as one style
assert set(str(x.Id) for x in styles.users(doc, CO)) == {str(a), str(b), str(c)} and styles.usage(doc)[CO] == 3
assert not styles.can_delete(doc, lib, CO)[0]
edit.save_style(edit.Wall(doc, lib, obj(b)))
try:
    edit.save_style(edit.Wall(doc, lib, obj(a)))
    assert False
except model.ZoneError as ex:
    assert "only hold level lines" in str(ex)
n = meta.get(obj(b), meta.ASSEMBLY)
assert "Concrete" in n and raw(b) is None and lib.assembly(n)["zones"][0]["style"] == CO, n
w = edit.Wall(doc, lib, obj(b))
assert w.raw[0]["line"] == [[0, 48.0]] and shapes.shape_of(doc, lib, obj(b)).handle("zone0.0") is not None
do(b, lambda w: model.remove(w.raw, 0)[0])
assert raw(b) == [] and edit.Wall(doc, lib, obj(b)).raw == []

# siding on the upper part only
fedit.apply(doc, lib, [(a, "exterior")], "Shiplap 1x6")
zs = [p[2] for s, at_ in fd.finishes(doc, a, "siding|exterior") for p in s.pts]
assert zs and min(zs) >= 24 - 1.0, min(zs)
print("test_zones_command: OK")
