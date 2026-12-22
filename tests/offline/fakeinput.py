"""Scripted command-line input for the offline tests of tools. script(steps) replaces Rhino.Input; each Get()
takes the next step:

    (x, y) or (x, y, z)     a click there (the mouse handlers run first, drawing into a Display that only checks)
    "enter" "esc" "undo"    that key
    "stop"                  the toolbar's message
    "Name"                  the option of that name; ("Height", 9.0) sets a number, ("Location", 2) picks a value
"""
import types

import Rhino

G = Rhino.Geometry
R = types.SimpleNamespace(Cancel=1, Nothing=2, Option=3, Undo=6, Point=8, Object=12, CustomMessage=14, ExitRhino=90)
KEYS = {"enter": R.Nothing, "esc": R.Cancel, "undo": R.Undo, "stop": R.CustomMessage}
DRAWN, PROMPTS = [], []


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

    AddOptionInteger = AddOptionDouble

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
            self.p = G.Point3d(*s)
            e = types.SimpleNamespace(WindowPoint=types.SimpleNamespace(X=10, Y=10), Point=self.p, CurrentPoint=self.p, Display=Display(),
                                      Viewport=types.SimpleNamespace(Size=types.SimpleNamespace(Width=800, Height=600)))
            for f in self.MouseMove.fns + self.DynamicDraw.fns:
                f(self, e)
            return R.Point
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

    def OptionIndex(self):
        return self.i

    def Option(self):
        return types.SimpleNamespace(CurrentListOptionIndex=self.picked)

    def CustomMessage(self):
        return "mindcanvas.stop"


def install():
    C = types.SimpleNamespace(GetPoint=Getter, OptionDouble=Option, OptionInteger=Option, OptionToggle=Option, GetObject=Getter,
                              GetObjectGeometryFilter=lambda f: f, GetOption=Getter,
                              GetBaseClass=types.SimpleNamespace(PostCustomMessage=lambda m: None))
    Rhino.Input = types.SimpleNamespace(Custom=C, GetResult=R)
    Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success=0, Cancel=1, Failure=2),
                                           Command=types.SimpleNamespace(InCommand=lambda: True))
    Rhino.Display = types.SimpleNamespace(PointStyle=types.SimpleNamespace(RoundSimple=0))


def script(*steps):
    Getter.steps = list(steps)
    del DRAWN[:], PROMPTS[:]
