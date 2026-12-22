"""Starts every Rhino Mind Canvas command from the version that is switched on.

The updater copies this file to the plugin's own folder (updater.home()). The MC... names in Rhino run the small
scripts in <home>/commands, and those call start(name) here. So an update only changes one line of active.json: the
names in Rhino keep working, and a version that can't start is left again for the one before it.

    <home>/active.json       which version is on ("current"), which one Go back returns to ("previous")
    <home>/versions/...      complete copies of the plugin, one folder per version
    <home>/commands/...      one small script per command
    <home>/library/...       the user's own styles and profiles, shared by all versions

Only the standard library is used, and nothing of the package, because this has to work when a version is broken.
Once Rhino has loaded a version it stays with it until it is closed.
"""

import importlib
import json
import os
import runpy
import sys
import traceback

HOME = os.path.dirname(os.path.abspath(__file__))
STATE = "active.json"
UPDATES = "MCGetUpdates"
# without these nothing works; any other module that can't load only costs its own command
ESSENTIAL = ("mindcanvas.boot", "mindcanvas.library", "mindcanvas.engine", "mindcanvas.live", "mindcanvas.cmd.setup")


def say(msg):
    try:
        import Rhino
        Rhino.RhinoApp.WriteLine("Rhino Mind Canvas: " + msg)
    except Exception:
        print("Rhino Mind Canvas: " + msg)


def read():
    """active.json, or its last good copy when it can't be read."""
    for name in (STATE, STATE + ".bak"):
        try:
            with open(os.path.join(HOME, name), encoding="utf-8") as f:
                st = json.load(f)
            if isinstance(st, dict) and isinstance(st.get("current"), dict):
                return st
        except (OSError, ValueError):
            pass
    return None


def write(st):
    path = os.path.join(HOME, STATE)
    try:
        for p in (path + ".bak", path):
            with open(p + ".new", "w", encoding="utf-8") as f:
                json.dump(st, f, indent=2)
            os.replace(p + ".new", p)
        return True
    except OSError as ex:
        say("could not save which version is on ({}).".format(ex))
        return False


def usable(entry):
    return bool(entry) and os.path.isfile(os.path.join(entry.get("root") or "", "mindcanvas", "boot.py"))


def label(entry):
    return (entry or {}).get("label") or (entry or {}).get("version") or "the version before"


def newest():
    """The version installed last: used when active.json is gone."""
    found = []
    folder = os.path.join(HOME, "versions")
    for name in os.listdir(folder) if os.path.isdir(folder) else ():
        try:
            with open(os.path.join(folder, name, ".installed.json"), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        e["root"] = os.path.join(folder, name)
        if usable(e):
            found.append((e.get("installed", 0), e["root"], e))
    return max(found, key=lambda x: x[:2])[2] if found else None


def loaded():
    """The folder of the version this Rhino is using, or None before the first command."""
    f = getattr(sys.modules.get("mindcanvas"), "__file__", None)
    return os.path.dirname(os.path.dirname(os.path.abspath(f))) if f else None


def same(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _front(root):
    sys.path[:] = [root] + [p for p in sys.path if not same(p, root)]


def _forget(root):
    for name in list(sys.modules):
        if name == "mindcanvas" or name.startswith("mindcanvas."):
            del sys.modules[name]
    sys.path[:] = [p for p in sys.path if not same(p, root)]
    importlib.invalidate_caches()


def problem(root):
    """Load the parts everything needs. None when that works (they stay loaded), else what went wrong."""
    _front(root)
    importlib.invalidate_caches()
    try:
        for name in ESSENTIAL:
            importlib.import_module(name)
        if not same(loaded(), root):
            raise ImportError("another copy of the plugin was loaded from {}".format(loaded()))
        return None
    except Exception as ex:
        print(traceback.format_exc())
        _forget(root)
        return "{}: {}".format(type(ex).__name__, ex)


def pick():
    """The folder to run from. The first start of a version is a trial: when it can't load, the one before it is
    switched back on."""
    st = read()
    if st is None:
        e = newest()
        if e is None:
            return None
        st = {"current": e, "previous": None, "trial": False}
        write(st)
        say("the note of which version is on was lost. Using {}, the one installed last.".format(label(e)))
    cur, prev = st["current"], st.get("previous")
    if usable(cur):
        if not st.get("trial"):
            return cur["root"]
        why = problem(cur["root"])
        if why is None:
            st["trial"] = False
            write(st)
            _started(cur)
            return cur["root"]
        if not usable(prev) or problem(prev["root"]) is not None:
            say("version {} did not start ({}), and there is no working version to go back to. Run the install file again.".format(label(cur), why))
            return None
        st.setdefault("bad", {})[cur.get("sha") or cur["root"]] = why
        say("version {} did not start ({}). Switched back to {}, so everything works as before.".format(label(cur), why, label(prev)))
    elif usable(prev):
        say("the files of version {} are gone. Switched back to {}.".format(label(cur), label(prev)))
    else:
        e = newest()
        if e is None:
            return None
        prev = e
        say("the files of version {} are gone. Using {}.".format(label(cur), label(e)))
    st.update(current=prev, previous=None, trial=False)
    write(st)
    return prev["root"]


def _started(entry):
    """A version runs for the first time: it sets up its names in Rhino and says that it is there."""
    try:
        importlib.import_module("mindcanvas.updater").first_start()
    except ImportError:
        say("{} is running now.".format(label(entry)))
    except Exception as ex:
        print(traceback.format_exc())
        say("{} is running, but its commands could not be set up ({}).".format(label(entry), ex))


def start(name):
    """Run commands/<name>.py of the version Rhino has loaded, else of the one that is on."""
    root = loaded() or pick()
    if root is None:
        say("no installed version was found. Run the install file again.")
        return
    script = os.path.join(root, "commands", name + ".py")
    if os.path.isfile(script):
        _front(root)
        runpy.run_path(script, run_name="__main__")
    elif name == UPDATES:
        _without_updater(root)
    else:
        say("{} isn't part of the version that is running. {} shows the versions.".format(name, UPDATES))


def _without_updater(root):
    """MCGetUpdates while an older copy without the update window runs (Go back can lead to one)."""
    st = read() or {}
    cur = st.get("current")
    if usable(cur) and not same(cur["root"], root):
        say("{} is switched on. Close Rhino and open it again to start it.".format(label(cur)))
        return
    has = [e for e in (st.get("previous"), newest())
           if usable(e) and os.path.isfile(os.path.join(e["root"], "commands", UPDATES + ".py"))]
    if not has:
        say("this copy has no update window. Run the install file again to get it.")
        return
    if _yes("Rhino runs an older copy without the update window. Switch to {}?".format(label(has[0]))):
        st.update(current=has[0], previous=cur, trial=True)
        if write(st):
            say("{} is switched on. Close Rhino and open it again to start it.".format(label(has[0])))


def _yes(question):
    import Rhino
    go = Rhino.Input.Custom.GetOption()
    go.SetCommandPrompt(question)
    go.AddOption("Switch")
    go.AcceptNothing(True)
    return go.Get() == Rhino.Input.GetResult.Option
