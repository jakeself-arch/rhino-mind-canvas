"""Offline run of MCZones, the drag handles of zone lines, and what other tools do with a wall of several wall types
(split, longer and shorter, match, styles, siding), with scripted clicks. The walls are built by stand-in layers
(finishdoc); tests/offline/test_zones_build.py checks the real ones. Plain Python 3:
python tests/offline/test_zones_command.py"""
import types

import finishdoc as fd

doc, lib = fd.install()
import Rhino
import System

said = []
Rhino.RhinoApp.WriteLine = said.append
R = types.SimpleNamespace(Point="point", Option="option", Nothing="nothing", Cancel="cancel", Undo="undo", String="string", Object="object",
                          CustomMessage="message")
script, picks, drawn = [], [], []
fd.Obj.RuntimeSerialNumber = 1
fd.Obj.Visible = True
fd.Obj.Document = property(lambda self: doc)


class Handlers(list):
    def __iadd__(self, fn):
        self.append(fn)
        return self


class Display(object):
    def DrawLine(self, a, b, col, width):
        assert None not in (a, b, col, width)
        drawn.append((a, b))

    def __getattr__(self, name):
        return lambda *a, **k: None


class Getter(object):
    """script: ("at", wall id, station, height) | ("opt", label[, index]) | ("text", s) | "enter" | "esc" | "undo"."""

    def __init__(self):
        self.labels, self.undo = [], False
        self.MouseMove, self.DynamicDraw = Handlers(), Handlers()

    def __getattr__(self, name):
        if name.startswith(("Set", "Accept", "Permit", "Enable")):
            return lambda *a: None
        raise AttributeError(name)

    def AcceptUndo(self, on):
        self.undo = on

    def AddOption(self, label):
        assert label.isalnum() and label not in self.labels, label
        self.labels.append(label)
        return len(self.labels)

    def AddOptionList(self, label, values, i):
        assert 0 <= i < len(values)
        return self.AddOption(label)

    def Get(self):
        self.a = script.pop(0)
        if self.a in ("enter", "esc", "undo"):
            assert self.a != "undo" or self.undo
            return {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo}[self.a]
        if self.a[0] == "opt":
            assert self.a[1] in self.labels, "{} is not offered: {}".format(self.a[1], self.labels)
            return R.Option
        if self.a[0] == "text":
            return R.String
        e = types.SimpleNamespace(WindowPoint=types.SimpleNamespace(X=self.a, Y=0), Viewport=None, Display=Display())
        for f in self.MouseMove + self.DynamicDraw:
            f(self, e)
        return R.Point

    def GetLiteralString(self):
        self.a = script.pop(0)
        return {"enter": R.Nothing, "esc": R.Cancel}[self.a] if isinstance(self.a, str) else R.String

    def StringResult(self):
        return self.a[1]

    def OptionIndex(self):
        return self.labels.index(self.a[1]) + 1

    def Option(self):
        return types.SimpleNamespace(CurrentListOptionIndex=self.a[2])

    def Point2d(self):
        return types.SimpleNamespace(X=self.a, Y=0)

    def View(self):
        return types.SimpleNamespace(ActiveViewport=None)


Rhino.Input = types.SimpleNamespace(GetResult=R, Custom=types.SimpleNamespace(GetPoint=Getter, GetString=Getter, GetOption=Getter, GetObject=Getter))
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Cancel="cancel", Failure="failure", Nothing="none"))
System.Array = {System.String: list}
Rhino.RhinoMath = types.SimpleNamespace(UnitScale=lambda a, b: 1.0 / 12)
doc.Objects.UnselectAll = lambda: None
doc.Objects.Select = lambda i, on: True
doc.Objects.GetSelectedObjects = lambda x, y: []
doc.Views = types.SimpleNamespace(Redraw=lambda: None, RedrawEnabled=True)

from mindcanvas import launch, match, meta, props, runs, safe, selection, styles, wallnet
from mindcanvas.cmd import pick, ui, zones
from mindcanvas.finishes import edit as fedit
from mindcanvas.viewport import ghost, overlay, shapes
from mindcanvas.zones import edit, joints, model
joints.build = lambda ctx: []

launch.stoppable = lambda g: g
props.selected = lambda d: []


def choose(title, msg, items, default=None):
    v = picks.pop(0)
    assert v in items, v
    return v


ui.pick_from_list = choose
G = fd.G
FC, RE, LS, CO = "Ext - 2x6 Wood, Fiber Cement", "Ext - Rammed Earth, 18\" Solid", "Ext - Limestone Veneer / 2x6 Wood", "Ext - Concrete, 10\""
obj = lambda i: doc.Objects.FindId(i)
raw = lambda i: meta.params(obj(i)).get("zones")
lines = lambda i: [z["line"] for z in raw(i) or []]


def fake_hit(d, tgts, vp, xy):
    _, i, st, h = xy[0]
    if i is None:
        return None
    crv = obj(i).Geometry
    p = crv.PointAt(st / 12.0)
    return types.SimpleNamespace(driver=obj(i)), G.Point3d(p.X, p.Y, h / 12.0)


ghost.targets = lambda d, l, kinds=None: [1]
ghost.hit = fake_hit
ghost._tag = lambda *a: None


def play(answers, choices=()):
    script[:], picks[:] = list(answers), list(choices)
    del said[:]
    out = zones.run()
    assert not script and not picks, (script, picks)
    return out


