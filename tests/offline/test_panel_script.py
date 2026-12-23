"""Runs the Rhino test of the settings in the panel (tests/test_panel_options.py) on the stand-ins, so the script itself
is known to work before it reaches Rhino. Plain Python 3: python tests/offline/test_panel_script.py"""
import os
import sys
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino

from mindcanvas import ask
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import test_panel_options as T

Rhino.Input.Custom.GeometryAttributeFilter = types.SimpleNamespace(ClosedCurve=1)
R, posted, typed, state = fi.R, [], [], {}
Rhino.Input.Custom.GetBaseClass.PostCustomMessage = posted.append
Rhino.RhinoApp.SendKeystrokes = lambda s, enter: typed.append(s)
Rhino.RhinoApp.CommandPrompt = "Testing"
sys.modules["mindcanvas.eto.toolcard"] = types.SimpleNamespace(show=ask.presenter, tell=lambda m: None)
import mindcanvas.eto
mindcanvas.eto.toolcard = sys.modules["mindcanvas.eto.toolcard"]


class Clock(object):
    """The panel's timer: it ticks while a prompt waits."""
    def __init__(self):
        self.Elapsed = fi.Event()
        state["timer"] = self
    Start = Stop = lambda self: None


sys.modules["Eto"], sys.modules["Eto.Forms"] = types.SimpleNamespace(Forms=None), types.SimpleNamespace(UITimer=Clock)
sys.modules["Eto"].Forms = sys.modules["Eto.Forms"]


def get(self, up=False):
    self.value = self.said = None
    for _ in range(200):
        for f in state["timer"].Elapsed.fns:
            f(None, None)
        if posted:
            self.said = posted.pop(0)
            return R.CustomMessage
        if typed:
            word, _, v = typed.pop(0).partition("=")
            if word.startswith("_SelID"):
                self.picked = [doc.Objects.FindId(word.split()[1])]
                self.ObjectCount = 1
            elif not word:
                return R.Object
            else:
                low = [n.lower() for n in self.names]
                if word.lower() in low:
                    self.i, self.value = 11 + low.index(word.lower()), v or None
                    return R.Option
                print("Unknown command: " + word)
    raise AssertionError("nobody answered: " + self.prompt)


fi.Getter.Get = get
said = []
T.say = lambda m: said.append(str(m))
T.cursor = lambda card: T.launch.stop()         # the box itself: test_toolcard.py
T.docutil.object_count = lambda d: len(d.Objects.d)
T.engine.setup_document = lambda d: None
T.model = lambda d, lib: {"wall": fd.wall(d, engine, T.WOOD, (0, 0), (20, 0)).Id}
only = [n for n, _ in T.COMMANDS if n in ("drawwall", "stair", "wall", "curtainwall", "floor", "roof", "edit", "join", "framing", "assembly", "layers", "match", "timing")]
assert len(only) == 13
ok = T.run(doc, only)
if not ok or "-v" in sys.argv:
    print("\n".join(said))
assert ok, T.problems
assert sum("settings used in the panel" in s for s in said) == len(only)

# a setting that Rhino lists is found
bot = T.Robot()
bot.cards, bot.lines = [types.SimpleNamespace(options=[types.SimpleNamespace(name="Height")])], ["Next point ( Height=9 )"]
assert bot.listed() == ["Height"]
print("test_panel_script: OK")
