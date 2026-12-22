"""Temporary dimensions: which numbers show, where they sit on the screen, what typing one does (viewport/dims.py),
and starting / stopping tools (launch.py). Plain Python 3: python tests/offline/test_dims.py"""
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino
import scriptcontext

from mindcanvas import launch, runs, safe, selection, theme, timing
from mindcanvas.openings import core
from mindcanvas.viewport import dims

lib = library.get()
W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
SIZE = (1000.0, 600.0)


def refused(fn, word):
    try:
        fn()
    except (ValueError, runs.Refused, safe.EditFailed) as ex:
        assert word in str(ex), str(ex)
        return
    raise AssertionError("nothing was refused")


# -- layout -------------------------------------------------------------------------------------------------
assert dims.clip((-100, 50), (300, 50), 200, 100) == ((0, 50), (200, 50))
assert dims.clip((-100, -50), (300, -50), 200, 100) is None and dims.clip((10, 10), (20, 20), 200, 100) == ((10, 10), (20, 20))
for a, b in (((100, 300), (900, 300)), ((500, 50), (500, 550)), ((-400, 300), (300, 300)), ((2, 2), (60, 2)), ((990, 590), (999, 599))):
    for scale in (1.0, 1.5):
        (x, y, w, h), lock = dims.place(a, b, 40 * scale, SIZE, scale, True)
        assert 0 <= x and 0 <= y and lock[0] + lock[2] <= SIZE[0] and y + h <= SIZE[1], (a, b, scale)      # always on the screen
        assert h == theme.num("canvas.number_label.height") * scale and lock[0] >= x + w
assert dims.place((-50, -50), (-10, -10), 40, SIZE, 1.0, False) is None
# the number never covers its own line
(x, y, w, h), _ = dims.place((100, 300), (900, 300), 40, SIZE, 1.0, False)
assert y + h < 300
(x, y, w, h), _ = dims.place((500, 50), (500, 550), 40, SIZE, 1.0, False)
assert x > 500
rs = dims.apart([((10, 10, 50, 24), None), ((20, 12, 50, 24), (74, 13, 22, 22)), None, ((300, 10, 50, 24), None), ((15, 11, 50, 24), None)])
boxes = [r[0] for r in rs if r]
for i, r in enumerate(boxes):
    for q in boxes[i + 1:]:
        assert abs(r[1] - q[1]) >= 24 or r[0] + r[2] <= q[0] or q[0] + q[2] <= r[0]
assert rs[1][1][1] - rs[1][0][1] == 1                   # the lock moved with its number

# -- the numbers of a wall -------------------------------------------------------------------------------------
a = fd.wall(doc, engine, W, (0, 0), (0, 14))
b = fd.wall(doc, engine, W, (0, 14), (20, 14))
c = fd.wall(doc, engine, W, (20, 14), (20, 0))
d = fd.wall(doc, engine, W, (20, 0), (0, 0))
p = fd.wall(doc, engine, P, (10, 0), (10, 14))
fresh = lambda o: doc.Objects.FindId(o.Id)
labels = dims.build(doc, lib, fresh(p))
assert [x.text for x in labels] == ["9'-9 3/4\"", "9'-9 3/4\""] and all(x.lockable and not x.stuck for x in labels)
assert [x.text for x in dims.build(doc, lib, fresh(p), "centers")] != [x.text for x in labels]
v = types.SimpleNamespace(Id="v")
labels[0].rects["v"] = ((10, 10, 60, 24), (74, 11, 22, 22))
assert dims.hit("v", (20, 20), labels) == (labels[0], "number") and dims.hit("v", (80, 20), labels)[1] == "lock"
assert dims.hit("v", (200, 200), labels) is None and dims.hit("other view", (20, 20), labels) is None

# while typing: an outline, nothing written
before = [str(o.Geometry.P) for o in meta.all_drivers(doc)]
polys, why = dims.preview(doc, lib, labels[0], "8'")
assert len(polys) >= 4 and why == ""
for text, word in (("", ""), ("8 x", ""), ("-3", ""), ("900'", "")):
    polys, why = dims.preview(doc, lib, labels[0], text)
    assert polys == [] and why, text
assert before == [str(o.Geometry.P) for o in meta.all_drivers(doc)]

# Enter: the wall moves by the difference, one undo step
del doc.records[:]
assert "Wall moved" in dims.commit(doc, lib, labels[0], "8'")
assert doc.records == ["Mind Canvas: move wall"]
x = fresh(p).Geometry.P[0].X
assert abs(abs(x - 10) - (117.75 - 96) / 12) < 1e-3
assert dims.commit(doc, lib, dims.build(doc, lib, fresh(p))[0], "8'") == ""       # what it already is
labels = dims.build(doc, lib, fresh(p))
refused(lambda: dims.commit(doc, lib, labels[0], "eight"), "")

