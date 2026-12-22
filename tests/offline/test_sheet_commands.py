"""The drawing set commands from start to end with scripted answers, on the stand-in document.

    python3 tests/offline/test_sheet_commands.py
"""

import os
import re
import sys
import traceback
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sheet_doc as sd  # noqa: E402
import sheet_house as sh  # noqa: E402

RI = sd.Rhino.Input
SCRIPT = []                 # what "he" does next: "Enter", "Esc", ("Option",) or ("Option", value), a text, an object, a point
PROMPTS = []


class GetResult(object):
    Nothing, Option, Object, Point, String, Cancel = "nothing", "option", "object", "point", "string", "cancel"


class Result(object):
    Success, Cancel, Nothing, Failure = "success", "cancel", "nothing", "failure"


class Toggle(object):
    def __init__(self, v, off, on):
        self.CurrentValue = v


class Double(object):
    def __init__(self, v, lo=None, hi=None):
        self.CurrentValue = v


class Getter(object):
    def __init__(self):
        self.options, self.prompt = [], ""
        self.filter = None

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return lambda *a, **k: None

    def SetCommandPrompt(self, s):
        self.prompt = s

    def _add(self, name, values=None, obj=None):
        for x in [name] + list(values or []):
            assert re.match(r"^[A-Za-z][A-Za-z0-9_]*$", x), "Rhino does not take the option name '{}'".format(x)
        self.options.append((name, values, obj))
        return len(self.options)

    def AddOption(self, name, value=None):
        return self._add(name)

    def AddOptionToggle(self, name, t):
        return self._add(name, None, t), t

    def AddOptionDouble(self, name, t):
        return self._add(name, None, t), t

    def AddOptionList(self, name, values, cur):
        assert 0 <= cur < len(values)
        return self._add(name, values)

    def SetCustomGeometryFilter(self, f):
        self.filter = f

    def SetDefaultString(self, s):
        self.default = s

    def Get(self):
        PROMPTS.append(self.prompt)
        assert SCRIPT, "no answer left for: " + self.prompt
        a = SCRIPT.pop(0)
        self.answer = a
        if a == "Enter":
            return GetResult.Nothing
        if a == "Esc":
            return GetResult.Cancel
        if isinstance(a, tuple):
            i = next((i for i, o in enumerate(self.options) if o[0] == a[0]), None)
            assert i is not None, "no option {} in {}".format(a[0], [o[0] for o in self.options])
            self.index = i + 1
            name, values, obj = self.options[i]
            if obj is not None:
                obj.CurrentValue = a[1]
            self.list_index = values.index(a[1]) if values else 0
            return GetResult.Option
        if isinstance(a, sd.Point3d):
            return GetResult.Point
        if isinstance(a, sd.RhinoObject):
            assert self.filter is None or self.filter(a, a.Geometry, None), "it can't be clicked here"
            return GetResult.Object
        assert isinstance(a, str)
        return GetResult.String

    GetLiteralString = Get

    def OptionIndex(self):
        return self.index

    def Option(self):
        return types.SimpleNamespace(CurrentListOptionIndex=self.list_index)

    def Point(self):
        return self.answer

    def StringResult(self):
        return self.answer

    def Object(self, i):
        return types.SimpleNamespace(Object=lambda: self.answer)


RI.GetResult = GetResult
RI.Custom = types.SimpleNamespace(GetOption=Getter, GetObject=Getter, GetString=Getter, GetPoint=Getter, OptionToggle=Toggle, OptionDouble=Double,
                                  GetObjectGeometryFilter=lambda f: f)
RI.RhinoGet = types.SimpleNamespace(GetRectangle=lambda: (Result.Success, SCRIPT.pop(0)))
sd.Rhino.Commands.Result = Result
sd.Rhino.Commands.Command = types.SimpleNamespace(InCommand=lambda: False, EndCommand=None)


class Event(list):
    def __iadd__(self, f):
        self.append(f)
        return self

    def __isub__(self, f):
        self.remove(f)
        return self


for _where, _names in ((sd.Rhino.RhinoDoc, ("AddRhinoObject", "DeleteRhinoObject", "UndeleteRhinoObject", "ReplaceRhinoObject",
                                            "ModifyObjectAttributes", "CloseDocument")),
                       (sd.Rhino.RhinoApp, ("Idle",)), (sd.Rhino.Commands.Command, ("EndCommand",))):
    for _n in _names:
        setattr(_where, _n, Event())
