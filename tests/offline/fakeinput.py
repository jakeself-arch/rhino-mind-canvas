"""Scripted command-line input for the offline tests of tools. script(steps) replaces Rhino.Input; each Get()
takes the next step:

    (x, y) or (x, y, z)     a click there (the mouse handlers run first, drawing into a Display that only checks)
    Mouse((x, y), ...)      the same with more to say: a move without a click, Rhino's own snap, Shift, a typed point
    "enter" "esc" "undo"    that key
    "stop"                  the toolbar's message
    "Name"                  the option of that name; ("Height", 9.0) sets a number, ("Location", 2) picks a value
The view is a plan of 800 by 600 pixels, `VIEW.scale` pixels to a foot. Osnap and SmartTrack are off, as nothing in most tests
is about them: AIDS and TRACK are Rhino's settings.
"""
import types

import Rhino

G = Rhino.Geometry
R = types.SimpleNamespace(Cancel=1, Nothing=2, Option=3, Undo=6, Point=8, Object=12, CustomMessage=14, ExitRhino=90)
KEYS = {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo, "stop": R.CustomMessage}
DRAWN, PROMPTS = [], []


class Camera(object):
    """A plan view (or, with tilt, one that looks at the plan from the south at a slope; parallel either way)."""
    Id, IsParallelProjection, Size = "plan", True, types.SimpleNamespace(Width=800, Height=600)

    def __init__(self, scale=100.0, center=(0.0, 0.0), plane_z=0.0, tilt=0.0):
        import math
        self.scale, self.center, self.plane_z = scale, center, plane_z
        self.c, self.s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))

    def ConstructionPlane(self):
        V = G.Vector3d
        return types.SimpleNamespace(OriginZ=self.plane_z, XAxis=V(1, 0, 0), YAxis=V(0, 1, 0), ZAxis=V(0, 0, 1))

    def WorldToClient(self, p):
        up = (p.Y - self.center[1]) * self.c + p.Z * self.s
        return types.SimpleNamespace(X=400 + (p.X - self.center[0]) * self.scale, Y=300 - up * self.scale)

    def GetFrustumLine(self, x, y):
        up = (300 - y) / self.scale
        mid = G.Point3d(self.center[0] + (x - 400) / self.scale, self.center[1] + up * self.c, up * self.s)
        d = G.Vector3d(0, self.s, -self.c)
        a, b = mid + d * -1000.0, mid + d * 1000.0
        return True, types.SimpleNamespace(From=a, To=b, Direction=G.Vector3d(b.X - a.X, b.Y - a.Y, b.Z - a.Z))

    def GetWorldToScreenScale(self, p):
        return True, self.scale


VIEW = Camera()
AIDS = types.SimpleNamespace()
TRACK = types.SimpleNamespace()


def aids(**k):
    """Rhino's drawing aids, back to these and then changed by name."""
    AIDS.__dict__.update(Osnap=False, OsnapModes=0, Ortho=False, OrthoAngle=90.0, GridSnap=False, OsnapPickboxRadius=12)
    TRACK.__dict__.update(UseSmartTrack=False, SmartOrtho=True, ActivationDelayMilliseconds=300, MaxSmartPoints=4)
    for name, v in k.items():
        assert name in AIDS.__dict__ or name in TRACK.__dict__, name
        setattr(AIDS if name in AIDS.__dict__ else TRACK, name, v)


class Mouse(object):
    """at: where the mouse is, or None for typed coordinates; to: where Rhino puts the point (its own snap); click: False
    only moves; event: the snap Rhino names; late: Rhino only tells about its snap when it draws, not when the mouse moves."""

    def __init__(self, at, to=None, click=True, shift=False, event="None", late=False):
        self.at, self.to, self.click, self.shift, self.event, self.late = at, to or at, click, shift, event, late


class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self


class Display(object):
    DpiScale = 1.0

    def __getattr__(self, name):
        def call(*a):
            for x in a:
                assert x is not None, name
            DRAWN.append((name, a))
        return call


class Option(object):
    def __init__(self, value, *a):
        self.CurrentValue = value


