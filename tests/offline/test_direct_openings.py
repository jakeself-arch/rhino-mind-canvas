"""Windows and doors on their own: a click takes just that one, it drags along its wall, Rhino's own Move, Delete and Undo
work on it, and models from older versions are regrouped. Plain Python 3: python tests/offline/test_direct_openings.py"""
import livedoc as ld

L = ld.Live()
doc, engine, meta = L.doc, L.engine, L.meta
from mindcanvas import grouping, live, props, selection
from mindcanvas.viewport import overlay

W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
near = lambda a, b, t=1e-3: abs(a - b) < t
station = lambda o: L.params(o)["station"]
overlay.state().update(handles=True, labels=False)
mine = lambda o: [p for p in L.parts(w) if p.Attributes.GetUserString("mc.x.opening") == str(o.Id)]

w = L.wall(W, (0, 0), (20, 0))
n = len(L.parts(w))
a = L.window(w, 60)
b = L.window(w, 160)
L.idle()
assert len(L.parts(w)) == n + 2 and len(mine(a)) == 1

# -- a click takes one thing ---------------------------------------------------------------------------------------
L.click(mine(a)[0])
assert L.picked() == [a.Id] and len(doc.Objects.selected) == 2, "the window's part and its line, nothing of the wall"
L.click(grouping.own_parts(doc, w.Id)[0])
assert L.picked() == [w.Id], "a click on the wall takes the wall only"
L.click(L.fresh(a))
assert L.picked() == [a.Id]

# -- Rhino's own Move: the wall rebuilds once, the window keeps to its wall and stays selected ------------------------------
builds = engine.BUILDS[str(w.Id)]
L.click(mine(a)[0])
L.move(2, 3)
assert near(station(a), 84) and L.fresh(a).Geometry.P[0].Y == 0 and engine.BUILDS[str(w.Id)] == builds + 1
assert L.picked() == [a.Id] and len(doc.Objects.selected) == 2, "the click stays on it"
L.move(0, 0, 1)
assert near(L.params(a)["sill"], 48)
# onto the other window: back to where it was, and it says so
del L.said[:]
L.move(76 / 12.0)
assert near(station(a), 84) and mine(a) and "went back" in " ".join(L.said), L.said
# two windows that swap places
L.click(mine(a)[0])
L.move(0, 0, -1)
sa, sb = station(a), station(b)
L.doc.Objects.UnselectAll()


def swap():
    for o, d in ((a, sb - sa), (b, sa - sb)):
        g = L.fresh(o).Geometry.Duplicate()
        g.Transform(ld.shift(d / 12.0))
        doc.Objects.Replace(o.Id, g)


L.command("Swap", swap)
assert near(station(a), sb) and near(station(b), sa) and mine(a) and mine(b)

# -- Delete takes the window, the wall closes; deleting the wall takes its windows ------------------------------------------
L.click(mine(b)[0])
L.delete()
assert L.fresh(b) is None and not mine(b) and len(L.parts(w)) == n + 1
assert L.fresh(w) is not None and len(L.windows()) == 1
name = grouping.name("opening", b.Id)
assert L.undo() and L.undo() and L.fresh(b) is not None and mine(b), "two steps: the follow-up and the delete"

# -- the mouse, from above ----------------------------------------------------------------------------------------------------
top = L.view("top")
b0, a0 = station(b), station(a)
top.on = grouping.own_parts(doc, w.Id)[0]           # from above the pick finds the wall's top
assert L.press(top, (b0 / 12.0, 0)), "but the window stands there"
assert L.release(top)
assert L.picked() == [b.Id]
assert not L.press(top, (10, 0)) and overlay.state()["press"] is None, "beside a window the click is Rhino's"
assert not L.press(top, (b0 / 12.0, 0), shift=True) and not L.press(top, (b0 / 12.0, 0), gumball=True)

# drag it: an outline follows, nothing is built until the button comes up
del doc.records[:]
builds = engine.BUILDS[str(w.Id)]
doc.Objects.UnselectAll()
selection.touch()
assert L.press(top, (b0 / 12.0, 0))
assert L.drag(top, (b0 / 12.0 + 0.05, 0)) is None, "a shaky click is a click"
g = L.drag(top, (4, 0.4))
assert g is not None and g.ghost and "|" in g.text and engine.BUILDS[str(w.Id)] == builds
for x in (4.1, 4.2, 4.3):
    g = L.drag(top, (x, 0.4))
want = g.changes["station"]
L.release(top)
assert near(station(b), want) and abs(want - 4.3 * 12) < 1 and engine.BUILDS[str(w.Id)] == builds + 1
assert L.picked() == [b.Id] and doc.records == ["Mind Canvas: Move window"], doc.records
assert L.undo() and near(station(b), b0), "one undo"
assert L.redo() and near(station(b), want)

# beside the other one it stops; dropping it where it can't be changes nothing
wide = L.window(w, 120, width=96, sill=0, height=20)
L.idle()
top.on = mine(wide)[0]
s0 = station(wide)
L.press(top, (10, 0))
g = L.drag(top, (-40, 0))
assert not g.blocked and near(g.changes["station"], 48.5, 0.51), g
L.release(top)
assert near(station(wide), g.changes["station"])

# from the front the wall's face decides; up and down doesn't matter
front = L.view("front")
front.on = mine(a)[0]
s0 = station(a)
assert L.press(front, (s0 / 12.0, 5))
g = L.drag(front, (s0 / 12.0 - 1, 9))
assert near(g.changes["station"], s0 - 12, 1.01)
L.release(front)

# several things selected: Rhino's own drag moves them together
L.click(mine(a)[0])
L.click(mine(b)[0], add=True)
top.on = mine(a)[0]
assert not L.press(top, (station(a) / 12.0, 0)) and len(L.picked()) == 2

# a rebuild that fails leaves everything as it was
before, parts = station(a), sorted(str(p.Id) for p in L.parts(w))
ld.fd.FAIL.add(W)
top.on = mine(a)[0]
doc.Objects.UnselectAll()
selection.touch()
L.press(top, (before / 12.0, 0))
L.drag(top, (before / 12.0 + 1, 0))
del L.said[:]
L.release(top)
ld.fd.FAIL.clear()
assert near(station(a), before) and sorted(str(p.Id) for p in L.parts(w)) == parts and "Nothing changed" in " ".join(L.said), L.said

# -- a model from an older version: everything in the wall's group --------------------------------------------------------------
i = grouping.index_of(doc, "wall", w.Id)
for o in L.parts(w):
    x = o.Attributes.Duplicate()
    x.RemoveFromAllGroups()
    x.AddToGroup(i)
    doc.Objects.ModifyAttributes(o, x, True)
x = L.fresh(a).Attributes.Duplicate()
x.RemoveFromAllGroups()
doc.Objects.ModifyAttributes(L.fresh(a), x, True)
L.click(mine(a)[0])
assert len(L.picked()) > 1, "the fault he found"
n = len(L.undos)
from mindcanvas import shell
builds = engine.BUILDS[str(w.Id)]
shell.regroup()
assert len(L.undos) == n and engine.BUILDS[str(w.Id)] == builds, "no undo step, no rebuild"
L.click(mine(a)[0])
assert L.picked() == [a.Id]
assert grouping.upgrade(doc) == 0

# the whole wall deleted: its windows go with it
L.click(grouping.own_parts(doc, w.Id)[0])
L.delete()
assert not L.windows() and not [o for o in doc.Objects.d.values() if not o.IsDeleted and meta.is_part(o)]
print("test_direct_openings: OK")
