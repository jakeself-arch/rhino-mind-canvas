"""The updates window in the real Rhino: it opens in each of its states and shows the right words and buttons. Nothing is
installed or switched. MCTest runs it; by itself: run(doc) in Rhino."""

import time

import Rhino

from mindcanvas import updater
from mindcanvas.eto import updates

FAILS = []
NEW = updater.Release("test", "f" * 40, "9.9.9", "Doors\n- A line that is only in this test\n")


def say(msg):
    Rhino.RhinoApp.WriteLine(msg)


def check(ok, msg):
    if not ok:
        FAILS.append(msg)
    say("{} {}".format("ok  " if ok else "FAIL", msg))


def state(name, headline, button, **kw):
    """The window as it is in one state."""
    s = updater.Session()
    s.state = name
    for k, v in kw.items():
        setattr(s, k, v)
    w = updates.Window(s)
    try:
        w.form.Show()
        text = w.main.text if w.main.control.Visible else None
        check(w.form.Visible and w.headline.Text == headline and text == button, "{}: \"{}\", button {}".format(name, w.headline.Text, text))
        return s.changes()
    finally:
        w.form.Close()


def looks(seconds=40):
    """The real window looks on GitHub with its timer and its own thread. Said, not judged: it needs the internet, and
    Rhino has to let the timer run inside a script."""
    was = updates.current()
    w = updates.open_window()
    t0 = time.time()
    while w.session.busy() and time.time() - t0 < seconds:
        Rhino.RhinoApp.Wait()
        time.sleep(0.03)
    say("     the window looked on GitHub: {} ({:.1f} s)".format("still busy" if w.session.busy() else w.headline.Text, time.time() - t0))
    check(updates.current() is w, "MCGetUpdates opens one window")
    if was is None:
        w.form.Close()
        check(updates.current() is None, "and it closes")


def run(doc):
    del FAILS[:]
    here = updater._state()
    state("none", "You have the newest version", "Look again")
    lines = state("found", "Version 9.9.9 is ready", "Install 9.9.9", release=NEW)
    check(any("only in this test" in x for _, xs in lines for x in xs), "it says what changed")
    state("failed", "That didn't work", "Try again", release=NEW, message="GitHub can't be reached.")
    state("restart", "9.9.9 starts with the next Rhino", "Look again", switched={"label": "9.9.9", "root": updater.loaded_root()})
    looks()
    check(updater._state() == here, "no version was switched")
    say("{} checks failed".format(len(FAILS)))
    return not FAILS