class Getter(object):
    steps = []

    def __init__(self):
        self.MouseMove, self.DynamicDraw = Event(), Event()
        self.names, self.values, self.message, self.empty, self.undo = [], {}, None, False, False

    def SetCommandPrompt(self, s):
        self.prompt = s
        PROMPTS.append(s)

    def _add(self, name, v=None):
        assert name.isalnum(), name
        self.names.append(name)
        self.values[name] = v
        return len(self.names)

    def AddOption(self, name):
        return self._add(name)

    def AddOptionDouble(self, name, opt):
        return self._add(name, opt), opt

    def AddOptionToggle(self, name, opt):
        return self._add(name, opt), opt

    def AddOptionList(self, name, values, i):
        assert 0 <= i < len(values)
        return self._add(name, i)

    def AcceptNothing(self, on):
        self.empty = on

    def AcceptUndo(self, on):
        self.undo = on

    def AcceptCustomMessage(self, on):
        self.message = on

    def __getattr__(self, name):            # everything else: accepted and ignored
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a: None

    def Get(self):
        s = Getter.steps.pop(0) if Getter.steps else "esc"
        if isinstance(s, tuple) and not isinstance(s[0], str):
            s = Mouse(s)
        if isinstance(s, Mouse):
            self.p = G.Point3d(*s.to)
            if s.at is None:                            # typed: the mouse stays where it was
                return R.Point
            self.OsnapEventType = s.event
            w = Rhino.fake_view.WorldToClient(G.Point3d(*s.at))
            self.w = types.SimpleNamespace(X=w.X, Y=w.Y)
            e = types.SimpleNamespace(WindowPoint=self.w, Point=G.Point3d(*s.at) if s.late else self.p, CurrentPoint=self.p, Display=Display(), ShiftKeyDown=s.shift,
                                      Viewport=Rhino.fake_view)
            for f in self.MouseMove.fns + self.DynamicDraw.fns:
                f(self, e)
            return R.Point if s.click else self.Get()
        if s in KEYS:
            assert s != "enter" or self.empty, "Enter does nothing here"
            assert s != "undo" or self.undo, "Undo does nothing here"
            assert s != "stop" or self.message, "this prompt can't be stopped"
            return KEYS[s]
        name, v = s if isinstance(s, tuple) else (s, None)
        assert name in self.names, "{}: only {}".format(name, self.names)
        self.i = self.names.index(name) + 1
        if v is not None:
            if hasattr(self.values[name], "CurrentValue"):
                self.values[name].CurrentValue = v
            else:
                self.picked = v
        return R.Option

    def Point(self):
        return self.p

    def Point2d(self):
        return self.w

    def View(self):
        return types.SimpleNamespace(ActiveViewport=Rhino.fake_view)

    def OptionIndex(self):
        return self.i

    def Option(self):
        return types.SimpleNamespace(CurrentListOptionIndex=self.picked)

    def CustomMessage(self):
        return "mindcanvas.stop"


def install():
    C = types.SimpleNamespace(GetPoint=Getter, OptionDouble=Option, OptionToggle=Option, GetObject=Getter,
                              GetObjectGeometryFilter=lambda f: f, GetOption=Getter,
                              GetBaseClass=types.SimpleNamespace(PostCustomMessage=lambda m: None))
    Rhino.Input = types.SimpleNamespace(Custom=C, GetResult=R)
    Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success=0, Cancel=1, Failure=2),
                                           Command=types.SimpleNamespace(InCommand=lambda: True))
    Rhino.Display = types.SimpleNamespace(PointStyle=types.SimpleNamespace(RoundSimple=0))
    Rhino.ApplicationSettings = types.SimpleNamespace(
        ModelAidSettings=AIDS, SmartTrackSettings=TRACK, OsnapModes=types.SimpleNamespace(Midpoint=1, Perpendicular=2),
        AppearanceSettings=types.SimpleNamespace(ViewportBackgroundColor=types.SimpleNamespace(R=157, G=163, B=170)))
    Rhino.fake_view = VIEW
    aids()


def script(*steps):
    Getter.steps = list(steps)
    del DRAWN[:], PROMPTS[:]
