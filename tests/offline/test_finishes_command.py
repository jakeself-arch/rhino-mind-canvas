"""Offline run of MCSiding / MCTrim with scripted answers instead of a mouse (tests/offline/finishdoc.py): every
option is chosen once, bad input included. It checks the commands' logic, not Rhino's own prompts.
Plain Python 3: python tests/offline/test_finishes_command.py"""
import types

import finishdoc as fd
import fakepanel

doc, lib = fd.install()
import Rhino
import System
from mindcanvas import meta
from mindcanvas.finishes import edit, preview, styles

said = []
Rhino.RhinoApp.WriteLine = said.append
R = types.SimpleNamespace(Point="point", Option="option", Nothing="nothing", Cancel="cancel", Undo="undo", String="string",
                          Object="object", CustomMessage="message")
script = []


class Event(object):
    def __iadd__(self, fn):
        return self


class Getter(object):
    """Answers from `script`: ("click", wall, face, height) | ("opt", name[, value]) in the panel | ("bad", name, text)
    a text its box refuses | "enter" | "esc" | "undo"."""

    def __init__(self):
        self.labels, self.undo = [], False
        self.MouseMove = self.DynamicDraw = Event()

    def __getattr__(self, name):
        if name.startswith(("Set", "Accept", "Permit", "Enable", "Clear")):
            return lambda *a: None
        raise AttributeError(name)

    def AcceptUndo(self, on):
        self.undo = on

    def AddOption(self, label, value, hidden):
        assert hidden and label.isalnum() and label not in self.labels, label
        self.labels.append(label)
        return len(self.labels)

    def Get(self):
        self.a = script.pop(0)
        while self.a[0] == "bad":
            try:
                fakepanel.do(*self.a[1:])
            except (ValueError, styles.StyleError) as ex:
                said.append(str(ex))
            else:
                raise AssertionError(self.a)
            self.a = script.pop(0)
        if self.a in ("enter", "esc", "undo"):
            assert self.a != "undo" or self.undo
            return {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo}[self.a]
        if self.a[0] == "opt":
            self.said = fakepanel.do(*self.a[1:])
            return R.CustomMessage
        return R.Point

    def CustomMessage(self):
        return self.said

    def Point2d(self):
        return types.SimpleNamespace(X=self.a, Y=0)

    def View(self):
        return types.SimpleNamespace(ActiveViewport=None)


Rhino.Input = types.SimpleNamespace(GetResult=R, Custom=types.SimpleNamespace(GetPoint=Getter, GetString=Getter, GetOption=Getter))
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Cancel="cancel", Failure="failure", Nothing="nothing"))
fakepanel.install()
from mindcanvas.cmd import finish, profilecapture, siding, trim, ui
doc.Objects.UnselectAll = lambda: None
selected = []
doc.Objects.GetSelectedObjects = lambda x, y: [doc.Objects.FindId(i) for i in selected]
doc.Views = types.SimpleNamespace(Redraw=lambda: None)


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


def play(cmd, answers):
    script[:] = list(answers)
    del said[:]
    out = cmd.run()
    assert not script, script
    return out


click = lambda i, f="exterior", z=20: ("click", i, f, z)
# paint, undo, pick, extent
assert play(siding, [("opt", "Style", "Shiplap 1x6"), click(a), "enter"]) == "ok"
assert at(a) == "Shiplap 1x6" and at(b) is None
play(siding, [("opt", "Extent", 1), click(b), "undo", ("click", None), "enter"])
assert at(b) is None and at(a) == "Shiplap 1x6" and any("Click on a wall" in s for s in said)
play(siding, [("opt", "Style", "Nickel Gap 1x8"), click(b), ("opt", "Pick"), click(c), ("opt", "Extent", 0), "enter"])
assert at(a) == at(b) == at(c) == "Nickel Gap 1x8"
assert finish.current(doc, lib, "siding") == "Nickel Gap 1x8"
# heights: shakes above 6 ft; a top below the bottom is refused
play(siding, [("opt", "Style", "Shakes 24 in, Staggered"), ("opt", "From", "6'"), ("opt", "To", "2'"), ("bad", "From", "x"),
              click(a), ("opt", "Remove"), click(b, z=50), "enter"])
