"""Settings in the panel instead of the command line (mindcanvas/ask.py, cmd/liveedit.py), and the rule that no command
goes back to Rhino's own options. Plain Python 3: python tests/offline/test_ask.py"""
import glob
import os
import re
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino
import scriptcontext

from mindcanvas import ask, launch, props, selection, units
from mindcanvas.cmd import assembly, chain, drawwall, edit, framing, handles, join, layers, match, ui

lib = library.get()
said = Rhino.RhinoApp.lines
W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
OK, CANCEL = 0, 1
R = fi.R


def raises(fn, *part):
    try:
        fn()
    except ValueError as ex:
        assert all(p in str(ex) for p in part), ex
        return
    raise AssertionError("nothing was refused")


# -- names and values ---------------------------------------------------------------------------------------------
assert ask.words("LandingsPerFloor") == "Landings per floor" and ask.words("ExteriorFace") == "Exterior face"
assert ask.words("1/4\" = 1'-0\"") == "1/4\" = 1'-0\"" and ask.words("SetLOD") == "Set the detail level" and ask.words("SSG4") == "SSG4"
opt = lambda name, *a, **k: ask.Option(name, "number", number=ask.Number(*a, **k))
h = opt("Height", 9.0, scale=1 / 12.0)                       # a model in feet
assert h.kind == "length" and h.shown() == "9'-0\"" and h.read("8'") == 96 and h.read("92 1/2") == 92.5
h.put(96)
assert h.number.CurrentValue == 8.0
raises(lambda: h.read("tall"), "Try a length")
o = opt("SpacingInches", 16, 4.0, 96.0)
assert o.label == "Spacing" and o.shown() == "1'-4\"" and o.read("24") == 24
raises(lambda: o.read("2"), "Spacing is at least 4\"")
raises(lambda: o.read("9'"), "at most 8'-0\"")
f = opt("DepthFeet", 12.0, 0.0, 1000.0)
assert f.shown() == "12'-0\"" and f.read("10") == 120 and f.read("10'6") == 126
f.put(126)
assert f.number.CurrentValue == 10.5
n = ask.Option("OffsetInches", "number", number=ask.Number(0, -12.0, 12.0))
assert n.read("-1-1/2") == -1.5
i = ask.Option("Floors", "integer", number=ask.Number(1, 1, 100, whole=True))
assert i.read("3") == 3 and isinstance(i.read("3"), int)
raises(lambda: i.read("2.5"), "whole number")
raises(lambda: i.read("many"), "Try a number")
li = ask.Option("Location", "list", 0, ["ExteriorFace", "Center"])
assert li.read("center") == 1 and li.read("ext") == 0 and li.labels == ["Exterior face", "Center"]
raises(lambda: li.read("nowhere"), "no choice called")

# -- the getter ------------------------------------------------------------------------------------------------------
height, flip = ui.length_option(108, doc), ask.Toggle(False, "No", "Yes")


def getter():
    g = ask.Custom.GetPoint()
    g.SetCommandPrompt("Next point")
    g.AcceptNothing(True)
    return g, ui.add_option_double(g, "Height", height), ui.add_option_toggle(g, "Flip", flip), \
        ui.add_option_list(g, "Location", ["Left", "Center", "Right"], 1), g.AddOption("Close"), ui.add_option_text(g, "Title", "Plan")


fi.script(("Height", 8.0), "Flip", ("Location", "Right"), "Close", ("Title", "Upstairs"), (1, 2), "enter", "esc", "stop")
got = []
for _ in range(9):
    g, a, b, c, d, e = getter()
    r = g.Get()
    got.append((r, g.OptionIndex()))
    if g.OptionIndex() == c:
        assert g.Option().CurrentListOptionIndex == 2 == g.Value()
    if g.OptionIndex() == e:
        assert ui.option_text(g) == "Upstairs"
assert got == [(R.Option, a), (R.Option, b), (R.Option, c), (R.Option, d), (R.Option, e), (R.Point, -1), (R.Nothing, -1), (R.Cancel, -1), (R.Cancel, -1)], got
assert height.CurrentValue == 8.0 and flip.CurrentValue is True
assert not ask.use("Height", 9.0) and not ask.enter() and not ask.waiting(), "nothing waits any more"
card = fi.CARDS[0]
assert card.prompt == "Next point" and card.enter and [o.label for o in card.options] == ["Height", "Flip", "Location", "Close", "Title"]

# typed in the command line: the start of a name puts the cursor in its box, a value sets it, a check box turns over
flip.CurrentValue = False
fi.script(("type", "Height"), ("type", "Height", "9'"), "esc")
g, a, *_ = getter()
assert g.Get() == R.Option and g.OptionIndex() == a and height.CurrentValue == 9.0
assert [c.focus for c in fi.CARDS] == [None, "Height"]
fi.script(("type", "Flip"), ("type", "Close"), ("type", "Height", "tall"), "esc")
g, a, b, c, d, e = getter()
assert g.Get() == R.Option and g.OptionIndex() == b and flip.CurrentValue is True
assert g.Get() == R.Option and g.OptionIndex() == d
assert g.Get() == R.Cancel and "Try a length" in said[-1] and height.CurrentValue == 9.0

