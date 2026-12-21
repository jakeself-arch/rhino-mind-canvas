"""The updates window and its quiet look (mindcanvas/eto/updates.py) with a stand-in for Eto: what is shown in each
state, what the buttons do, that the timer only runs while something happens, and that closing the window during an
install doesn't lose it. How it looks needs Rhino. Plain Python 3: python tests/offline/test_updates_window.py"""
import os
import shutil
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
os.environ["MINDCANVAS_HOME"] = HOME = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(HERE, "fake"), ROOT]


class Event(list):
    def __iadd__(self, fn):
        self.append(fn)
        return self

    def fire(self):
        for fn in list(self):
            fn(None, None)


EVENTS = ("Paint", "Closed", "Shown", "Click", "Elapsed", "MouseEnter", "MouseLeave", "MouseMove", "MouseDown", "MouseUp", "GotFocus",
          "LostFocus", "KeyDown", "TextChanged")


class Thing(object):
    """Any Eto class: takes every property, has the events, counts what is added."""

    def __init__(self, *a):
        self.args, self.children = a, []
        self.Visible, self.on = True, False
        for e in EVENTS:
            setattr(self, e, Event())

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Thing()

    def __call__(self, *a):
        return Thing()

    def Add(self, x): self.children.append(x)


class Form(Thing):
    def Show(self): self.up = True

    def Close(self):
        self.up = False
        self.Closed.fire()


class Timer(Thing):
    def Start(self): self.on = True
    def Stop(self): self.on = False


class Module(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        setattr(self, n, type(n, (Thing,), {}) if n not in ("Colors",) else Thing())
        return getattr(self, n)


eto, forms, drawing = Module("Eto"), Module("Eto.Forms"), Module("Eto.Drawing")
forms.Form, forms.UITimer = Form, Timer
for n in ("WindowStyle", "BorderType", "WrapMode", "VerticalAlignment", "TextAlignment"):
    setattr(forms, n, Thing())
for n in ("Color", "SystemFont", "FontStyle"):
    setattr(drawing, n, Thing())
eto.Forms, eto.Drawing = forms, drawing
sys.modules.update({"Eto": eto, "Eto.Forms": forms, "Eto.Drawing": drawing})

from mindcanvas import uicommands, updater as u
from mindcanvas.eto import updates

root = os.path.join(HOME, "versions", "0.2.0-aaaaaaaaaa")
sha = {"sha": "b" * 40}


class Hub(object):
    slow = 0.0

    def branches(self): return {"main": "a" * 40, "test-version": sha["sha"]}
    def file(self, s, name): return '{"version": "0.3.0"}' if name == "version.json" else "Doors\n- New\n"

    def archive(self, s, to, tell=None):
        tell("Downloading, 1.0 MB so far")
        time.sleep(self.slow)
        raise u.Offline("The connection to GitHub broke off. Try again.")


def texts(win):
    return win.headline.Text, win.main.text if win.main.control.Visible else None, win.back.text if win.back.control.Visible else None


def wait(win):
    t = time.time()
    while win.timer.on:
        win.timer.Elapsed.fire()
        assert time.time() - t < 20


# running from a project folder, nothing installed yet
s = u.Session(Hub())
assert s.now["root"] == os.path.normpath(ROOT) or os.path.samefile(s.now["root"], ROOT)
win = updates.Window(s)
assert texts(win) == ("", "Look for a new version", None) and not win.timer.on
updates._open["window"] = win
win.show()
assert win.timer.on and win.headline.Text == "Looking for a new version" and not win.main.control.Visible
wait(win)
assert texts(win)[0:2] == ("You have the newest version" if s.state == "none" else "Version 0.3.0 is ready", "Install 0.3.0"), texts(win)
win.go()
assert win.headline.Text == "Installing 0.3.0" and win.channel.on is False and texts(win)[1] is None
wait(win)
assert texts(win)[0:2] == ("That didn't work", "Try again") and "broke off" in win.detail.Text and win.channel.on is True

# closed in the middle: it runs on, and the window shows it again
Hub.slow = 0.3
win.go()
time.sleep(0.05)
win.form.Close()
assert updates.current() is None and win.timer.on
again = updates.open_window()
assert again is not win and again.session is s and again.timer.on and not win.timer.on and again.headline.Text == "Installing 0.3.0"
again.form.Close()
wait(again)
assert updates._open["left"] is None and s.state == "failed"

# the mark in the toolbar, and the look once a day
bar = lambda: [c.command for c in uicommands.TOOLBAR].count("MCGetUpdates")
updates.watch()
assert bar() == 0 and updates._open["timer"] is None          # a project folder never looks by itself
u._save_state({"current": {"root": root, "sha": "a" * 40, "channel": "test", "label": "0.2.0"}, "previous": None})
u.set_options(found={"sha": "b" * 40, "version": "0.3.0", "channel": "test"})
updates.mark()
updates.mark()
assert bar() == 1 and uicommands.TOOLBAR[-1].icon == "update"
u.set_options(found={"sha": "a" * 40, "version": "0.2.0", "channel": "test"})
updates.mark()
assert bar() == 0
due, look = u.due, u.look
u.due, u.look = (lambda: True), (lambda channel, remote=None: u.Release(channel, "c" * 40, "0.4.0"))
updates.watch()
t = updates._open["timer"]
assert t.on
updates.watch()
assert updates._open["timer"] is t
n = time.time()
while t.on:
    t.Elapsed.fire()
    assert time.time() - n < 20
assert bar() == 1 and updates._open["timer"] is None and u.waiting() == "0.4.0"
win = updates.Window(u.Session(Hub()))
win.set_auto(False)
assert u.options()["auto"] is False and win.auto.value is False
u.due, u.look = due, look
shutil.rmtree(HOME, ignore_errors=True)
print("test_updates_window: OK")
