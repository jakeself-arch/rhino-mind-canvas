"""The cabinet commands and windows without Rhino: scripted clicks through MCCabinet, MCCabinetPiece,
MCCabinetDim and MCCabinetStyle, and the two windows on stand-in Eto controls. It checks the logic between
the controls and the model, not how Rhino draws them. python tests/offline/test_cabinet_ui.py"""
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cabinet_doc
import Rhino
import System
import scriptcontext

G = Rhino.Geometry


# -- stand-ins ----------------------------------------------------------------------------------------------
class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self

    def __isub__(self, fn):
        self.fns.remove(fn)
        return self

    def __call__(self, *a):
        for f in list(self.fns):
            f(*(a or (None, types.SimpleNamespace())))


EVENTS = ("Click", "LostFocus", "KeyDown", "SelectedIndexChanged", "CheckedChanged", "MouseDown", "MouseMove", "MouseUp",
          "MouseLeave", "Paint", "SizeChanged", "Closed", "Closing", "Shown")


class Control(object):
    """Keeps what is set on it; index and check changes fire their event as Eto does."""

    def __init__(self, *a):
        object.__setattr__(self, "v", {"Text": "", "Checked": False, "SelectedIndex": -1, "DataStore": [], "Enabled": True})
        for e in EVENTS:
            self.v[e] = Event()
        self.Items = self.Rows = self.Pages = Adder()

    def __getattr__(self, k):
        if k in self.v:
            return self.v[k]
        if k in ("AddRow", "Invalidate", "Focus", "SelectAll", "BringToFront", "Show"):
            return lambda *a: None
        if k == "Font":
            return types.SimpleNamespace(Family=None, Size=9)
        raise AttributeError(k)

    def __setattr__(self, k, val):
        old = self.v.get(k)
        self.v[k] = val
        if k == "SelectedIndex" and old != val:
            assert -1 <= val < max(1, len(self.v["DataStore"])), "no such row"
            self.v["SelectedIndexChanged"]()
        if k == "Checked" and old != val:
            self.v["CheckedChanged"]()

    @property
    def SelectedValue(self):
        return self.v["DataStore"][self.v["SelectedIndex"]]

    def Close(self):
        self.v["Closed"]()


class Adder(list):
    Add = list.append


class Namespace(types.ModuleType):
    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        c = type(k, (Control,), {})
        setattr(self, k, c)
        return c


class Enum(object):
    def __getattr__(self, k):
        return k


def color(*a):
    assert len(a) == 4 and all(isinstance(x, int) and 0 <= x <= 255 for x in a), a
    return a


class Graphics(object):
    def __init__(self):
        self.n = 0

    def _op(self, *a):
        self.n += 1

    FillRectangle = DrawRectangle = DrawLine = DrawText = _op

    def MeasureString(self, f, s):
        return types.SimpleNamespace(Width=6.0 * len(s), Height=12)


forms, drawing, eto = Namespace("Eto.Forms"), Namespace("Eto.Drawing"), types.ModuleType("Eto")
forms.Keys, forms.MouseButtons, forms.WrapMode, forms.BorderType = Enum(), Enum(), Enum(), Enum()
drawing.Color = types.SimpleNamespace(FromArgb=color)
drawing.Size = lambda w, h: types.SimpleNamespace(Width=w, Height=h)
drawing.Font = lambda *a: a
drawing.SystemFont, drawing.FontStyle, drawing.DashStyles = Enum(), Enum(), Enum()
drawing.Pen = lambda c, w: types.SimpleNamespace()
eto.Forms, eto.Drawing = forms, drawing
sys.modules.update({"Eto": eto, "Eto.Forms": forms, "Eto.Drawing": drawing})

doc = cabinet_doc.install()
LOG, SCRIPTS = [], []
Rhino.RhinoApp = types.SimpleNamespace(WriteLine=LOG.append, Idle=Event(), RunScript=lambda s, e: SCRIPTS.append(s) or True)
Rhino.UI = types.SimpleNamespace(RhinoEtoApp=types.SimpleNamespace(MainWindow=None),
                                 Dialogs=types.SimpleNamespace(ShowEditBox=lambda *a: (True, "Cabinet - Mine")))
System.String = str
System.Drawing = types.SimpleNamespace(Color=types.SimpleNamespace(FromArgb=lambda *a: color(*a)), Rectangle=lambda *a: a,
                                       Point=lambda x, y: types.SimpleNamespace(X=x, Y=y))
Rhino.DocObjects = types.SimpleNamespace(ObjectType=Enum())


class Opt(object):
    def __init__(self, v, *a):
        self.CurrentValue = v


