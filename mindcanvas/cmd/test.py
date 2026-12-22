"""MCTest: every check that needs the real Rhino, in one go, for a version that nobody has tried yet.

Open a new, empty model first; it refuses anything else. tests/in_rhino.txt names the scripts, each with a
run(doc). The report is saved and copied, ready to paste into a message."""

import inspect
import os
import runpy
import time
import traceback

import Rhino

from .. import library, shortlist, updater
from . import ui


def _count(doc):
    """Objects that are there, hidden, locked and lights too. doc.Objects.Count also counts the deleted ones."""
    s = Rhino.DocObjects.ObjectEnumeratorSettings()
    s.HiddenObjects = s.LockedObjects = s.IncludeLights = True
    s.DeletedObjects = False
    return sum(1 for _ in doc.Objects.GetObjectList(s))


def _clear(doc):
    from .. import live
    with live.quiet():
        for o in list(doc.Objects):
            doc.Objects.Delete(o, True)
        if doc.Objects.Count:                       # hidden, locked, lights
            s = Rhino.DocObjects.ObjectEnumeratorSettings()
            s.HiddenObjects = s.LockedObjects = s.IncludeLights = True
            for o in list(doc.Objects.GetObjectList(s)):
                doc.Objects.Delete(o, True, True)
    for fn in (_layouts, _names, _notes):
        try:
            fn(doc)
        except Exception as ex:
            print("MCTest, clearing the model: {}: {}".format(fn.__name__, ex))


def _layouts(doc):
    for v in list(doc.Views.GetPageViews()):
        v.Close()


def _names(doc):
    """Named views and construction planes."""
    for table in (doc.NamedViews, doc.NamedConstructionPlanes):
        for i in reversed(range(table.Count)):
            table.Delete(i)


def _notes(doc):
    """What the plugin keeps in the file itself: levels, the model's own styles, what the house starter made."""
    keys = [str(doc.Strings.GetKey(i)) for i in range(doc.Strings.Count)]
    for k in keys:
        if k.lower().startswith(("mindcanvas", "mc.")):
            doc.Strings.Delete(k)


def scripts():
    with open(os.path.join(library.ROOT, "tests", "in_rhino.txt")) as f:
        names = [x.strip() for x in f if x.strip() and not x.startswith("#")]
    return [n for i, n in enumerate(names) if n not in names[:i]]


def one(doc, name, lines):
    """Run a script; what it says goes to lines and the command line. True when it is happy."""
    def say(*a):
        s = " ".join(str(x) for x in a)
        lines.append("  " + s)
        ui.say("  " + s)
    mark, t0 = len(lines), time.time()
    try:
        fn = runpy.run_path(os.path.join(library.ROOT, *name.split("/")))["run"]
        fn.__globals__["say"] = say
        kw = {"captures": False} if "captures" in inspect.signature(fn).parameters else {}
        ok = fn(doc, **kw) is not False
    except Exception as ex:
        ok = False
        lines.extend("  " + x for x in traceback.format_exc().rstrip().split("\n"))
        ui.say("  stopped: {}".format(ex))
    lines.insert(mark, "{}  {} ({:.0f}s)".format("OK  " if ok else "LOOK", name, time.time() - t0))
    return ok


def run():
    doc = ui.doc()
    if doc.Path or _count(doc):
        ui.say("MCTest clears the model it runs in. Open a new, empty model and run it there. Nothing was touched.")
        return ui.Result.Cancel
    now = updater.running() or {}
    lines = ["Rhino Mind Canvas {} {}, Rhino {}".format(now.get("label"), (now.get("sha") or "")[:7], Rhino.RhinoApp.Version)]
    bad = []
    path = os.path.join(updater.home() if updater.is_managed(library.ROOT) else library.ROOT, "test-report.txt")

    def save(*end):
        """After every script: what was found so far stays when Rhino closes halfway."""
        text = "\n".join(lines + list(end)) + "\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return text
    last = shortlist.recent()                   # the scripts start commands: they are not the ones you used
    for name in scripts():
        save("Stopped in {}.".format(name))
        ui.say("Checking {} ...".format(name))
        _clear(doc)
        if not one(doc, name, lines):
            bad.append(name)
    end = "Everything passed." if not bad else "Needs a look: {}.".format(", ".join(bad))
    lines.append(end)
    shortlist.put_back(last)
    text = save()
    copied = ""
    try:
        import Eto.Forms as forms
        forms.Clipboard.Instance.Text = text
        copied = " The report is copied: paste it into the chat."
    except Exception as ex:
        print("clipboard: {}".format(ex))
    ui.say("MCTest: {}{} It is also saved as {}".format(end, copied, path))
    return ui.Result.Success