at = lambda i, st, h: ("at", i, st, h)
a = fd.add_wall(doc, lib, (0, 0), (20, 0), height=120)
b = fd.add_wall(doc, lib, (20, 0), (20, -15), height=120)
win = fd.add_opening(doc, lib, a, "Window - Fixed", 120, width=36, height=48, sill=30)

# split with a click (limestone: whole courses), undo it, split by typing, a click past the walls
assert play([at(a, 60, 25.4), "undo", at(None, 0, 0), at(a, 60, 25.4), "enter"]) == "ok"
assert lines(a) == [[[0.0, 24.0]]] and raw(a)[0]["style"] == LS and any("Click on a wall" in s for s in said) and drawn
play([("opt", "LowerStyle"), at(b, 30, 5), ("text", "2'-6\""), ("text", "abc"), ("text", "40'"), "enter"], [RE])
assert lines(b) == [[[0.0, 5.0]], [[0.0, 30.0]]] and any("not a height" in s for s in said) and any("below the top" in s for s in said), (lines(b), said)
# take one out, move a line by clicking it, a window's sill is where a new line snaps
play([("opt", "Remove"), at(b, 30, 6), at(b, 30, 29), ("text", "2'"), "enter"])
assert lines(b) == [[[0.0, 24.0]]]
play([at(b, 30, 24), at(b, 60, 41), "enter"])
assert lines(b) == [[[0.0, 41.0]]]
assert edit.Wall(doc, lib, obj(a)).snap_height(31.7, 110) == 30 and edit.Wall(doc, lib, obj(a)).snap_station(101) == 102
# step: two places and a height; level again; a bad one says why and changes nothing
play([("opt", "Step"), at(a, 102, 24), at(a, 200, 24), ("text", "4'"), "enter"])
assert lines(a) == [[[0.0, 24.0], [102.0, 48.0], [200.0, 24.0]]]
before = raw(a)
play([("opt", "Step"), at(a, 10, 24), at(b, 60, 24), ("opt", "Step"), at(a, 10, 24), at(a, 12, 24), ("text", "3'"), ("opt", "Step"), at(a, 10, 24), "esc", "enter"])
assert raw(a) == before and any("same wall" in s for s in said) and any("at least" in s for s in said)
# joint, shift, another style, the window's part
play([("opt", "Joint", 1), at(a, 30, 24), ("opt", "Shift"), at(a, 30, 10), ("text", "-1-1/2"), ("opt", "Shift"), at(a, 30, 90), "enter"])
assert raw(a)[0]["joint"] == "gap" and raw(a)[0]["align"] == "exterior" and raw(a)[0]["shift"] == -1.5 and any("own part stays" in s for s in said)
play([("opt", "PartStyle"), at(a, 30, 10), ("opt", "Joint", 0), "enter", ("opt", "PartStyle"), at(b, 30, 90), "enter"], [CO, FC.replace("2x6 Wood, Fiber Cement", "6\" Metal Stud, Fiber Cement")])
assert raw(a)[0]["style"] == CO and meta.get(obj(b), meta.ASSEMBLY).startswith("Ext - 6\"") and lines(b) == [[[0.0, 41.0]]]
pick.one = lambda d, p, k=None: obj(win)
play([("opt", "WindowIn"), "enter"])
assert meta.params(obj(win)).get("zone") == "lower"
play([("opt", "WindowIn"), "enter"])
assert "zone" not in meta.params(obj(win))
# a failed build leaves the wall as it was
from mindcanvas.kinds import wall as wallkind
real = wallkind.build
wallkind.build = lambda ctx: (_ for _ in ()).throw(ValueError("no"))
keep = raw(b)
play([at(b, 30, 80), "enter"])
wallkind.build = real
assert raw(b) == keep and any("Nothing changed" in s for s in said), said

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
fd.Attrs.RemoveFromAllGroups = lambda self: None
_, c = wallnet.split(doc, lib, obj(a), 170)
assert lines(a) == [[[0.0, 24.0], [90.0, 48.0]]] and lines(c) == [[[0.0, 48.0], [30.0, 24.0]]]
# match copies the parts, not the places of the steps
match.match(doc, lib, obj(c), obj(b))
assert lines(b) == [[[0, 48.0]]] and raw(b)[0]["style"] == CO

# styles: a lower part counts as use, follows a rename, and can be saved with the wall as one style
assert set(str(x.Id) for x in styles.users(doc, CO)) == {str(a), str(b), str(c)} and styles.usage(doc)[CO] == 3
assert not styles.can_delete(doc, lib, CO)[0]
play([("opt", "SaveStyle"), at(b, 30, 60), ("opt", "SaveStyle"), at(a, 30, 60), "enter"])
n = meta.get(obj(b), meta.ASSEMBLY)
assert "Concrete" in n and raw(b) is None and lib.assembly(n)["zones"][0]["style"] == CO, n
assert any("only hold level lines" in s for s in said)
w = edit.Wall(doc, lib, obj(b))
assert w.raw[0]["line"] == [[0, 48.0]] and shapes.shape_of(doc, lib, obj(b)).handle("zone0.0") is not None
play([("opt", "Remove"), at(b, 30, 47), "enter"])
assert raw(b) == [] and edit.Wall(doc, lib, obj(b)).raw == []

# siding on the upper part only
fedit.apply(doc, lib, [(a, "exterior")], "Shiplap 1x6")
zs = [p[2] for s, at_ in fd.finishes(doc, a, "siding|exterior") for p in s.pts]
assert zs and min(zs) >= 24 - 1.0, min(zs)
print("test_zones_command: OK")
