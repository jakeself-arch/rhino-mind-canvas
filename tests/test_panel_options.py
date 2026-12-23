"""Every command's settings in the panel, in Rhino. Run it in a NEW, EMPTY file (it stops if there is anything in the model):

    _RunPythonScript, choose this file (MCTest runs it too)

A timer plays the user while real prompts wait: it changes settings in the panel, types short names in the command line,
presses Enter, Undo and Stop, and reads what the command line shows. First each kind of prompt by itself, then every
command that has settings: started, each setting given the value it has, stopped. Nobody has to touch anything; it takes
under a minute. If it sits still for more than 20 seconds, press Esc and send what it said last.
"""

import importlib
import os
import sys
import time
import traceback

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import ask, boot, docutil, engine, launch, library, selection, units

G = Rhino.Geometry
WOOD, PART = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
LIMIT_S = 12.0
problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(str(msg))


def check(ok, label):
    say(("ok   " if ok else "FAIL ") + label)
    if not ok:
        problems.append(label)
    return ok


class Robot(object):
    """Does the next step each time a prompt waits. A step is fn(card) -> None, "again" to come back to it at the next
    prompt, or "here" to come back to it at this one."""

    def __init__(self):
        self.steps, self.cards, self.lines, self.t, self.busy, self.timer, self.done = [], [], [], 0.0, False, None, False
        self.stuck = False

    def start(self):
        import Eto.Forms as forms
        self.was = ask.presenter
        ask.presenter = self.card
        self.timer = forms.UITimer()
        self.timer.Interval = 0.12
        self.timer.Elapsed += self.tick
        self.timer.Start()

    def end(self):
        ask.presenter = self.was
        if self.timer is not None:
            self.timer.Stop()

    def card(self, card):
        from mindcanvas.eto import toolcard
        self.cards.append(card)
        self.t, self.done = time.time(), False
        ok = toolcard.show(card)
        if not ok:
            problems.append("the panel did not take the settings of {}".format(card.title))
        return ok

    def tick(self, sender=None, e=None):
        if self.busy or not ask.waiting() or not self.cards or self.done and time.time() - self.t < LIMIT_S:
            return
        self.busy = True
        try:
            if self.done or time.time() - self.t > LIMIT_S:
                self.stuck, self.steps = True, []
                Rhino.Input.Custom.GetBaseClass.PostCustomMessage(launch.STOP)
                self.t = time.time()
                return
            self.lines.append(str(Rhino.RhinoApp.CommandPrompt or ""))
            if not self.steps:
                launch.stop()
                self.done = True
                return
            step = self.steps[0]
            what = step(self.cards[-1])
            if what is None:
                self.steps.pop(0)
            self.done = what != "here"
        except Exception:
            problems.append("the robot failed: " + traceback.format_exc().strip().split("\n")[-1])
            say(traceback.format_exc())
            self.steps = []
        finally:
            self.busy = False

    def play(self, fn, *steps):
        """fn() with these steps at its prompts; what is left after them is stopped."""
        self.steps, self.stuck = list(steps), False
        del self.cards[:], self.lines[:]
        self.t, self.done = time.time(), False
        return fn()

    def listed(self):
        """Settings that show in the command line, though they should not."""
        names = set(o.name for c in self.cards for o in c.options)
        return sorted(n for n in names if any("{}=".format(n) in s or "( {} ".format(n) in s or "  {} ".format(n) in s for s in self.lines))


def keys(text):
    def step(card):
        Rhino.RhinoApp.SendKeystrokes(text, True)
    return step


def press(fn):
    def step(card):
        fn()
    return step


def use(name, value=None):
    def step(card):
        if not ask.use(name, value):
            check(False, "a prompt waits for " + name)
    return step