sd.Rhino.Display.RhinoView = types.SimpleNamespace(Rename=Event(), Destroy=Event())
sd.Rhino.Display.DisplayPipeline = types.SimpleNamespace(DrawForeground=Event())
CHOICES = []
sd.Rhino.UI.Dialogs = types.SimpleNamespace(ShowListBox=lambda title, msg, items, default: CHOICES.pop(0) if CHOICES else default)

from mindcanvas.cmd import adddrawing, editdrawing, mark, printcheck, refreshdrawings, renumber, sheets  # noqa: E402
from mindcanvas.cmd import ui  # noqa: E402
from mindcanvas.sheets import panel, store, watch  # noqa: E402

ui.Result = Result


def do(cmd, *script):
    SCRIPT[:] = list(script)
    del sd.SAID[:]
    r = cmd.run()
    assert not SCRIPT, "left over: {}".format(SCRIPT)
    return r, "\n".join(sd.SAID)


def house():
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    r, said = do(sheets, "Enter")
    assert r == Result.Success and "Made A-001 Cover sheet" in said, said
    return H


def entry(H, title):
    return next(e for e in store.read(H.doc).entries.values() if e.d.title == title)


def test_sheets():
    H = house()
    r, said = do(sheets, "Enter")
    assert "Nothing is missing" in said and "0 drawings brought up to date" in said, said
    r, said = do(sheets, ("Project",), "Lake house", "Enter", "Enter", "Enter", "Enter", "Esc")
    assert r == Result.Cancel and store.project(H.doc)["Project name"] == "Lake house"
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    r, said = do(sheets, ("Size", "ARCH_C"), ("Numbers", "Dot_A1_1"), ("Schedules", False), "Enter")
    assert "A1.1 First floor plan" in said and "Schedules" not in said, said
    assert H.doc.Views.pages[0].PageWidth == 24
    H = sd.Doc()
    r, said = do(sheets, "Enter")
    assert "nothing to draw yet" in said or "Cover" in said, said


def test_refresh():
    H = house()
    r, said = do(refreshdrawings)
    assert said.startswith("0 drawings brought up to date"), said
    H.box(33, 14, 0, 35, 16, 2.0, role="cabinet")
    r, said = do(refreshdrawings)
    assert not said.startswith("0 ") and "unchanged" in said, said
    r, said = do(refreshdrawings)
    assert said.startswith("0 drawings brought up to date"), said
    sd.Doc()
    r, said = do(refreshdrawings)
    assert "MCSheets makes them" in said


def test_add():
    H = house()
    P = sd.Point3d
    r, said = do(adddrawing, ("Section",), P(36, -5, 0), P(36, 30, 0), P(60, 10, 0), "Enter")
    assert r == Result.Success and "Section C is 1 on A-302" in said or "on A-30" in said, said
    e = entry(H, "Section C")
    assert e.d.z == (-1, 0, 0)                      # clicked east of the line: it looks east
    r, said = do(adddrawing, ("Interior",), P(0.5, 5, 0), P(18, 5, 0), ("DepthFeet", 11.0), P(9, 9, 0), "Kitchen")
    assert "Kitchen is 1 on A-401" in said and "1/2" in said, said
    pg = next(p for p in store.read(H.doc).pages if p.sheet.number == "A-301")
    H.doc.Views.ActiveView = pg.view
    r0 = pg.sheet.placed[0].rect
    x, y = 0.5 * (r0[0] + r0[2]), 0.5 * (r0[1] + r0[3])
    r, said = do(adddrawing, ("Detail",), [P(x - 1, y - 1, 0), P(x + 1, y - 1, 0), P(x + 1, y + 1, 0), P(x - 1, y + 1, 0)], "Wall base")
    assert "Wall base is 1 on A-501" in said, said
    d = entry(H, "Wall base").d
    assert abs(d.size()[0] - 2 * 32 / 12.0) < 1e-6
    r, said = do(adddrawing, "Enter", [P(0, 0, 0), P(1, 0, 0), P(1, 1, 0), P(0, 1, 0)])
    assert r == Result.Cancel and "over a drawing" in said
    CHOICES[:] = ["Curtain wall schedule"]
    r, said = do(adddrawing, ("Roof",), "Enter")
    assert "Roof plan is" in said