# the first letters do as well as the whole name, though Rhino only takes the whole name of an option it doesn't list
fi.script(("type", "he"), ("type", "HEI", "10'"), ("type", "fl"), ("type", "cl"), "esc")
g, a, b, c, d, e = getter()
assert g.Get() == R.Option and g.OptionIndex() == a and height.CurrentValue == 10.0
assert [x.focus for x in fi.CARDS] == [None, "Height"], "the cursor goes to the box, once"
assert g.Get() == R.Option and g.OptionIndex() == b
assert g.Get() == R.Option and g.OptionIndex() == d
assert g.Get() == R.Cancel and not [s for s in said if s.startswith("Unknown")]

# letters that fit two settings say so and change nothing; a full name is never one of them
g = ask.Custom.GetPoint()
for n in ("Head", "HeadCourse", "Height", "Style", "Mirror", "EndsFlat", "2D", "Up"):
    g.AddOption(n)
g.AcceptUndo(True)
fi.script(("type", "he"), ("type", "head"), "esc")
assert g.Get() == R.Option and g.OptionIndex() == 1 and said[-1] == "Mind Canvas: he could be Head, Head course or Height.", said[-1]
# what Rhino already does with a word while it waits for a point stays: its snaps, numbers, Undo, aliases that run inside a command
for t in ("end", "2", "u", "s"):
    fi.script(("type", t), "esc")
    assert g.Get() == R.Cancel and said[-1] == "Unknown command: " + t, (t, said[-1])
fi.script(("type", "m"), "esc")
assert g.Get() == R.Option and g.OptionIndex() == 5, "Move can't run inside a command, so m is free"
# where a word is the answer, only full names are settings
g = ask.Custom.GetString()
g.AddOption("Height")
fi.script(("type", "he"), "esc")
assert g.Get() == R.Cancel and said[-1] == "Unknown command: he"

# events and filters go through to Rhino's own getter
g = ask.Custom.GetPoint()
fn = lambda s, e: None
g.MouseMove += fn
g.GeometryFilter = 7
assert g._g.MouseMove.fns == [fn] and g._g.GeometryFilter == 7

# a question
fi.script(("say", "Lake house"), "enter", "esc", ("say", "x"), ("say", "5"))
assert ask.text("Name", "House") == "Lake house" and ask.text("Name", "House") == "House" and ask.text("Name", "House") is None
assert ask.text("How many", "", lambda t: int(t)) == 5 and "invalid literal" in said[-1]
fi.script(("Choose", "b"), "enter", "esc", "esc")
assert ask.pick("Which", ["a", "b"]) == 1 and ask.pick("Which", ["a", "b"], "a") == 0 and ask.pick("Which", ["a", "b"], "a") is None


# -- without a panel the options go back to the command line --------------------------------------------------------------
class Typed(fi.Getter):
    """What Rhino's own getter does with listed options."""
    turn = []

    def __init__(self):
        super(Typed, self).__init__()
        self.own = {}

    def AddOption(self, name, value="", hidden=False):
        if hidden:
            return super(Typed, self).AddOption(name, value, True)
        self.own[len(self.own) + 1] = (name, None)
        return len(self.own)

    def _valued(self, name, v):
        self.own[len(self.own) + 1] = (name, v)
        return len(self.own), v
    AddOptionDouble = AddOptionInteger = AddOptionToggle = _valued

    def AddOptionList(self, name, values, i):
        assert all(v.isalnum() for v in values), values
        return self._valued(name, i)[0]

    def ClearCommandOptions(self):
        self.own = {}
        super(Typed, self).ClearCommandOptions()

    def Get(self, up=False):
        name, v = Typed.turn.pop(0)
        self.i = next(k for k, (nm, _) in self.own.items() if nm == name)
        if hasattr(self.own[self.i][1], "CurrentValue"):
            self.own[self.i][1].CurrentValue = v
        self.v = v
        return R.Option

    def Option(self):
        return types.SimpleNamespace(CurrentListOptionIndex=self.v)


C = Rhino.Input.Custom
keep = C.GetPoint, ask.presenter
C.GetPoint, ask.presenter = Typed, lambda card: False
own = lambda v, *a: types.SimpleNamespace(CurrentValue=v)
C.OptionDouble = C.OptionInteger = C.OptionToggle = own
import System
System.Array = {getattr(System, "String", str): list}
if not hasattr(System, "String"):
    System.String = str
Typed.turn[:] = [("Height", 7.0), ("Flip", False), ("Location", 0), ("Close", None)]
g, a, b, c, d, e = getter()
assert g.Get() == R.Option and height.CurrentValue == 7.0 and g.Get() == R.Option and flip.CurrentValue is False
assert g.Get() == R.Option and g.Option().CurrentListOptionIndex == 0 and g.Get() == R.Option and g.OptionIndex() == d
C.GetPoint, ask.presenter = keep


# -- edits show at once ----------------------------------------------------------------------------------------------------
def clear():
    for x in list(doc.Objects.d.values()):
        x.IsDeleted = True
    doc.Objects.UnselectAll()
    fd.FAIL.clear()
    del said[:]
    selection.touch_model()


