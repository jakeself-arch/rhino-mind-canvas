"""Scripted command-line input for the offline tests of tools. script(steps) replaces Rhino.Input; each Get()
takes the next step:

    (x, y) or (x, y, z)     a click there (the mouse handlers run first, drawing into a Display that only checks)
    ("pick", obj, ...)      objects clicked (the filter has to take them)
    "enter" "esc" "undo"    that key
    "stop"                  the toolbar's message
    "Name"                  what a click in the panel does: a button, or a check box that turns over
    ("Height", 9.0)         a number set in the panel (model units); ("Location", 2) picks a value, ("Title", "x") a text
    ("say", "9'")           an answer typed into the box of a question
    ("type", "Height")      the start of an option typed in the command line; ("type", "Height", "9'") with a value

CARDS: what the panel was given each time, newest last (ask.Card)."""
import types

import Rhino

import fakepanel

G = Rhino.Geometry
R = types.SimpleNamespace(Cancel=1, Nothing=2, Option=3, Undo=6, Point=8, Object=12, String=13, CustomMessage=14, ExitRhino=90)
KEYS = {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo, "stop": R.CustomMessage}
DRAWN, PROMPTS, CARDS = [], [], fakepanel.CARDS


class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self


class Display(object):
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
        assert name not in self.names, name + " twice"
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
            self.p = G.Point3d(*s)
            e = types.SimpleNamespace(WindowPoint=types.SimpleNamespace(X=10, Y=10), Point=self.p, CurrentPoint=self.p, Display=Display(),
                                      Viewport=types.SimpleNamespace(Size=types.SimpleNamespace(Width=800, Height=600)))
            for f in self.MouseMove.fns + self.DynamicDraw.fns:
                f(self, e)
            return R.Point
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
        if s[0] == "type":
            assert s[1] in self.names, (s, self.names)
            self.i, self.value = 11 + self.names.index(s[1]), s[2] if len(s) > 2 else None
            return R.Option
        self.said = fakepanel.say(s[1]) if s[0] == "say" else fakepanel.do(*(s if isinstance(s, tuple) else (s,)))
        return R.CustomMessage

    def Point(self):
        return self.p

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


def script(*steps):
    Getter.steps = list(steps)
    del DRAWN[:], PROMPTS[:], CARDS[:]