def test_edit():
    H = house()
    det = lambda t: next(o for p in store.read(H.doc).pages for o in p.details.values() if store.text(o, store.ID) == entry(H, t).id)
    r, said = do(editdrawing, det("South elevation"), ("Title",), "Street side", ("Scale",), ("Type",), "1/8", ("Number",), "3", ("Tags",),
                 ("Window", False), "Enter", "Enter")
    e = entry(H, "Street side")
    assert e.d.scale == 96 and store.read(H.doc).places()[e.id] == (3, "A-201") and not any("tag|" in store.text(o, store.KEY) for o in e.symbols)
    assert store.read(H.doc).places()[entry(H, "East elevation").id] == (1, "A-201")            # they swapped numbers
    r, said = do(editdrawing, det("Street side"), ("Scale",), ("s1_4",), ("Number",), "x", "Enter")
    assert "is not a number" in said and entry(H, "Street side").d.scale == 48
    r, said = do(editdrawing, entry(H, "Section B").cutline, ("Flip",), ("Depth",), "10'", ("PutTagsBack",), ("Remove",), ("Remove",))
    assert "Section B is out of the set" in said and "Section B" not in [x.d.title for x in store.read(H.doc).entries.values()]
    r, said = do(editdrawing, det("First floor plan"), ("CutHeight",), "5'", "Enter")
    assert entry(H, "First floor plan").d.height == 60
    r, said = do(editdrawing, det("Door schedule"), ("Title",), "Doors", "Enter")
    from mindcanvas.sheets import board
    assert "DOORS" in [board.plain(o) for o in entry(H, "Doors").cells.values()]
    r, said = do(sheets, ("RemovedOnesToo",), "Enter")


def test_mark():
    H = house()
    plan = entry(H, "First floor plan")
    tag = next(o for o in plan.symbols if store.text(o, store.KEY).startswith("tag|window"))
    m = tag.Attributes.GetUserString("Mark")
    r, said = do(mark, tag, "W9", "Enter")
    assert "windows are W9" in said or "1 window is W9" in said, said
    plan = entry(H, "First floor plan")
    assert any(o.Attributes.GetUserString("Mark") == "W9" for o in plan.symbols)
    tag = next(o for o in plan.symbols if o.Attributes.GetUserString("Mark") == "W9")
    r, said = do(mark, tag, "auto", "Enter")
    assert m in said, said


def test_check():
    H = house()
    r, said = do(printcheck, ("Done",))
    assert "Worth a look:" in said and "Fix before printing:" not in said, said
    H.box(33, 14, 0, 35, 16, 2.0, role="cabinet")
    next(p for p in H.doc.Views.pages if p.PageName.startswith("A-102")).PageName = "A-101 Roof"
    r, said = do(printcheck, ("Show",), ("FixAll",), ("List",), ("Done",))
    assert "2 sheets are numbered A-101" in said and "is now A-102" in said and "0 to fix before printing" in said, said


def test_renumber():
    H = house()
    v = next(p for p in H.doc.Views.pages if p.PageName.startswith("A-301"))
    v.PageName = "A-309 Building sections"
    r, said = do(renumber, "Enter")
    assert "A-309 is now A-301" in said, said
    r, said = do(renumber, ("Style", "Plain_A101"), "Enter")
    assert "A-301 is now A301" in said and "A301 to" not in said


def test_hook():
    assert panel.register() in (0, len(panel.COMMANDS))
    from mindcanvas import boot
    for _, _, c, _, _ in panel.COMMANDS:
        src = open(os.path.join(sd.ROOT, "commands", c + ".py")).read()
        name = re.search(r'boot.run\("(\w+)"\)', src).group(1)
        assert os.path.exists(os.path.join(sd.ROOT, "mindcanvas", "cmd", name + ".py")), name
    assert boot is not None
    watch.enable()
    watch.disable()


