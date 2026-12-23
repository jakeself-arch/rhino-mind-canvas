"""Scripted command-line input for the offline tests of tools. script(steps) replaces Rhino.Input; each Get()
takes the next step:

    (x, y) or (x, y, z)     a click there (the mouse handlers run first, drawing into a Display that only checks)
    Mouse((x, y), ...)      the same with more to say: a move without a click, Rhino's own snap, Shift, a typed point
    ("pick", obj, ...)      objects clicked (the filter has to take them)
    "enter" "esc" "undo"    that key
    "stop"                  the toolbar's message
    "Name"                  what a click in the panel does: a button, or a check box that turns over
    ("Height", 9.0)         a number set in the panel (model units); ("Location", 2) picks a value, ("Title", "x") a text
    ("say", "9'")           an answer typed into the box of a question
    ("type", "Height")      a word typed in the command line; ("type", "Height", "9'") with a value. Like Rhino, it only knows
                            the full names it was given

CARDS: what the panel was given each time, newest last (ask.Card).
The view is a plan of 800 by 600 pixels, `VIEW.scale` pixels to a foot. Osnap and SmartTrack are off, as nothing in most tests
is about them: AIDS and TRACK are Rhino's settings."""
import types

import Rhino

import fakepanel

G = Rhino.Geometry
R = types.SimpleNamespace(Cancel=1, Nothing=2, Option=3, Undo=6, Point=8, Object=12, String=13, CustomMessage=14, ExitRhino=90)
KEYS = {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo, "stop": R.CustomMessage}
DRAWN, PROMPTS, CARDS = [], [], fakepanel.CARDS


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


class Eye(Camera):
    """A real perspective: from `at` to `to`, both (x, y, z), with a lens of `lens` pixels."""
    Id, IsParallelProjection = "eye", False

    def __init__(self, at, to, lens=900.0):
        V = G.Vector3d
        unit = lambda v: V(v.X / v.Length, v.Y / v.Length, v.Z / v.Length)
        self.at, self.lens, self.plane_z = at, lens, 0.0
        self.w = unit(V(to[0] - at[0], to[1] - at[1], to[2] - at[2]))
        self.u = unit(V(self.w.Y, -self.w.X, 0))
        self.v = V.CrossProduct(self.u, self.w)

    def _seen(self, p):
        d = G.Vector3d(p.X - self.at[0], p.Y - self.at[1], p.Z - self.at[2])
        return d * self.u, d * self.v, d * self.w

    def WorldToClient(self, p):
        x, y, z = self._seen(p)
        return types.SimpleNamespace(X=400 + x / z * self.lens, Y=300 - y / z * self.lens)

    def GetFrustumLine(self, x, y):
        d = self.w + self.u * ((x - 400) / self.lens) + self.v * ((300 - y) / self.lens)
        a, b = G.Point3d(*self.at) + d * 1.0, G.Point3d(*self.at) + d * 2000.0
        return True, types.SimpleNamespace(From=a, To=b, Direction=G.Vector3d(b.X - a.X, b.Y - a.Y, b.Z - a.Z))

    def GetWorldToScreenScale(self, p):
        return True, self.lens / self._seen(p)[2]


VIEW = Camera()
AIDS = types.SimpleNamespace()
TRACK = types.SimpleNamespace()
ALIASES = {"S": "'_Snap", "M": "_Move"}


class AliasList(object):
    @staticmethod
    def IsAlias(name):
        return name.upper() in ALIASES

    @staticmethod
    def GetMacro(name):
        return ALIASES.get(name.upper())


def aids(**k):
    """Rhino's drawing aids, back to these and then changed by name."""
    AIDS.__dict__.update(Osnap=False, OsnapModes=0, Ortho=False, OrthoAngle=1.5707963267948966, GridSnap=False, OsnapPickboxRadius=12)
    TRACK.__dict__.update(UseSmartTrack=False, SmartOrtho=False, ActivationDelayMilliseconds=300, MaxSmartPoints=4)
    for name, v in k.items():
        assert name in AIDS.__dict__ or name in TRACK.__dict__, name
        setattr(AIDS if name in AIDS.__dict__ else TRACK, name, v)


class Mouse(object):
    """at: where the mouse is, or None for typed coordinates (shown: Rhino draws the typed point before it ends; the mouse is
    then where the view says, or `rests` there); to: where Rhino puts the point (its own snap); click: False
    only moves; event: the snap Rhino names; late: Rhino only tells about its snap when it draws, not when the mouse moves."""

    def __init__(self, at, to=None, click=True, shift=False, event="None", late=False, shown=False, rests=None):
        self.at, self.to, self.click, self.shift, self.event, self.late = at, to or at, click, shift, event, late
        self.shown, self.rests = shown, rests


class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self


KEYBOARD = Event()                  # RhinoApp.KeyboardEvent: a key's number


class Display(object):
    DpiScale = 1.0

    def __getattr__(self, name):
        def call(*a):
            for x in a:
                assert x is not None, name
            DRAWN.append((name, a))
        return call


