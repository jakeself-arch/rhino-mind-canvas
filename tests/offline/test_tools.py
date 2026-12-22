"""The drawing tools and the commands on a selection, with scripted input (mindcanvas/cmd/draw*.py, chain, flip, split,
delete, pickstyle, remove). Plain Python 3: python tests/offline/test_tools.py"""
import types

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import Rhino
import scriptcontext

from mindcanvas import launch, props, remove, runs, safe, selection, styles
from mindcanvas.cmd import delete, drawcurtain, drawfloor, drawroof, drawwall, flip, pickstyle, split, ui
from mindcanvas.openings import core

lib = library.get()
W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
OK, CANCEL, FAILED = 0, 1, 2
said = Rhino.RhinoApp.lines
drivers = lambda k=None: meta.all_drivers(doc, k)
ends = lambda o: [(round(p.X, 3), round(p.Y, 3)) for p in o.Geometry.TryGetPolyline()[1]]


def clear():
    for o in list(doc.Objects.d.values()):
        o.IsDeleted = True
    doc.Objects.UnselectAll()
    fd.FAIL.clear()
    del said[:]
    selection.touch_model()


def drew(name):
    return [a for n, a in fi.DRAWN if n == name]


# W: two walls in one go, the second stopped with Esc after two clicks (kept)
ui.set_current_assembly("wall", W, doc)
fi.script((0, 0), (0, 14), (20, 14), "enter", (30, 0), (40, 0), "esc")
assert drawwall.run() == OK
ws = drivers("wall")
assert [ends(w) for w in ws] == [[(0, 0), (0, 14), (20, 14)], [(30, 0), (40, 0)]]
assert all(meta.get(w, meta.ASSEMBLY) == W and fd.parts(doc, meta, w) for w in ws)
assert drew("DrawPolyline") and drew("Draw2dText"), "the band and its label show while drawing"
assert any(a[0] == "14'-0\"" for a in drew("Draw2dText"))
assert "Start of the wall" in fi.PROMPTS[0] and any("Enter to finish" in p for p in fi.PROMPTS)

# undo drops a point, then the last wall; Close and a click on the start close the line; options stick
clear()
fi.script((0, 0), (5, 0), "undo", (6, 0), "enter", "undo", ("Height", 8.0), ("Flip", True), (0, 0), (10, 0), (10, 10), "Close", "esc")
assert drawwall.run() == OK
w, = drivers("wall")
assert ends(w) == [(0, 0), (10, 0), (10, 10), (0, 0)] and meta.params(w)["height"] == 96 and meta.params(w)["flip"] is True
clear()
scriptcontext.sticky.clear()
ui.set_current_assembly("wall", P, doc)
fi.script((0, 0), (10, 0), (10, 10), (0, 0), "stop")
drawwall.run()
w, = drivers("wall")
assert w.Geometry.IsClosed and meta.get(w, meta.ASSEMBLY) == P

# a double click on the same point adds nothing; Esc at once does nothing; a height of zero is refused
clear()
fi.script((0, 0), (0, 0), (8, 0), (8, 0), ("Height", 0.0), "enter", "esc")
drawwall.run()
w, = drivers("wall")
assert ends(w) == [(0, 0), (8, 0)] and meta.params(w)["height"] == 120 and "above zero" in " ".join(said)
clear()
fi.script("esc")
assert drawwall.run() == CANCEL and not drivers()

# a wall that can't be built leaves nothing behind and the tool goes on
clear()
fd.FAIL.add(P)
fi.script((0, 0), (8, 0), "enter", "esc")
assert drawwall.run() == CANCEL
assert not drivers() and not [o for o in doc.Objects.d.values() if not o.IsDeleted]
assert "Nothing was added" in " ".join(said)

# FL: a room, the same room again, the whole building, corners outside the walls
clear()
ui.set_current_assembly("wall", W, doc)
box = [((0, 0), (0, 14)), ((0, 14), (20, 14)), ((20, 14), (20, 0)), ((20, 0), (0, 0))]
for a, b in box:
    fd.wall(doc, engine, W, a, b)
fd.wall(doc, engine, P, (10, 0), (10, 14))
made = []
real = engine.create


def create(d, o, name, prm=None, lib_=None):
    """Floors and roofs are not built offline: their line and settings are enough."""
    if lib.assembly(name).get("kind", "wall") in ("floor", "roof", "curtain_wall"):
        meta.write_driver(d, o, lib.assembly(name)["kind"], name, prm)
        made.append((ends(o), prm))
        return engine.BuildResult(o.Id) if False else types.SimpleNamespace(part_ids=[1], seconds=0.0, warnings=[], joined=[])
    return real(d, o, name, prm, lib_)


engine.create = create
fi.script((3, 3), (3, 3), (30, 0), (40, 0), (40, 10), "enter", ("Area", 1), (12, 5), "undo", "esc")
assert drawfloor.run() == OK
room, corners, whole = made
xs = sorted(set(x for x, _ in room[0]))
assert abs(xs[1] - 10) < 1e-3 and -0.6 < xs[0] < 0, "from the framing's outside to the middle of the partition"
assert room[1]["reference"] == "top" and "already a floor" in " ".join(said)
assert corners[0] == [(30, 0), (40, 0), (40, 10), (30, 0)]
assert max(x for x, _ in whole[0]) > 20 and len(whole[0]) == 5
assert len(drivers("floor")) == 2, "undo took the last floor back"
assert any("sq ft" in str(a[0]) for a in drew("Draw2dText"))

