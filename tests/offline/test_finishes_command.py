"""Offline run of MCSiding / MCTrim with scripted answers instead of a mouse (tests/offline/finishdoc.py): every
option is chosen once, bad input included. It checks the commands' logic, not Rhino's own prompts.
Plain Python 3: python tests/offline/test_finishes_command.py"""
import types

import finishdoc as fd

doc, lib = fd.install()
import Rhino
import System
from mindcanvas import meta
from mindcanvas.finishes import edit, preview, styles

said = []
Rhino.RhinoApp.WriteLine = said.append
R = types.SimpleNamespace(Point="point", Option="option", Nothing="nothing", Cancel="cancel", Undo="undo", String="string",
                          Object="object")
script = []


class Event(object):
    def __iadd__(self, fn):
        return self


class Getter(object):
    """Answers from `script`: ("click", wall, face, height) | ("opt", label[, list index]) | "enter" | "esc" |
    "undo" | ("text", value)."""

    def __init__(self):
        self.labels, self.undo = [], False
        self.MouseMove = self.DynamicDraw = Event()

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

    def AddOptionList(self, label, values, current):
        assert all(str(v).isalnum() for v in values) and 0 <= current < len(values), (label, values, current)
        return self.AddOption(label)

    def Get(self):
        self.a = script.pop(0)
        if self.a == "enter":
            return R.Nothing
        if self.a == "esc":
            return R.Cancel
        if self.a == "undo":
            assert self.undo
            return R.Undo
        if self.a[0] == "opt":
            assert self.a[1] in self.labels, "{} is not offered: {}".format(self.a[1], self.labels)
            return R.Option
        return R.Point

    def GetLiteralString(self):
        self.a = script.pop(0)
        if self.a == "enter":
            return R.Nothing
        return R.Cancel if self.a == "esc" else R.String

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


Rhino.Input = types.SimpleNamespace(GetResult=R, Custom=types.SimpleNamespace(GetPoint=Getter, GetString=Getter, GetOption=Getter))
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Cancel="cancel", Failure="failure", Nothing="nothing"))
System.Array = {System.String if hasattr(System, "String") else str: list}
System.String = System.Object = str
System.Array = {str: list}
picks = []
from mindcanvas.cmd import finish, profilecapture, siding, trim, ui
ui.pick_from_list = lambda title, msg, items, default=None: _choice(items, default)
doc.Objects.UnselectAll = lambda: None
selected = []
doc.Objects.GetSelectedObjects = lambda x, y: [doc.Objects.FindId(i) for i in selected]
doc.Views = types.SimpleNamespace(Redraw=lambda: None)


def _choice(items, default):
    assert default is None or default in items, (default, items[:4])
    v = picks.pop(0)
    assert v is None or v in items, v
    return v


def fake_pick(self, vp, xy):
    if xy[0][1] is None:
        return None
    i, f, z = xy[0][1:]
    return types.SimpleNamespace(driver=doc.Objects.FindId(i), z0=0.0), f, types.SimpleNamespace(Z=z / 12.0)


preview.ghost.targets = lambda d, l, kinds: [1]
preview.Preview.pick = fake_pick
Rhino.RhinoMath = types.SimpleNamespace(UnitScale=lambda a_, b_: 1.0 / 12) if not hasattr(Rhino, "RhinoMath") else Rhino.RhinoMath

a = fd.add_wall(doc, lib, (0, 0), (0, 14))
b = fd.add_wall(doc, lib, (0, 14), (20, 14))
c = fd.add_wall(doc, lib, (20, 14), (20, 0))
at = lambda i, comp="siding", f="exterior", z=10: edit.style_at(meta.params(doc.Objects.FindId(i)), comp, f, z)
view = lambda: styles.library_of(doc, lib)


def play(cmd, answers, choices=()):
    script[:], picks[:] = list(answers), list(choices)
    del said[:]
    out = cmd.run()
    assert not script and not picks, (script, picks)
    return out


click = lambda i, f="exterior", z=20: ("click", i, f, z)
# paint, undo, pick, extent
assert play(siding, [("opt", "Style"), click(a), "enter"], ["Shiplap 1x6"]) == "ok"
assert at(a) == "Shiplap 1x6" and at(b) is None
play(siding, [("opt", "Extent", 1), click(b), "undo", ("click", None), "enter"])
assert at(b) is None and at(a) == "Shiplap 1x6" and any("Click on a wall" in s for s in said)
play(siding, [("opt", "Style"), click(b), ("opt", "Pick"), click(c), ("opt", "Extent", 0), "enter"], ["Nickel Gap 1x8"])
assert at(a) == at(b) == at(c) == "Nickel Gap 1x8"
assert finish.current(doc, lib, "siding") == "Nickel Gap 1x8"
# heights: shakes above 6 ft; a top below the bottom is refused
play(siding, [("opt", "Style"), ("opt", "Heights"), ("text", "6'"), ("text", "2'"), ("opt", "Heights"), ("text", "x"), ("text", "6'"), "enter",
              click(a), ("opt", "Remove"), click(b, z=50), "enter"], ["Shakes 24 in, Staggered"])
