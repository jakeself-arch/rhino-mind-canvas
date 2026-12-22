"""Where the cursor goes when a setting's name is typed in the command line (mindcanvas/eto/toolcard.py), on a stand-in for Eto.
Plain Python 3: python tests/offline/test_toolcard.py"""
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import fakeeto

fakeeto.install()
import Eto.Forms as forms

from mindcanvas import ask

done = []


class Timer(object):
    """One that runs when the test says so."""
    all = []

    def __init__(self):
        self.Elapsed, self.on = fakeeto.Event(), False
        Timer.all.append(self)

    def Start(self): self.on = True
    def Stop(self): self.on = False


forms.UITimer = Timer
from mindcanvas.eto import toolcard

ask.presenter = None
panel = types.SimpleNamespace(form=types.SimpleNamespace(Focus=lambda: done.append("panel")), lib=library.get(), usage=lambda: {})
tc = toolcard.ToolCard(panel)
toolcard.show = lambda card: tc.load(card) or True


def tick():
    for t in Timer.all:
        if t.on:
            t.Elapsed.fire(t)


class Getter(fi.Getter):
    """The prompt takes the keyboard when it starts; the timer runs while it waits."""
    def Get(self, up=False):
        done.append("prompt")
        tick()
        return super(Getter, self).Get(up)


ask.Rhino.Input.Custom.GetPoint = Getter


def getter():
    g = ask.Custom.GetPoint()
    g.AddOptionDouble("Width", ask.Number(3.0))
    g.AddOptionDouble("Height", ask.Number(9.0))
    return g


toolcard.BoxItem.focus = lambda self: done.append(self.o.name)
fi.script(("type", "he"), "esc")
getter().Get()
assert done == ["prompt", "prompt", "panel", "Height"], done

# a prompt that was over before that, and one without a name typed, leave the keyboard alone
del done[:]
tc.load(ask.Card("Wall", "Next point", getter()._opts, True, False, "Height"))
tick()
fi.script((1, 2), "esc")
getter().Get()
assert done == ["prompt"] and not any(t.on for t in Timer.all), done
print("test_toolcard: OK")