assert at(a) == "Nickel Gap 1x8" and at(a, z=80) == "Shakes 24 in, Staggered" and at(b) is None
assert any("above the bottom" in s for s in said) and any("not a length" in s for s in said)
# edit: a bad value says why and changes nothing, a good one updates the walls
play(siding, [("opt", "Style", "Nickel Gap 1x8"), ("opt", "Edit"), ("bad", "Gap", "abc"), ("opt", "Gap", "1/4"),
              ("opt", "BoardFace", "5, 3, 7"), ("bad", "Gap", "1,2"), ("opt", "Material", "Charred Siding"), "enter", "enter"])
r = view().data["finishes"]["Nickel Gap 1x8"]
assert r["gap"] == "1/4" and r["board"] == ["5", "3", "7"] and r["material"] == "Charred Siding", r
assert any("not a length" in s for s in said) and any("Updated" in s for s in said)
play(siding, [("opt", "Edit"), ("opt", "Gap", "1/2"), "esc", "enter"])
assert view().data["finishes"]["Nickel Gap 1x8"]["gap"] == "1/4"
play(siding, [("opt", "Edit"), ("opt", "Thickness", "1"), ("opt", "SaveAs", "My boards"), "enter"])
assert "My boards" in styles.names(view(), "siding") and finish.current(doc, lib, "siding") == "My boards"
play(siding, [("opt", "Style", "Nickel Gap 1x8"), ("opt", "Edit"), ("opt", "Reset"), ("opt", "Edit"), ("opt", "Reset"), "enter"])
assert view().data["finishes"]["Nickel Gap 1x8"]["gap"] != "1/4" and any("no changes" in s for s in said)
play(siding, [("opt", "Detach"), click(a), "undo", ("opt", "Detach"), click(b), ("opt", "Pick"), click(b), "enter"])
assert at(a) == "Nickel Gap 1x8" and sum("no siding" in s for s in said) == 2, said
# every siding style opens in the editor
for n in styles.names(view(), "siding"):
    play(siding, [("opt", "Style", n), ("opt", "Edit"), "enter", "enter"])

# trim: walls selected first take the style at once
selected[:] = [a, c]
play(trim, ["enter"])
first = finish.current(doc, lib, "trim")
assert at(a, "trimset", styles.default_face(styles.record(lib, first))) == first
selected[:] = []
play(trim, [("opt", "Style", "Craftsman"), click(a, "interior"), "enter"])
curve = fd.G.PolylineCurve([fd.G.Point3d(x / 12.0, y / 12.0, 0) for x, y in ((0, 0), (1, 0), (0.6, 4), (0, 4), (0, 0))])
profilecapture.get_curves = lambda p, closed_only=False: [curve]
profilecapture.get_base = lambda p, crvs, plane: fd.G.Point3d(0, 0, 0)
doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=types.SimpleNamespace(ConstructionPlane=lambda: None))
from mindcanvas import capture
capture.profile_definition = lambda *x, **k: {"type": "custom", "family": "trim", "points": [[0, 0], [1, 0], [0.6, 4], [0, 4]]}
play(trim, [("opt", "Edit"), ("opt", "DrawnProfile"), ("opt", "Part", 1), ("opt", "Reveal", "0"), ("bad", "Reveal", "wide"), ("opt", "Corners", "butt"),
            ("opt", "WindowBottom", "open"), ("opt", "Profile", "Trim - Kerf Line 3-1/2"), ("opt", "Part", 2), ("opt", "Off"),
            ("opt", "Profile", "Trim - Flat 1x4"), ("opt", "Part", 4), ("opt", "Profile", "Trim - Flat 1x3"), ("opt", "Height", "34"), ("opt", "Part", 6),
            ("opt", "Size", "1"), ("opt", "Part", 3), ("opt", "Off"), ("opt", "Material", "White Oak"), "enter", "enter"])
r = view().data["finishes"]["Craftsman"]
assert r["base"]["profile"] == "Craftsman - base" and r["casing"]["reveal"] == "0" and r["rail"]["at"] == "34" and r["material"] == "White Oak"
assert "crown" not in r and r["inside"]["size"] == "1" and r["casing"]["window"] == "open", r
assert any(x.get("mc.x.profile") == "Craftsman - base" for _, x in fd.finishes(doc, a, "trimset|interior"))
for n in styles.names(view(), "trim"):
    play(trim, [("opt", "Style", n), ("opt", "Edit")] + [("opt", "Part", i) for i in range(7)] + ["enter", "enter"])
print("test_finishes_command: OK")