class Getter(object):
    steps = []

    def __init__(self):
        self.MouseMove, self.DynamicDraw = Event(), Event()
        self.names, self.message, self.empty, self.undo = [], None, False, False

    filter = None

    def SetCustomGeometryFilter(self, f):
        self.filter = f

    def Object(self, i):
        return types.SimpleNamespace(Object=lambda: self.picked[i], Curve=lambda: self.picked[i].Geometry)

    def StringResult(self):
        return None

    def SetCommandPrompt(self, s):
        self.prompt = s
        PROMPTS.append(s)

    def AddOption(self, name, value="", hidden=False):
        assert name.isalnum(), name
        assert hidden, name + " would show in Rhino's command line"
        assert name.lower() not in [n.lower() for n in self.names], name + " twice"
        self.names.append(name)
        return 10 + len(self.names)             # Rhino's numbers are its own

    def ClearCommandOptions(self):
        self.names = []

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

    def GetMultiple(self, a, b):
        return self.Get()

    def GetLiteralString(self):
        return self.Get()

    def CommandResult(self):
        return 0

    def Get(self, up=False):
        self.value = None
        s = Getter.steps.pop(0) if Getter.steps else "esc"
        if isinstance(s, tuple) and not isinstance(s[0], str):
            s = Mouse(s)
        if isinstance(s, Mouse):
            self.p = G.Point3d(*s.to)
            if s.at is None:                            # typed: the mouse stays where it was
                if s.rests is not None:                 # it moved a little and Rhino didn't tell
                    w = Rhino.fake_view.WorldToClient(G.Point3d(*s.rests))
                    self.w = types.SimpleNamespace(X=w.X, Y=w.Y)
                for f in KEYBOARD.fns:
                    f(13)
                for f in self.DynamicDraw.fns if s.shown else ():
                    f(self, types.SimpleNamespace(CurrentPoint=self.p, Display=Display(), Viewport=Rhino.fake_view))
                return R.Point
            self.OsnapEventType = s.event
            w = Rhino.fake_view.WorldToClient(G.Point3d(*s.at))
            self.w = types.SimpleNamespace(X=w.X, Y=w.Y)
            e = types.SimpleNamespace(WindowPoint=self.w, Point=G.Point3d(*s.at) if s.late else self.p, CurrentPoint=self.p, Display=Display(), ShiftKeyDown=s.shift,
                                      Viewport=Rhino.fake_view)
            for f in self.MouseMove.fns + self.DynamicDraw.fns:
                f(self, e)
            return R.Point if s.click else self.Get()
        if s[0] == "pick":
            for o in s[1:]:
                assert self.filter is None or self.filter(o, o.Geometry, None), "it can't be clicked here"
            self.picked, self.ObjectCount = s[1:], len(s) - 1
            return R.Object
        if s in KEYS:
            assert s != "enter" or self.empty, "Enter does nothing here"
            assert s != "undo" or self.undo, "Undo does nothing here"
            assert s != "stop" or self.message, "this prompt can't be stopped"
            self.said = "mindcanvas.stop"
            return KEYS[s]
        if s[0] == "type":                              # Rhino wants the full name of an option it doesn't list
            low = [n.lower() for n in self.names]
            if s[1].lower() not in low:
                Rhino.RhinoApp.WriteLine("Unknown command: " + s[1])
                return self.Get()
            self.i, self.value = 11 + low.index(s[1].lower()), s[2] if len(s) > 2 else None
            return R.Option
        self.said = fakepanel.say(s[1]) if s[0] == "say" else fakepanel.do(*(s if isinstance(s, tuple) else (s,)))
        return R.CustomMessage

    def Point(self):
        return self.p

    def Point2d(self):
        return self.w

    def View(self):
        return types.SimpleNamespace(ActiveViewport=Rhino.fake_view)

    def OptionIndex(self):
        return self.i

    def Option(self):
        return types.SimpleNamespace(StringOptionValue=self.value)

    def CustomMessage(self):
        return self.said


def install():
    C = types.SimpleNamespace(GetPoint=Getter, GetObject=Getter, GetString=Getter, GetInteger=Getter,
                              GetObjectGeometryFilter=lambda f: f, GetOption=Getter,
                              GetBaseClass=types.SimpleNamespace(PostCustomMessage=lambda m: None))
    Rhino.Input = types.SimpleNamespace(Custom=C, GetResult=R)
    Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success=0, Cancel=1, Failure=2, Nothing=3),
                                           Command=types.SimpleNamespace(InCommand=lambda: True))
    fakepanel.install()
    Rhino.Display = types.SimpleNamespace(PointStyle=types.SimpleNamespace(RoundSimple=0))
    Rhino.ApplicationSettings = types.SimpleNamespace(
        CommandAliasList=AliasList, ModelAidSettings=AIDS, SmartTrackSettings=TRACK, OsnapModes=types.SimpleNamespace(Midpoint=1, Perpendicular=2),
        AppearanceSettings=types.SimpleNamespace(ViewportBackgroundColor=types.SimpleNamespace(R=157, G=163, B=170)))
    Rhino.fake_view = VIEW
    Rhino.RhinoApp.KeyboardEvent = KEYBOARD
    aids()


def script(*steps):
    Getter.steps = list(steps)
    del DRAWN[:], PROMPTS[:], CARDS[:]