# RF: on top of the walls
del made[:]
fi.script((12, 5), "esc")
assert drawroof.run() == OK
assert made[0][1]["base_offset"] == 108 and len(made[0][0]) == 5
lines = [a[0] for a in drew("DrawPolyline")]
assert len(lines) > 4 and max(p.Z for l in lines for p in l) > 10, "the planes of the roof under the mouse, not just the outline"
assert any(" in 12" in str(a[0]) or ":12" in str(a[0]) for a in drew("Draw2dText")), [a[0] for a in drew("Draw2dText")]

# on corners the roof shows from the third one, as high as the last roof
fi.script("Corners", (60, 0), (80, 0), (80, 12), (60, 12), "enter", "esc")
assert drawroof.run() == OK
lines = [a[0] for a in drew("DrawPolyline")]
assert max(p.Z for l in lines for p in l) > 11 and made[-1][0][0] == (60, 0)
fi.script("Corners", (60, 0), (80, 0), (100, 0), (100, 0), "undo", "undo", "undo", "undo", "esc")       # all on one line: no roof, no error
del said[:]
drawroof.run()
assert not any("preview" in l for l in said), said

# CW
del made[:]
fi.script(("Spacing", 4.0), (0, 50), (20, 50), "enter", "esc")
drawcurtain.run()
assert made[0][1]["spacing"] == 48 and made[0][0] == [(0, 50), (20, 50)]
engine.create = real

# FP: walls turn, a door goes through its four swings, a window has nothing to flip; one undo step
clear()
a = fd.wall(doc, engine, W, (0, 0), (20, 0))
b = fd.wall(doc, engine, W, (0, 30), (20, 30), flip=True)
door = doc.Objects.add(fd.curve((4, 0), (7, 0)))
core.write(doc, door, "Door - Wood Flush", {"width": 36, "height": 84, "sill": 0, "station": 66.0}, a.Id)
win = doc.Objects.add(fd.curve((10, 0), (12, 0)))
core.write(doc, win, "Window - Fixed", {"width": 24, "height": 48, "sill": 36, "station": 132.0}, a.Id)
now = lambda o: meta.params(doc.Objects.FindId(o.Id))
del doc.records[:]
doc.Objects.Select(a.Id), doc.Objects.Select(b.Id)
selection.touch()
assert flip.run() == OK
assert now(a)["flip"] is True and now(b)["flip"] is False and doc.records == ["Mind Canvas: flip"]
seen = []
for _ in range(4):
    flip.flip(doc, lib, [doc.Objects.FindId(door.Id)])
    st = props.settings(lib, doc.Objects.FindId(door.Id))
    seen.append((st["swing"], st["hinge"]))
assert sorted(seen) == [("in", "left"), ("in", "right"), ("out", "left"), ("out", "right")]
assert flip.flip(doc, lib, [doc.Objects.FindId(win.Id)]) == 0
fd.FAIL.add(str(b.Id))
try:
    flip.flip(doc, lib, [doc.Objects.FindId(a.Id), doc.Objects.FindId(b.Id)])
    raise AssertionError("a wall that can't be built was flipped")
except safe.EditFailed:
    pass
assert now(a)["flip"] is True and now(b)["flip"] is False, "none turned"
fd.FAIL.clear()

# PS: to the selection, or as the active style
doc.Objects.UnselectAll()
c = fd.wall(doc, engine, P, (0, 60), (20, 60))
picked = []
from mindcanvas.cmd import pick
pick.one = lambda d, prompt, kinds=None: (picked.append((prompt, kinds)), doc.Objects.FindId(c.Id))[1]
doc.Objects.Select(a.Id)
selection.touch()
assert pickstyle.run() == OK
assert meta.get(doc.Objects.FindId(a.Id), meta.ASSEMBLY) == P and picked[0][1] == ("wall",)
doc.Objects.UnselectAll()
selection.touch()
pickstyle.run()
assert ui.current_assembly(lib, "wall", doc) == P and "draw with" in said[-1]

# SP
doc.Objects.UnselectAll(), doc.Objects.Select(c.Id)
selection.touch()
n = len(drivers("wall"))
fi.script((0, 60), (12, 60))                    # the very end is refused with a sentence, then a good place
assert split.run() == OK and len(drivers("wall")) == n + 1
assert "from the wall's ends" in " ".join(said)

# Delete: the wall, its line, parts, door and window; the wall it was joined to rebuilds
doc.Objects.UnselectAll()
e = fd.wall(doc, engine, W, (0, 0), (0, -10))
linked = meta.joined_ids(doc.Objects.FindId(a.Id))
doc.Objects.Select(a.Id)
selection.touch()
del fd.BUILT[:], doc.records[:]
assert delete.run() == OK
gone = lambda o: doc.Objects.FindId(o.Id) is None
assert gone(a) and gone(door) and gone(win) and not meta.parts_of(doc, a.Id) and doc.records == ["Mind Canvas: delete"]
assert str(e.Id) not in linked or str(e.Id) in fd.BUILT
assert "Deleted 1 wall" in " ".join(said)
# an opening alone: its wall closes up
door2 = doc.Objects.add(fd.curve((4, 30), (7, 30)))
core.write(doc, door2, "Door - Wood Flush", {"width": 36, "height": 84, "sill": 0, "station": 66.0}, b.Id)
del fd.BUILT[:]
assert remove.delete(doc, [doc.Objects.FindId(door2.Id)], lib) == (1, []) and fd.BUILT == [str(b.Id)] and gone(door2)

# the toolbar's button knows the tool that is on
assert launch.tool() is None
from mindcanvas import boot
assert [boot.command_name(n) for n in ("drawwall", "flip", "assembly", "editroof")] == ["MCDrawWall", "MCFlip", "MCSetAssembly", "MCEditRoof"]
on = []
launch.on_change("test", lambda: on.append(launch.tool()))
fi.script("esc")
boot.run("drawwall")
assert on == ["MCDrawWall", None]
launch.on_change("test", None)
print("tools: ok")