def cursor(card):
    """Says whether the cursor is in the box, then stops. It isn't when another program has the keyboard, so that is no fault by itself."""
    from mindcanvas.eto import workspace
    p = workspace.current()
    it = next((i for i in p.toolcard.items if i.o.name == card.focus), None) if p is not None else None
    say("     the cursor is in the box: {}".format("yes" if it is not None and it.ctl.box.HasFocus else "no"))
    launch.stop()


# -- each kind of prompt ---------------------------------------------------------------------------------------------
def prompts(bot):
    C = ask.Custom
    R = ask.GetResult

    def settings(g):
        g.SetCommandPrompt("Testing: hands off, please")
        g.AcceptNothing(True)
        g.AcceptUndo(True)
        vals = (C.OptionDouble(9.0), C.OptionToggle(False, "No", "Yes"), C.OptionInteger(2, 1, 9))
        g.AddOptionDouble("Height", vals[0])
        g.AddOptionToggle("Flip", vals[1])
        g.AddOptionInteger("Floors", vals[2])
        g.AddOptionList("Side", ["Left", "Right", "Both"], 0)
        g.AddOption("Rebuild")
        return vals

    for kind in ("GetPoint", "GetObject", "GetOption", "GetString"):
        got = []

        def ask_again():
            while len(got) < 20:
                g = getattr(C, kind)()
                settings(g)
                r = g.Get()
                i = g.OptionIndex()
                got.append((r, g._opts[i - 1].name if r == R.Option else None, g.Value() if r == R.Option else None))
                if r in (R.Nothing, R.Cancel):
                    return

        bot.play(ask_again, use("Height", 8.0), use("Flip", True), use("Floors", 3), use("Side", 2), use("Rebuild"), press(ask.undo), press(ask.enter))
        want = [(R.Option, "Height", 8.0), (R.Option, "Flip", True), (R.Option, "Floors", 3), (R.Option, "Side", 2), (R.Option, "Rebuild", None),
                (R.Undo, None, None), (R.Nothing, None, None)]
        ok = check(got == want, "{}: settings, a button, Undo and Enter pressed in the panel".format(kind))
        if not ok:
            say("     got {}".format([(str(a), b, c) for a, b, c in got]))
        bad = bot.listed()
        check(not bad, "{}: nothing listed in the command line{}".format(kind, "" if not bad else ": " + ", ".join(bad)))
        say("     it says: " + (bot.lines[0] if bot.lines else "nothing"))
        if kind == "GetString":
            continue                            # there a typed word is the answer
        del got[:]
        bot.play(ask_again, keys("Flip"), keys("Height=7"), press(launch.stop))
        check([x[1:] for x in got[:2]] == [("Flip", True), ("Height", 7.0)], "{}: names typed in the command line still work".format(kind))
        check(got[-1:] == [(R.Cancel, None, None)], "{}: the toolbar stops it".format(kind))
        del got[:]
        for word in ("Height", "he"):
            del got[:]
            bot.play(ask_again, keys(word), cursor)
            check(any(c.focus == "Height" for c in bot.cards), "{}: {} puts the cursor in the box of Height".format(kind, word))
        del got[:]
        bot.play(ask_again, keys("fl"), keys("fli"), keys("hei=6"), keys("re"))
        check([x[1:] for x in got[:3]] == [("Flip", True), ("Height", 6.0), ("Rebuild", None)],
              "{}: first letters do, and fl, which could be Flip or Floors, changes nothing".format(kind))


# -- every command ------------------------------------------------------------------------------------------------------
# module, what is selected before it starts
COMMANDS = [("drawwall", ""), ("drawcurtain", ""), ("drawfloor", ""), ("drawroof", ""), ("opening", ""), ("cabinet", ""),
            ("wall", ""), ("curtainwall", ""), ("floor", ""), ("roof", ""), ("stair", ""), ("wallmass", ""), ("openingmass", ""), ("dress", ""),
            ("siding", ""), ("trim", ""), ("entourage", ""), ("house", ""), ("sheets", ""), ("sectioncut", ""), ("drawing", ""), ("drawingtag", ""),
            ("displaysetup", ""), ("handles", ""), ("timing", ""), ("assemblylayers", ""), ("match", "wall"), ("paintassembly", ""), ("profilecapture", ""),
            ("edit", "wall"), ("join", "wall"), ("framing", "wall"), ("assembly", "wall"), ("layers", "wall"), ("zones", ""),
            ("editopening", "opening"), ("editfloor", "floor"), ("editcurtainwall", "curtain_wall")]