prm = lambda d: meta.params(doc.Objects.FindId(d.Id))
a = fd.wall(doc, engine, W, (0, 0), (20, 0))
b = fd.wall(doc, engine, W, (0, 30), (20, 30), height=96)
fi.script(("pick", a, b), ("Height", 120.0), ("Flip", True), ("Reference", "center"), "undo", "enter")
assert edit.run() == OK
assert [c.was["Height"] for c in fi.CARDS[1:4]] == [None, "10'-0\"", "10'-0\""], "different heights say so, then agree"
assert prm(a)["height"] == prm(b)["height"] == 120 and prm(a)["flip"] is True and prm(a).get("reference") != "center"
from mindcanvas import grouping
assert sorted(doc.Objects.selected) == sorted(str(i) for w in (a, b) for i in grouping.members(doc, doc.Objects.FindId(w.Id))), \
    "what was edited stays selected, whole"
# one that can't be built says why; nothing changed, the command goes on
fd.FAIL.add(str(a.Id))
del said[:]
fi.script(("pick", a), ("Height", 60.0), "enter")
edit.run()
assert prm(a)["height"] == 120 and any("Nothing changed" in s for s in said), said
fd.FAIL.clear()

fi.script(("pick", a), ("Start", "Miter"), ("Priority", 2), "enter")
assert join.run() == OK and prm(a)["joins"] == {"start": "miter"} and prm(a)["join_priority"] == 2
fi.script(("pick", a), ("Start", "Auto"), ("Priority", 0), "Report", "esc")
join.run()
assert not prm(a).get("joins") and "join_priority" not in prm(a) and any("joins" in s for s in said)

fi.script(("pick", a), ("System", "metal"), ("Spacing", 24), ("Gauge", "16"), "enter")
assert framing.run() == OK
o, = prm(a)["overrides"].values()
assert o == {"system": "metal", "spacing": 24, "gauge": 16}, o
assert fi.CARDS[1].option("System").labels and fi.CARDS[1].was["Spacing"] == "1'-4\""

fi.script(("pick", a), ("Assembly", P), "undo", ("Assembly", P), "enter")
assert assembly.run() == OK and meta.get(doc.Objects.FindId(a.Id), meta.ASSEMBLY) == P

# the layers of one wall
n0 = len(library.get().assembly(W)["layers"])
fi.script(("pick", b), ("Layer", 1), ("Thickness", "1-1/2"), "Insert", ("Choose", layers.CUSTOM_SOLID), ("Choose", "White Oak"), ("say", "thick"), ("say", "3/4"),
          "Remove", "undo", "Mirror", "Reset", "enter")
assert layers.run() == OK and "layers" not in prm(b)
now = [c for c in fi.CARDS if c.option("Layer")]
assert len(now[3].option("Layer").values) == n0 + 1 and any("Try a thickness" in s for s in said), said
assert "White Oak" in now[3].option("Layer").labels[1]

# match: what it copies is a setting, not a word in the command line
fi.script(("pick", b), ("Match", 1), ("pick", a), "enter")
assert match.run() == OK and meta.get(doc.Objects.FindId(a.Id), meta.ASSEMBLY) == W

# a drawing tool: the style is a list in the panel, the arc a button
clear()
ui.set_current_assembly("wall", W, doc)
fi.script(("Style", P), (0, 0), "Arc", (5, 2), "Line", (10, 0), "undo", (12, 0), "enter", "esc")
assert drawwall.run() == OK
w, = meta.all_drivers(doc, "wall")
assert meta.get(w, meta.ASSEMBLY) == P and ui.current_assembly(lib, "wall", doc) == P
assert fi.CARDS[0].option("Style").look == "style:wall" and fi.CARDS[0].undo

# -- every command file goes through ask.py ---------------------------------------------------------------------------------
ROOT = library.ROOT
allowed = {"RhinoGet.GetRectangle", "RhinoGet.Get2dRectangle"}      # a window dragged in the view, no typing
for path in sorted(glob.glob(os.path.join(ROOT, "mindcanvas", "**", "*.py"), recursive=True)):
    name = os.path.relpath(path, os.path.join(ROOT, "mindcanvas")).replace(os.sep, "/")
    if name in ("ask.py", "updates_typed.py"):          # updates_typed: for the day no window can open
        continue
    src = open(path, encoding="utf-8").read()
    for bad in (r"Rhino\.Input\.Custom\.Get(?!BaseClass)\w+", r"\bShow(ListBox|EditBox|ComboListBox|NumberBox|CheckListBox)\(", r"^RI = Rhino\.Input"):
        m = re.search(bad, src, re.M)
        assert m is None or name == "eto/cabinetstyle.py" and "EditBox" in m.group(0), "{} asks in Rhino's own way: {}".format(name, m.group(0))
    for m in re.finditer(r"RhinoGet\.\w+", src):
        assert m.group(0) in allowed, (name, m.group(0))
    if name.startswith("cmd/") and "RI." in src:
        assert re.search(r"^RI = ask$", src, re.M), name
print("test_ask: OK")