R = types.SimpleNamespace(Option="option", Point="point", Nothing="nothing", Cancel="cancel", Object="object")
SCRIPT = []            # what the next getters answer: ("point", x, y) | ("option", name, value) | "enter" | "esc"
DRAWN = []


class Display(object):
    def __getattr__(self, k):
        if k.startswith("Draw"):
            return lambda *a: DRAWN.append(k)
        raise AttributeError(k)

    def Measure2dText(self, *a):
        return types.SimpleNamespace(Width=50, Height=12)


class Viewport(object):
    """A plan view: screen pixels = inches, y down."""
    Size = types.SimpleNamespace(Width=2000, Height=2000)
    CameraLocation = G.Point3d(0, 0, 100)

    def GetFrustumLine(self, x, y):
        return True, types.SimpleNamespace(From=G.Point3d(x / 12.0, -y / 12.0, 100), To=G.Point3d(x / 12.0, -y / 12.0, -10))


VIEW = types.SimpleNamespace(ActiveViewport=Viewport())


class Getter(object):
    def __init__(self):
        self.opts, self.MouseMove, self.DynamicDraw, self.i = [], Event(), Event(), 0

    def _add(self, name, kind, data=None):
        self.opts.append([name, kind, data, 0])
        return len(self.opts)

    AddOption = lambda self, n: self._add(n, "plain")
    AddOptionDouble = lambda self, n, o: (self._add(n, "value", o), o)
    AddOptionInteger = lambda self, n, o: (self._add(n, "value", o), o)
    AddOptionToggle = lambda self, n, o: (self._add(n, "value", o), o)

    def AddOptionList(self, n, vals, cur):
        assert all(v.isalnum() for v in vals), "Rhino takes letters and digits only in option names"
        return self._add(n, "list", vals)

    SetCommandPrompt = AcceptNothing = SetBasePoint = Constrain = PermitObjectSnap = lambda self, *a: None
    AddConstructionPoint = ConstrainToConstructionPlane = PermitElevatorMode = lambda self, *a: None

    def Get(self):
        step = SCRIPT.pop(0)
        if step == "enter":
            return R.Nothing
        if step == "esc":
            return R.Cancel
        if step[0] == "option":
            i, o = next((i, o) for i, o in enumerate(self.opts) if o[0] == step[1])
            self.i = i + 1
            if o[1] == "list":
                o[3] = list(o[2]).index(step[2])
            elif o[1] == "value":
                o[2].CurrentValue = step[2]
            return R.Option
        self.at = step[1:]
        p = G.Point3d(step[1] / 12.0, step[2] / 12.0, 0)
        e = types.SimpleNamespace(WindowPoint=self.Point2d(), Viewport=VIEW.ActiveViewport, Point=p, CurrentPoint=p, ShiftKeyDown=False,
                                  Display=Display())
        self.MouseMove(self, e)
        self.DynamicDraw(self, e)
        self.p = p
        return R.Point

    Point = lambda self: self.p
    Point2d = lambda self: types.SimpleNamespace(X=self.at[0], Y=-self.at[1])
    View = lambda self: VIEW
    OptionIndex = lambda self: self.i
    Option = lambda self: types.SimpleNamespace(CurrentListOptionIndex=self.opts[self.i - 1][3])


STRINGS = []
Rhino.Input = types.SimpleNamespace(GetResult=R, Custom=types.SimpleNamespace(
    GetPoint=Getter, GetOption=Getter, OptionDouble=Opt, OptionInteger=Opt, OptionToggle=Opt),
    RhinoGet=types.SimpleNamespace(GetString=lambda *a: STRINGS.pop(0)))
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Cancel="cancel", Failure="failure", Nothing="nothing"))

from mindcanvas import library, meta
from mindcanvas.cabinets import edit
from mindcanvas.cmd import cabinet, cabinetdim, cabinetpiece, cabinetstyle, ui

print_ = print


def ok(result="ok", at=None):
    assert at == result and not SCRIPT, (at, SCRIPT, LOG[-3:])


# -- MCCabinet: options, a straight run, a corner, a run that cannot be built, Enter ------------------------------
SCRIPT += [("option", "Run", "Base"), ("option", "Widest", 30 / 12.0), ("point", 0, 0), ("point", 144, 0), "enter",
           ("option", "Run", "Kitchen"), ("point", 0, 400), ("point", 100, 400), ("option", "Undo", None), ("point", 160, 400),
           ("point", 160, 280), "enter", ("point", 0, 900), ("point", 2, 900), "enter", "enter"]