# -- Undo and Redo, the way Rhino does them: objects go and come, layouts don't ----------------------------------------------
class Steps(object):
    """One document's undo stack. keep=False: Redo doesn't even bring back what was on a layout."""

    def __init__(self, doc, keep=True):
        self.doc, self.keep, self.back, self.forth, self.records = doc, keep, [], [], 0
        doc.BeginUndoRecord = self._record

    def _record(self, name):
        self.records += 1
        return 1

    def _now(self):
        return dict((i, (o, o.Attributes, o.IsDeleted)) for i, o in self.doc.Objects.all.items())

    def _set(self, state):
        O = self.doc.Objects
        O.all = dict((i, x[0]) for i, x in state.items())
        for o, a, gone in state.values():
            o.Attributes, o.IsDeleted = a, gone

    def do(self, fn, *a):
        was, self.doc.undo_events = self._now(), []
        out = fn(*a)
        self.back.append((was, self._now(), self.doc.undo_events))
        self.forth = []
        return out

    def _step(self, frm, to, which, created_by_redo):
        was, now, events = frm.pop()
        self._set(was if which == 0 else now)
        self.doc.undo_events = []
        e = types.SimpleNamespace(Document=self.doc, CreatedByRedo=created_by_redo)
        for _, fn in events:
            fn(None, e)
        to.append((was, now, self.doc.undo_events))
        if which and not self.keep:
            there = set(p.MainViewport.Id for p in self.doc.Views.pages)
            for o in self.doc.Objects.live():
                if o.Attributes.Space == "PageSpace" and o.Attributes.ViewportId not in there:
                    o.IsDeleted = True

    def undo(self, idle=True):
        self._step(self.back, self.forth, 0, False)
        if idle:
            self.idle()

    def redo(self, idle=True):
        self._step(self.forth, self.back, 1, True)
        if idle:
            self.idle()

    def idle(self):
        n = self.records
        del sd.SAID[:]
        watch._on_idle()
        assert self.records == n, "a new undo record after Undo or Redo ends Redo"


def tabs(H):
    return [v.PageName for v in H.doc.Views.pages]


def once(H):
    """Every drawing is on one sheet, once, and shown at its scale."""
    b = store.read(H.doc)
    at = [pl.drawing for p in b.pages for pl in p.sheet.placed]
    assert sorted(at) == sorted(b.entries), (len(at), len(b.entries))
    stray = [o for o in H.doc.Objects if o.Attributes.Space == "PageSpace" and H.doc.Views.Find(o.Attributes.ViewportId) is None]
    assert not stray, len(stray)
    return b


def edited():
    """A set, then his own work on it: a line on A-101, a title moved, a text typed in the index."""
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    S = Steps(H.doc)
    r, said = S.do(do, sheets, "Enter")
    assert r == Result.Success, said

    def his():
        p = next(p for p in store.read(H.doc).pages if p.sheet.number == "A-101")
        a = store.on_page(sd.Attributes(), p.view)
        a.Name = "his line"
        H.doc.Objects.Add(sd.LineCurve(sd.Point3d(3, 3, 0), sd.Point3d(5, 3, 0)), a)
        t = next(o for o in p.symbols if store.text(o, store.PART) == store.TITLE and isinstance(o, sd.InstanceObject) and
                 store.text(o, store.KEY).count("|") == 1)
        H.doc.Objects.Transform(t.Id, sd.Transform.Translation(1.5, 0.25, 0), True)
        H.at = H.doc.Objects.FindId(t.Id).InsertionPoint
    S.do(his)
    return H, S


def his_work_is_there(H, title=True):
    p = next(p for p in store.read(H.doc).pages if p.sheet.number == "A-101")
    on = [o for o in H.doc.Objects if o.Attributes.ViewportId == p.view.MainViewport.Id]
    assert len([o for o in on if o.Attributes.Name == "his line"]) == 1
    ts = [o for o in p.symbols if store.text(o, store.PART) == store.TITLE and isinstance(o, sd.InstanceObject) and store.text(o, store.KEY).count("|") == 1]
    assert len(ts) == 1 and ts[0].InsertionPoint.DistanceTo(H.at) < 1e-6
    assert len([o for o in p.symbols if store.text(o, store.PART) == store.BLOCK]) == 1


def test_redo_refresh():
    H, S = edited()
    before = tabs(H)
    S.undo(), S.undo()
    assert not tabs(H) and not store.read(H.doc).entries and not sd.SAID, sd.SAID
    S.redo()
    assert not tabs(H) and "Type RS" in sd.SAID[0] and "A-101 First floor plan" in sd.SAID[0], sd.SAID
    S.redo()
    r, said = do(printcheck, ("List",), ("Done",))
    assert "The sheet A-101 First floor plan did not come back with Redo." in said and "not on any sheet" not in said, said
    r, said = S.do(do, refreshdrawings)
    assert "put back after a Redo. 0 drawings brought up to date" in said, said
    assert tabs(H) == before
    b = once(H)
    his_work_is_there(H)
    r, said = do(printcheck, ("Done",))
    assert "Fix before printing" not in said, said
    r, said = do(refreshdrawings)
    assert "put back" not in said and said.startswith("0 drawings") and "corrected" not in said and tabs(H) == before, said
    calls = [o for e in b.entries.values() for o in e.symbols if store.text(o, store.KEY).startswith("call|")]
    assert calls and all((o.Attributes.GetUserString("Sheet") or "A-").startswith("A-") for o in calls)