# the lock
assert "Locked" in dims.toggle_lock(doc, lib, labels[0])
held = [q for q in dims.build(doc, lib, fresh(p)) if q.locked]
assert len(held) == 1
refused(lambda: dims.commit(doc, lib, held[0], "7'"), "locked")
assert dims.toggle_lock(doc, lib, held[0]) == "Unlocked." and not [q for q in dims.build(doc, lib, fresh(p)) if q.locked]

# a failing rebuild: a sentence, and the wall is where it was
x = fresh(p).Geometry.P[0].X
fd.FAIL.add(str(p.Id))
refused(lambda: dims.commit(doc, lib, dims.build(doc, lib, fresh(p))[0], "6'"), "Nothing changed")
fd.FAIL.clear()
assert abs(fresh(p).Geometry.P[0].X - x) < 1e-9

# a window: distances to the corners of its wall
win = doc.Objects.add(fd.curve((4, 14), (6, 14)))
core.write(doc, win, "Window - Fixed", {"width": 24, "height": 48, "sill": 36, "station": 60.0}, b.Id)
labels = dims.build(doc, lib, win)
assert labels and not any(q.lockable for q in labels)
was = labels[0].dim.value
assert "Moved" in dims.commit(doc, lib, labels[0], '30"')
assert abs(abs(meta.params(fresh(win))["station"] - 60) - abs(was - 30)) < 1e-3

# -- starting and stopping tools ----------------------------------------------------------------------------------
idle, sent, ran, posted = fi.Event(), [], [], []


class Idle(object):
    def __iadd__(self, f):
        idle.fns.append(f)
        return self

    def __isub__(self, f):
        idle.fns = [x for x in idle.fns if x is not f]
        return self


running = [False]
Rhino.RhinoApp = types.SimpleNamespace(Idle=Idle(), WriteLine=lambda s: sent.append(s), RunScript=lambda s, e: ran.append(s) or True,
                                       SendKeystrokes=lambda s, e: sent.append(s), SetFocusToMainWindow=lambda: None)
Rhino.Commands.Command.InCommand = lambda: running[0]
Rhino.Input.Custom.GetBaseClass.PostCustomMessage = posted.append
Rhino.ApplicationSettings = types.SimpleNamespace(CommandAliasList=types.SimpleNamespace(IsAlias=lambda n: True))


def tick():
    for f in list(idle.fns):
        f(None, None)


launch.command("MCDrawWall")
assert ran == [] and len(idle.fns) == 1             # never inside the click itself
tick()
assert ran == ["_MCDrawWall"] and not idle.fns
# while a tool of ours runs: it is asked to stop, and the next one starts when it has
running[0] = True
launch.begin("MCDrawWall")
launch.stoppable(fi.Getter())
launch.command("MCDrawFloor")
launch.command("MCDrawRoof")                        # changed your mind: only the last one starts
assert posted == ["mindcanvas.stop"] * 2 and len(idle.fns) == 1
tick()
assert len(ran) == 1
running[0] = False
launch.ended()
tick()
assert ran[1:] == ["_MCDrawRoof"]
# its own button again turns it off; another command is cancelled like Rhino does it; one that won't stop is reported
running[0] = True
launch.begin("MCDrawRoof")
launch.stoppable(fi.Getter())
del posted[:]
launch.command("MCDrawRoof")
assert posted == ["mindcanvas.stop"] and not idle.fns
launch.begin("MCStair")
launch.stop()
assert sent == ["!"]
launch.command("MCDrawWall")
launch._state()["until"] = 0
tick()
assert "finish the running command" in sent[-1] and not idle.fns
assert launch.recent()[:3] == ["MCStair", "MCDrawRoof", "MCDrawWall"]       # however they were started

# -- the timing log ----------------------------------------------------------------------------------------------------
import os
import tempfile
path = os.path.join(tempfile.mkdtemp(), "t.csv")
with timing.span("off"):
    pass
timing.enable(True, path)
with timing.span("move", "3 walls"):
    pass
timing.mark("tool start")
timing.done("tool start", "MCDrawWall")
timing.done("never started")
assert [r[0] for r in timing.summary()] and len(open(path).readlines()) == 3 and any("move" in s for s in timing.report())
timing.enable(False)
print("dims: ok")
