"""The command list and Ctrl+K, in Rhino. Run it in a NEW, EMPTY file (MCTest runs it too):

    _RunPythonScript, choose this file

It types into both search boxes, presses the keys they handle, opens groups and keeps a command on top, in the real windows. No
command is started and what you kept and used last is put back. docs/COMMANDS.md has the steps for the mouse.
"""

import os
import sys
import time

import Rhino

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mindcanvas import launch, shortlist

problems = []


def say(msg):
    Rhino.RhinoApp.WriteLine(str(msg))


def check(ok, label):
    say(("ok   " if ok else "FAIL ") + label)
    if not ok:
        problems.append(label)
    return ok


def run(doc):
    import Eto.Forms as forms
    from mindcanvas.eto import search, workspace
    del problems[:]
    K = forms.Keys
    started, start, was = [], launch.command, (shortlist.recent(), shortlist.kept())
    launch.command = started.append
    had = workspace.current() is not None
    try:
        for n in was[1]:
            shortlist.toggle(n)
        shortlist.put_back(["MCStair", "MCDrawWall"])
        p = workspace.open_panel("commands")
        t = p.commands
        t.ready()
        t.box.clear()
        t.refresh()
        Rhino.RhinoApp.Wait()
        heads = [v for w, v in t.find.rows if w == "head"]
        check(heads == ["Last used", "All commands"], "it opens with the last used commands and the groups: {}".format(", ".join(heads)))
        check(sum(w == "fold" for w, _ in t.find.rows) == 6, "six groups, none open")
        check(bool(p.fixed.Visible) and p.fixed.Height > 20, "the search box stays above the list")
        say("     the cursor is in the box: {}".format("yes" if t.box.box.HasFocus else "no, click it first"))

        for typed, name in (("cut a section", "MCSectionCut"), ("sectoin", "MCSectionCut"), ("split wall", "MCSplit"), ("elevation", "MCView"), ("stone base", "MCZones")):
            s = time.time()
            t.box.box.Text = typed
            ms = 1000 * (time.time() - s)
            got = [c.command for c in t.find.found]
            check(got[:1] == [name], "{} finds {} ({:.0f} ms)".format(typed, name, ms))
            b = search.open_search()
            b.box.Text = typed
            check([c.command for c in b.found] == got, "Ctrl+K gives the same for {}".format(typed))
            b.close()
        Rhino.RhinoApp.Wait()
        check(len(t.rows.places) == len(t.find.rows), "the results are drawn")

        t.box.box.Text = "wall"
        t.key(K.Down)
        t.key(K.Down)
        want = t.find.found[2].command
        t.key(K.Enter)
        check(started == [want], "two times down and Enter starts the third result")
        check(t.box.text() == "", "the box is empty again")
        t.box.box.Text = "roof"
        t.key(K.Escape)
        check(t.box.text() == "" and t.find.rows[0][0] == "note", "Esc empties the box")

        fold = [i for i, r in enumerate(t.find.rows) if r[0] == "fold"]
        t.use(fold[0])
        Rhino.RhinoApp.Wait()
        n = sum(w == "command" for w, _ in t.find.rows)
        check(n > 12 and started == [want], "a click on Draw opens it")
        t.key(K.PageDown)
        t.key(K.PageDown)
        t.key(K.PageDown)
        Rhino.RhinoApp.Wait()
        y, h = t.rows.places[t.find.at][:2]
        top = p.scroll.ScrollPosition.Y
        check(top <= y and y + h <= top + p.scroll.ClientSize.Height + 1, "the marked row scrolls into view")
        t.use([i for i, r in enumerate(t.find.rows) if r[0] == "fold"][0])
        shortlist.toggle("MCSiding")
        t.refresh()
        check("Kept on top" in [v for w, v in t.find.rows if w == "head"], "a kept command shows on top")
        shortlist.toggle("MCSiding")
        if not had:
            workspace.close()
        else:
            p.show("properties")
    finally:
        launch.command = start
        for n in shortlist.kept():
            shortlist.toggle(n)
        for n in was[1]:
            shortlist.toggle(n)
        shortlist.put_back(was[0])
        shortlist.save()
    say("Command list: all good." if not problems else "Command list: {} to look at.".format(len(problems)))
    return not problems


if __name__ == "__main__":
    run(Rhino.RhinoDoc.ActiveDoc)