ok(at=cabinet.run())
runs = edit.runs(doc)
assert len(runs) == 2 and any(d.startswith("DrawPolyline") for d in DRAWN)
assert len([o for o in doc.Objects.d.values() if not o.IsDeleted and not o.Attributes.d]) == 0, "a refused run left its line behind"
assert any("Mind Canvas:" in m for m in LOG)
a = [d for d in runs if meta.params(d)["run"] == "base"][0]
b = [d for d in runs if d is not a][0]
assert meta.params(a)["max_width"] == 30 and "max_width" not in meta.params(b)
assert meta.get(a, meta.ASSEMBLY) == "Cabinet - Shaker White"

# shelves above, and shelves by themselves
SCRIPT += [("option", "Above", "Hanging"), ("point", 0, 2000), ("point", 120, 2000), "enter",
           ("option", "Run", "Shelves"), ("option", "Above", "PlateRack"), ("option", "Above", "Bracket"), ("option", "Count", 3),
           ("point", 0, 2200), ("point", 120, 2200), "enter", "enter"]
ok(at=cabinet.run())
s1, s2 = [d for d in edit.runs(doc) if d not in runs]
s1, s2 = (s1, s2) if meta.params(s1)["run"] == "kitchen" else (s2, s1)
assert meta.params(s1)["upper_fill"] == "hanging" and meta.params(s2)["upper_fill"] == "bracket" and meta.params(s2)["count"] == 3
for d in (s1, s2):
    doc.Objects.Delete(d.Id, True)
scriptcontext.sticky.clear()

# selected lines become runs; a circle-like thing is refused
l1 = cabinet_doc.line(doc, (0, 1200), (120, 1200))
doc.Objects.UnselectAll = lambda: doc.Objects.selected.clear()
doc.Objects.Select(l1.Id)
ok(at=cabinet.run())
assert len(edit.runs(doc)) == 3

# -- MCCabinetPiece ---------------------------------------------------------------------------------------------------
fresh = lambda d: doc.Objects.FindId(d.Id)
SCRIPT += [("option", "Do", "Type"), ("option", "Type", "Sink"), ("point", 60, -20), ("point", 60, -200),
           ("option", "Do", "Width"), ("point", 60, -20), ("option", "Do", "Hold"), ("point", 60, -20), "enter"]
STRINGS += [("ok", "33")]
ok(at=cabinetpiece.run())
p = meta.params(fresh(a))["pieces"]
assert len(p) == 1 and p[0]["type"] == "sink" and p[0]["width"] == 33 and p[0]["pin"], p
SCRIPT += [("option", "Do", "Clear"), ("point", 60, -20), ("option", "Undo", None), "esc"]
ok("cancel", cabinetpiece.run())
assert meta.params(fresh(a))["pieces"] == p
SCRIPT += [("option", "Do", "Width"), ("point", 60, -20), "enter"]
STRINGS += [("ok", "nonsense")]
cabinetpiece.run()
assert meta.params(fresh(a))["pieces"] == p and "nonsense" in LOG[-1]
SCRIPT += [("option", "Do", "Equalize"), ("point", 60, -20), "enter"]
cabinetpiece.run()
assert not meta.params(fresh(a))["pieces"][0]["pin"]

# -- MCCabinetDim -------------------------------------------------------------------------------------------------------
ui.select_drivers = lambda prompt, kind=None, allow_all=False: PICK or meta.all_drivers(doc, kind)
PICK = []
SCRIPT += ["enter"]
ok(at=cabinetdim.run())
assert all(meta.params(d)["dims"] == "both" for d in edit.runs(doc))
SCRIPT += [("option", "Off", None)]
ok(at=cabinetdim.run())
assert all("dims" not in meta.params(d) for d in edit.runs(doc))

# -- the elevation window ----------------------------------------------------------------------------------------------------
from mindcanvas.eto import cabinets as window
from mindcanvas.eto import cabinetstyle as stylewin
from mindcanvas.eto import cabinetview, tiles

lib = library.get()
idle = Rhino.RhinoApp.Idle
key = lambda k, mods="": types.SimpleNamespace(Key=k, Handled=False, Modifiers=types.SimpleNamespace(HasFlag=lambda m: m == mods))
mouse = lambda x, y: types.SimpleNamespace(Location=types.SimpleNamespace(X=x, Y=y), Buttons="Primary",
                                           Modifiers=types.SimpleNamespace(HasFlag=lambda m: False))