assert at(a) == "Nickel Gap 1x8" and at(a, z=80) == "Shakes 24 in, Staggered" and at(b) is None
assert any("above the bottom" in s for s in said) and any("not a length" in s for s in said)
# edit: a bad value says why and changes nothing, a good one updates the walls
play(siding, [("opt", "Style"), ("opt", "Edit"), ("opt", "Gap"), ("text", "abc"), ("opt", "Gap"), ("text", "1/4"),
              ("opt", "BoardFace"), ("text", "5, 3, 7"), ("opt", "Gap"), ("text", "1,2"), ("opt", "Material"), "enter", "enter"],
     ["Nickel Gap 1x8", "Charred Siding"])
r = view().data["finishes"]["Nickel Gap 1x8"]
assert r["gap"] == "1/4" and r["board"] == ["5", "3", "7"] and r["material"] == "Charred Siding", r
assert any("not a length" in s for s in said) and any("Updated" in s for s in said)
play(siding, [("opt", "Edit"), ("opt", "Gap"), ("text", "1/2"), "esc", "enter"])
assert view().data["finishes"]["Nickel Gap 1x8"]["gap"] == "1/4"
play(siding, [("opt", "Edit"), ("opt", "Thickness"), ("text", "1"), ("opt", "SaveAs"), ("text", "My boards"), "enter"])
assert "My boards" in styles.names(view(), "siding") and finish.current(doc, lib, "siding") == "My boards"
play(siding, [("opt", "Style"), ("opt", "Edit"), ("opt", "Reset"), ("opt", "Edit"), ("opt", "Reset"), "enter"], ["Nickel Gap 1x8"])
assert view().data["finishes"]["Nickel Gap 1x8"]["gap"] != "1/4" and any("no changes" in s for s in said)
play(siding, [("opt", "Detach"), click(a), "undo", ("opt", "Detach"), click(b), ("opt", "Pick"), click(b), "enter"])
assert at(a) == "Nickel Gap 1x8" and sum("no siding" in s for s in said) == 2, said
# every siding style opens in the editor
for n in styles.names(view(), "siding"):
    play(siding, [("opt", "Style"), ("opt", "Edit"), "enter", "enter"], [n])

# trim: walls selected first take the style at once
selected[:] = [a, c]
play(trim, ["enter"])
first = finish.current(doc, lib, "trim")
assert at(a, "trimset", styles.default_face(styles.record(lib, first))) == first
selected[:] = []
play(trim, [("opt", "Style"), click(a, "interior"), "enter"], ["Craftsman"])
curve = fd.G.PolylineCurve([fd.G.Point3d(x / 12.0, y / 12.0, 0) for x, y in ((0, 0), (1, 0), (0.6, 4), (0, 4), (0, 0))])
profilecapture.get_curves = lambda p, closed_only=False: [curve]
profilecapture.get_base = lambda p, crvs, plane: fd.G.Point3d(0, 0, 0)
doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=types.SimpleNamespace(ConstructionPlane=lambda: None))
from mindcanvas import capture
capture.profile_definition = lambda *x, **k: {"type": "custom", "family": "trim", "points": [[0, 0], [1, 0], [0.6, 4], [0, 4]]}
play(trim, [("opt", "Edit"), ("opt", "DrawnProfile"), ("opt", "Part", 1), ("opt", "Reveal"), ("text", "0"), ("opt", "Corners"), ("opt", "WindowBottom"),
            ("opt", "Profile"), ("opt", "Part", 2), ("opt", "Off"), ("opt", "Profile"), ("opt", "Part", 4), ("opt", "Profile"), ("opt", "Height"),
            ("text", "34"), ("opt", "Part", 6), ("opt", "Size"), ("text", "1"), ("opt", "Part", 3), ("opt", "Off"), ("opt", "Material"), "enter", "enter"],
     ["Trim - Kerf Line 3-1/2", "Trim - Flat 1x4", "Trim - Flat 1x3", "White Oak"])
r = view().data["finishes"]["Craftsman"]
assert r["base"]["profile"] == "Craftsman - base" and r["casing"]["reveal"] == "0" and r["rail"]["at"] == "34" and r["material"] == "White Oak"
assert "crown" not in r and r["inside"]["size"] == "1" and r["casing"]["window"] == "open", r
assert any(x.get("mc.x.profile") == "Craftsman - base" for _, x in fd.finishes(doc, a, "trimset|interior"))
for n in styles.names(view(), "trim"):
    play(trim, [("opt", "Style"), ("opt", "Edit")] + [("opt", "Part", i) for i in range(7)] + ["enter", "enter"], [n])
print("test_finishes_command: OK")