def test_redo_again_and_again():
    H, S = edited()
    before = tabs(H)
    S.undo(), S.undo(), S.redo(), S.redo()
    S.do(do, refreshdrawings)
    S.undo()                                             # the refresh that put them back
    assert not tabs(H)
    r, said = S.do(do, refreshdrawings)
    assert "put back" in said and tabs(H) == before, said
    once(H)
    his_work_is_there(H)
    S.undo(), S.redo()
    assert not tabs(H) and "Type RS" in sd.SAID[0]
    S.do(do, refreshdrawings)
    assert tabs(H) == before
    once(H)
    his_work_is_there(H)


def test_redo_sheets():
    H, S = edited()
    before = tabs(H)
    S.undo(), S.undo(), S.redo(), S.redo()
    r, said = S.do(do, sheets, "Enter")
    assert "put back" in said and "Made " not in said and "Nothing is missing" not in said and tabs(H) == before, said
    once(H)
    his_work_is_there(H)


def test_redo_check_fixes_it():
    H, S = edited()
    before = tabs(H)
    S.undo(), S.undo(), S.redo(), S.redo()
    r, said = do(printcheck, ("Fix",), ("Done",))
    assert "put back" in said and "0 to fix before printing" in said and tabs(H) == before, said
    once(H)


def test_redo_without_the_objects():
    H, S = edited()
    S.keep = False
    before = tabs(H)
    S.undo(), S.undo(), S.redo()
    r, said = S.do(do, refreshdrawings)
    assert "put back" in said and tabs(H) == before, said
    b = once(H)
    for p in b.pages:
        assert len([o for o in p.symbols if store.text(o, store.PART) == store.BLOCK]) == 1, p.sheet.number


def test_undo_and_redo_at_once():
    H, S = edited()
    before = tabs(H)
    S.undo(False), S.undo(False), S.redo(False)
    S.redo()
    assert tabs(H) == before and not sd.SAID
    once(H)
    S.undo(), S.undo()
    assert not tabs(H)


def test_deleted_layout_stays_deleted():
    H, S = edited()
    v = next(p for p in H.doc.Views.pages if p.PageName.startswith("A-102"))
    v.Close()
    r, said = do(refreshdrawings)
    r, said = do(sheets, "Enter")
    assert "put back" not in said and not any(n.startswith("A-102") for n in tabs(H)), said
    r, said = do(printcheck, ("Done",))
    assert "Roof plan is not on any sheet" in said and "Redo" not in said


def test_redo_failure_leaves_nothing_half():
    H, S = edited()
    before = tabs(H)
    S.undo(), S.undo(), S.redo(), S.redo()
    n = len(H.doc.Objects.live())
    real, count = H.doc.Views.AddPageView, [0]

    def add(*a):
        count[0] += 1
        return real(*a) if count[0] < 4 else None
    H.doc.Views.AddPageView = add
    r, said = do(refreshdrawings)
    assert "could not be put back" in said and not tabs(H), said
    H.doc.Views.AddPageView = real
    r, said = do(refreshdrawings)
    assert "put back" in said and tabs(H) == before, said
    once(H)
    his_work_is_there(H)


def test_redo_number_taken():
    H, S = edited()
    S.undo(), S.undo(), S.redo(), S.redo()
    H.doc.Views.AddPageView("A-101 Another plan", 36, 24)
    r, said = do(refreshdrawings)
    ns = [n.split(" ")[0] for n in tabs(H)]
    assert len(ns) == len(set(ns)) == 7, ns
    once(H)


if __name__ == "__main__":
    names = sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]
    bad = 0
    for name in names:
        try:
            globals()[name]()
            print("ok   " + name)
        except Exception:
            bad += 1
            print("FAIL " + name)
            traceback.print_exc()
    print("{} of {} passed".format(len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)