win = window.open_editor(doc, fresh(b), lib)
assert window.open_editor(doc, fresh(b), lib) is win
c = win.ctl
u = c.run.cabinets("base")[0]
x, y, w, h = c.box(u)
win.view.control.MouseDown(None, mouse(x + w / 2, y + h / 2))
win.view.control.MouseUp(None, mouse(x + w / 2, y + h / 2))
assert win.dd_type.Enabled and win.tb_width.Text == c.info()["width"]
win.dd_type.SelectedIndex = win.types.index("drawers")
assert "pieces" not in meta.params(fresh(b))            # not yet: the model follows on the next Idle
idle()
assert meta.params(fresh(b))["pieces"][0]["type"] == "drawers"
win.tb_width.Text = "18"
win.tb_width.KeyDown(None, key("Enter"))
idle()
assert meta.params(fresh(b))["pieces"][0]["width"] == 18
win.tb_width.Text = "zz"
win.tb_width.LostFocus()
idle()
assert meta.params(fresh(b))["pieces"][0]["width"] == 18 and "zz" in win.lb_status.Text
win.dd_dims.SelectedIndex = 1
idle()
assert meta.params(fresh(b))["dims"] == "plan"
win.dd_run.SelectedIndex = 1
idle()
assert meta.params(fresh(b))["run"] == "base"
win.view.control.KeyDown(None, key("Z", "Control"))
idle()
assert meta.params(fresh(b))["run"] == "kitchen"
win.dd_above.SelectedIndex = win.above.index("floating")
idle()
win.tb_shelves.Text = "2"
win.on_shelves()
idle()
assert meta.params(fresh(b))["upper_fill"] == "floating" and int(meta.params(fresh(b))["shelf_count"]) == 2
g = Graphics()
win.view.control.Paint(None, types.SimpleNamespace(Graphics=g))
assert g.n > 50
edit.change(doc, lib, fresh(b), {"max_width": 24})       # something else changes the run: the window follows
idle()
assert win.ctl.run.st["max_width"] == 24
cabinet_doc.FAIL.add(1)                                    # the model refuses: the window goes back too
before = win.ctl.params
win.dd_dims.SelectedIndex = 0
idle()
cabinet_doc.FAIL.clear()
assert win.ctl.params == before and win.ctl.error
edit.commit(doc, lib, fresh(b), dict(before))
idle()

# -- the style window ----------------------------------------------------------------------------------------------------------
tiles.bitmap = lambda *a: cabinetview.tile(Graphics(), *(a[0], a[2], a[3], a[4])) or "bitmap"
saved = dict(lib.data["assemblies"])
if edit._model_styles() is None:
    lib.save_assembly = lambda n, d: lib.data["assemblies"].__setitem__(n, d)
doc.Objects.selected.clear()
doc.Objects.Select(a.Id)
ok(at=cabinetstyle.run())
sw = stylewin._OPEN[0]
assert [str(i) for i in sw.ids] == [str(a.Id)] and "1 run" in sw.lb_who.Text
sw.fields["front"].SelectedIndex = sw.values["front"].index("raised")
assert lib.assembly(sw.name)["front"] == "raised" and edit.style_of(lib, fresh(b))["front"] == "raised"
sw.fields["toe_height"].Text = "5"
sw.fields["toe_height"].LostFocus()
assert lib.assembly(sw.name)["toe_height"] == 5
sw.fields["toe_height"].Text = "five"
sw.fields["toe_height"].LostFocus()
assert lib.assembly(sw.name)["toe_height"] == 5 and "five" in sw.lb_status.Text
sw.ck_only.Checked = True
assert edit.is_detached(fresh(a))
sw.fields["pull"].SelectedIndex = sw.values["pull"].index("knob")
assert edit.style_of(lib, fresh(a))["pull"] == "knob" and edit.style_of(lib, fresh(b))["pull"] == "bar"
sw.ck_only.Checked = False
assert not edit.is_detached(fresh(a))
sw.on_tile("Cabinet - Two Tone Navy")
assert meta.get(fresh(a), meta.ASSEMBLY) == "Cabinet - Two Tone Navy" and ui.current_assembly(lib, "cabinet", doc) == "Cabinet - Two Tone Navy"
assert sw.values["upper_material"][0] is None
sw.on_new()
assert meta.get(fresh(a), meta.ASSEMBLY) == "Cabinet - Mine" and sw.name == "Cabinet - Mine", LOG[-1]
sw.on_pick()
assert SCRIPTS[-1] == "_MCCabinetStyle" and scriptcontext.sticky[stylewin.PICK_KEY] == [str(a.Id)]
PICK = [fresh(b)]
ok(at=cabinetstyle.run())
assert meta.get(fresh(a), meta.ASSEMBLY) == meta.get(fresh(b), meta.ASSEMBLY)
doc.Objects.selected.clear()
doc.Objects.Select(b.Id)
idle()
assert [str(i) for i in sw.ids] == [str(b.Id)]              # it follows the selection
sw.close()
win.close()
assert not idle.fns, "a closed window still listens"
assert doc.open is None
lib.data["assemblies"] = saved
print("cabinet commands and windows. OK")