def model(doc, lib):
    f = lambda v: units.to_model(doc, v * 12.0)
    P = lambda x, y, z=0: G.Point3d(f(x), f(y), f(z))
    out = {}
    oid = doc.Objects.AddLine(P(0, 0), P(20, 0))
    engine.create(doc, doc.Objects.FindId(oid), WOOD, {"height": 108, "lod": "schematic"}, lib)
    out["wall"] = oid
    o, _ = engine.add_opening(doc, doc.Objects.FindId(oid), "Window - Fixed", {"width": 36, "height": 48, "sill": 30, "station": 60}, None, lib)
    out["opening"] = o.Id
    fl = doc.Objects.AddCurve(G.PolylineCurve([P(30, 0), P(40, 0), P(40, 10), P(30, 10), P(30, 0)]))
    engine.create(doc, doc.Objects.FindId(fl), lib.assemblies("floor")[0], {"lod": "schematic"}, lib)
    out["floor"] = fl
    cw = doc.Objects.AddLine(P(0, 20), P(20, 20))
    engine.create(doc, doc.Objects.FindId(cw), lib.assemblies("curtain_wall")[0], {"height": 108, "lod": "schematic"}, lib)
    out["curtain_wall"] = cw
    return out


def commands(bot, doc, ids, only=None):
    """Start each command, give every setting the value it already has, stop it."""
    total = 0
    for name, sel in COMMANDS:
        if only is not None and name not in only:
            continue
        tried, typed = set(), []

        def step(card):
            if not card.options and sel and not typed:
                typed.append(1)                 # what it works on, picked by its number
                Rhino.RhinoApp.SendKeystrokes("_SelID {}".format(ids[sel]), True)
                return "here"
            if not card.options and sel and len(typed) == 1:
                typed.append(1)
                Rhino.RhinoApp.SendKeystrokes("", True)
                return "again"
            for o in card.options:
                if o.kind == "action" or o.name in tried or o.current() is None:
                    continue
                tried.add(o.name)
                ask.use(o.name, o.current())
                return "again"
            launch.stop()

        doc.Objects.UnselectAll()
        if sel:
            doc.Objects.Select(ids[sel], True)
        selection.touch()
        said = "{}: ".format(boot.command_name(name))
        launch.begin(boot.command_name(name))
        try:
            bot.play(importlib.import_module("mindcanvas.cmd." + name).run, step)
        except Exception as ex:
            check(False, said + "stopped with {}: {}".format(type(ex).__name__, ex))
            say(traceback.format_exc())
            continue
        finally:
            launch.ended()
        bad = bot.listed()
        total += len(tried)
        if bot.stuck:
            check(False, said + "did not go on after a change in the panel")
        elif bad:
            check(False, said + "lists {} in the command line".format(", ".join(bad)))
        elif not bot.cards:
            check(False, said + "never asked anything")
        else:
            check(True, said + "{} settings used in the panel, nothing in the command line".format(len(tried)))
    say("{} settings changed in all.".format(total))


def run(doc, only=None):
    del problems[:]
    if docutil.object_count(doc):
        say("Open a new, empty file first; nothing was changed.")
        return False
    lib = library.get()
    engine.setup_document(doc)
    ids = model(doc, lib)
    bot = Robot()
    bot.start()
    try:
        prompts(bot)
        commands(bot, doc, ids, only)
    finally:
        bot.end()
    say("Settings in the panel: all good." if not problems else "Settings in the panel: {} to look at.".format(len(problems)))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
