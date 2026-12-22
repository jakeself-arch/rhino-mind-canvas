"""Walls without a visible curve: a click takes the wall with its path, and Rhino's own Move, Copy, Mirror, Scale, Paste, Delete, Undo
and Redo work on it. Models from older versions are brought along. Plain Python 3: python tests/offline/test_direct_walls.py"""
import livedoc as ld

L = ld.Live()
doc, engine, meta = L.doc, L.engine, L.meta
import scriptcontext
import System
from mindcanvas import grouping, moved, onestep, pathlines, runs, selection, shell, wallnet

W, P = "Ext - 2x6 Wood, Fiber Cement", "Int - 2x4 Wood Partition"
near = lambda a, b, t=1e-3: abs(a - b) < t
alive = lambda: [o for o in doc.Objects.d.values() if not o.IsDeleted]
own = lambda w: grouping.own_parts(doc, L.fresh(w).Id)
door = "Door - Wood Flush"


def clean(what):
    """Every part belongs to a wall that is there, and to that wall's own groups."""
    ids = set(str(d.Id) for d in meta.all_drivers(doc))
    for o in alive():
        if meta.is_part(o):
            assert o.Attributes.GetUserString(meta.DRIVER) in ids, (what, "a part without a wall")
    for d in meta.all_drivers(doc):
        assert meta.get(d, meta.SELF) == str(d.Id) or grouping.core.is_opening(d) and not meta.get(d, meta.SELF), what
        if meta.get(d, meta.TYPE) == "wall":
            g = set(tuple(o.Attributes.GetGroupList()) for o in own(d))
            assert g == set([(d.Attributes.GetGroupList()[-1],)]) and len(own(d)) == len(set(l for l in map(lambda o: o.Id, own(d)))), what
            assert len(own(d)) == LAYERS[meta.get(d, meta.ASSEMBLY)], (what, len(own(d)))


a = L.wall(W, (0, 0), (20, 0))
b = L.wall(P, (10, 0), (10, 12))
LAYERS = {W: len(own(a)), P: len(own(b))}
win = L.window(a, 48)
dr = L.window(a, 180, 36, 84, 0, door)
L.idle()
clean("built")

# -- the path is in the wall's group and nobody sees it ------------------------------------------------------------------------
got = set(str(o.Id) for o in L.group(own(a)[0]))
assert str(a.Id) in got and got == set(str(o.Id) for o in own(a)) | set([str(a.Id)])
c = pathlines._state()["conduit"]
assert c.Enabled and c.ids == set(str(x.Id) for x in (a, b, win, dr)), "just the lines"
e = ld.types.SimpleNamespace(CullObject=False)
c.ObjectCulling(e)
assert e.CullObject
assert [str(x) for x in grouping.members(doc, L.fresh(a))][0] == str(a.Id) and len(grouping.members(doc, L.fresh(a))) == len(got)

# -- Move -------------------------------------------------------------------------------------------------------------------------
builds = dict(engine.BUILDS)
L.click(own(b)[0])
L.move(-3)
assert L.ends(b) == [(7, 0), (7, 12)] and L.picked() == [b.Id], "moved, and still selected"
assert engine.BUILDS[str(b.Id)] == builds[str(b.Id)] + 1 and engine.BUILDS[str(a.Id)] == builds[str(a.Id)] + 1, "one rebuild each"
clean("moved")
assert L.undo() and L.ends(b) == [(10, 0), (10, 12)]
clean("undone in one step")
assert L.redo() and L.ends(b) == [(7, 0), (7, 12)] and not L.redos
clean("redone in one step")
L.click(own(b)[0])
L.move(1)
L.move(1)
assert L.ends(b)[0] == (9, 0)
assert L.undo() and L.ends(b)[0] == (8, 0) and L.undo() and L.ends(b)[0] == (7, 0)
assert L.redo() and L.ends(b)[0] == (8, 0) and L.redo() and L.ends(b)[0] == (9, 0) and not L.redos
clean("two moves there and back")
L.undo()
L.undo()
# what follows is in the user's own record, whatever he did
for do, label in ((lambda: L.move(1), "Move"), (lambda: L.copy(3), "Copy"), (lambda: L.transform(ld.mirror_x(30), True, "Mirror"), "Mirror"),
                  (L.delete, "Delete")):
    n, was, count = len(L.undos), sorted(str(o.Id) for o in alive()), len(L.walls())
    L.click(own(b)[0])
    do()
    assert len(L.undos) == n + 1 and L.undos[-1][0] == label, (label, [u[0] for u in L.undos[n:]])
    clean(label)
    assert L.undo() and sorted(str(o.Id) for o in alive()) == was and len(L.walls()) == count, label
    clean(label + " undone")
    assert L.redo() and not L.redos and len(L.undos) == n + 1
    clean(label + " redone")
    L.undo()
n = len(L.undos)
L.command("Nothing of ours", lambda: doc.Objects.add(ld.fd.curve((50, 50), (60, 50))))
assert len(L.undos) == n + 1
L.undo()
# live mode may hear of the end before the readers of the model do: it must not build from what they remember
wallnet.net(doc)
hooks = ld.Rhino.Commands.Command.UndoRedo.fns
hooks.reverse()
L.click(own(b)[0])
L.move(-2)
assert L.ends(b)[0] == (5, 0) and str(b.Id) in meta.joined_ids(L.fresh(a)), "still joined where it is now"
assert abs(wallnet.find(wallnet.net(doc), b.Id).pts[0][0] - 60) < 1e-6
hooks.reverse()
L.undo()
# several at once by one command, and a failing one: still one record, and everything whole
L.click(own(a)[0])
L.click(own(b)[0], add=True)
n = len(L.undos)
ld.fd.FAIL.add(P)
L.move(1)
ld.fd.FAIL.clear()
assert len(L.undos) == n + 1 and L.undo() and L.ends(a) == [(0, 0), (20, 0)] and L.ends(b)[0] == (7, 0)
clean("a move that failed, undone")

# a Rhino that doesn't tell before a record ends: a record of its own on Idle, tied to the user's
L.tells_before_end, L.ties = False, True
L.click(own(b)[0])
L.move(-3)
n = len(L.undos)
assert L.undos[-1][0] == "Mind Canvas update" and L.ends(b)[0] == (4, 0)
assert L.undo() and L.ends(b)[0] == (7, 0) and len(L.undos) == n - 2 and L.redo() and L.ends(b)[0] == (4, 0) and not L.redos
L.undo()
clean("tied")
# somebody who is quicker than Idle, and other things in between
L.click(own(b)[0])
L.move(1)
assert L.run_script("_Undo") and L.run_script("_Undo")
L.idle()
assert L.ends(b)[0] == (7, 0), "no third undo"
n = len(L.undos)
L.command("Line", lambda: doc.Objects.add(ld.fd.curve((50, 50), (60, 50))))
assert L.undo() and len(L.undos) == n and L.redo() and len(L.undos) == n + 1, "a plain step is one step"
L.undo()
onestep.ON = False
L.click(own(b)[0])
L.move(1)
assert L.undo() and L.ends(b)[0] == (8, 0) and L.undo() and L.ends(b)[0] == (7, 0), "switched off: two"
onestep.ON = True
L.tells_before_end, L.ties = True, False

# both walls at once: each built once
builds = dict(engine.BUILDS)
L.click(own(a)[0])
L.click(own(b)[0], add=True)
L.move(0, 5)
assert L.ends(a) == [(0, 5), (20, 5)] and L.ends(b) == [(7, 5), (7, 17)]
assert [engine.BUILDS[str(x.Id)] - builds[str(x.Id)] for x in (a, b)] == [1, 1]
assert set(map(str, L.picked())) == set([str(a.Id), str(b.Id)])
clean("two at once")
L.undo()

# with everything selected the windows stay where they are in the wall
builds = dict(engine.BUILDS)
for o in alive():
    doc.Objects.Select(o.Id)
L.move(2, 2)
assert L.params(win)["station"] == 48 and L.params(dr)["station"] == 180 and engine.BUILDS[str(a.Id)] == builds[str(a.Id)] + 1
clean("all")
L.undo()
assert L.ends(a) == [(0, 0), (20, 0)]

# the wall's path on a layer that is off: it goes after its parts
builds = dict(engine.BUILDS)
doc.Objects.UnselectAll()
for o in own(b):
    doc.Objects.Select(o.Id)
L.move(1)
assert L.ends(b)[0] == (8, 0) and L.picked() == [b.Id]
clean("carried")
L.undo()
assert L.ends(b)[0] == (7, 0)
doc.Objects.UnselectAll()
doc.Objects.Select(own(b)[0].Id)
L.move(1)
assert L.ends(b)[0] == (7, 0), "a single part moved is no wall moved"

# -- it can't lean ---------------------------------------------------------------------------------------------------------------
L.click(own(b)[0])
del L.said[:]
L.transform(ld.matrix([[1, 0, 0, 0], [0, 0.8, -0.6, 0], [0, 0.6, 0.8, 0], [0, 0, 0, 1]]), name="Rotate3D")
assert L.ends(b) == [(7, 0), (7, 12)] and "went back" in " ".join(L.said), L.said
clean("leaning")

# -- Copy ------------------------------------------------------------------------------------------------------------------------------
before = set(str(w.Id) for w in L.walls())
fresh = lambda: [w for w in L.walls() if str(w.Id) not in before]
L.click(own(a)[0])
L.copy(0, 20)
(c1,) = fresh()
assert L.ends(c1) == [(0, 20), (20, 20)]
ops = grouping.core.hosted(doc, c1.Id)
assert sorted(meta.params(o)["station"] for o in ops) == [48, 180] and set(o.Id for o in ops).isdisjoint([win.Id, dr.Id])
assert all(len(grouping.opening_parts(doc, o)) == 1 for o in ops) and len(L.windows()) == 4
assert not meta.joined_ids(c1) and L.ends(a) == [(0, 0), (20, 0)]
clean("copied")
# the copy is a wall of its own
L.click(own(c1)[0])
L.move(1)
assert L.ends(c1)[0] == (1, 20) and L.ends(a)[0] == (0, 0)
L.undo()
assert L.undo() and not fresh() and len(L.windows()) == 2, "one undo takes the copy away"
clean("copy undone")
assert L.redo() and len(fresh()) == 1 and len(L.windows()) == 4
clean("copy redone")
L.undo()

# a wall copied with one of its windows picked too, and with the ones it was joined to
L.click(own(a)[0])
L.click(own(b)[0], add=True)
L.click(grouping.opening_parts(doc, L.fresh(win))[0], add=True)
L.copy(40)
c1, c2 = sorted(fresh(), key=lambda w: L.ends(w))
assert L.ends(c1) == [(40, 0), (60, 0)] and L.ends(c2) == [(47, 0), (47, 12)] and len(L.windows()) == 4
assert meta.joined_ids(c1) == set([str(c2.Id)]) and meta.joined_ids(L.fresh(a)) == set([str(b.Id)])
clean("copied together")
L.undo()

# Array: several copies in one command
def array():
    for i in (1, 2, 3):
        for o in [L.fresh(b)] + own(b):
            if not doc.Objects.FindId(o.Id).IsSelected():
                continue
            g = o.Geometry.Duplicate()
            g.Transform(ld.shift(20.0 * i))
            doc.Objects.add(g, o.Attributes.Duplicate())


L.click(own(b)[0])
L.command("Array", array)
assert sorted(L.ends(w)[0][0] for w in fresh()) == [27, 47, 67]
clean("array")
L.undo()
assert not fresh()

# the path stayed behind (its layer is off): the copy gets one
doc.Objects.UnselectAll()
for o in own(b):
    doc.Objects.Select(o.Id)
L.copy(30)
(c1,) = fresh()
assert L.ends(c1) == [(37, 0), (37, 12)]
clean("copied without its path")
L.undo()

# locks stay with the wall they belong to
d = L.wall(P, (15, 0), (15, 12))
before.add(str(d.Id))
walls = wallnet.net(doc, L.lib)
wallnet.lock(doc, walls, (str(b.Id), 0), (str(d.Id), 0))
L.idle()
L.click(own(b)[0])
L.copy(0, 30)
(c1,) = fresh()
assert not c1.Attributes.GetUserString("mc.locks") and L.fresh(b).Attributes.GetUserString("mc.locks")
L.undo()
L.click(own(b)[0])
L.move(1)
assert L.ends(b)[0] == (8, 0) and L.ends(d)[0] == (16, 0), "a locked wall follows a Move"
clean("locked")
assert L.undo() and L.ends(b)[0] == (7, 0) and L.ends(d)[0] == (15, 0), "in one step"

# -- cut and paste, and a paste from another model -------------------------------------------------------------------------------------------
L.click(own(a)[0])
clip = [(o.Geometry.Duplicate(), o.Attributes.Duplicate()) for o in L.group(own(a)[0])]
L.delete()
assert L.fresh(a) is None and not L.windows()
clean("cut")
before = set(str(w.Id) for w in L.walls())
L.command("Paste", lambda: [doc.Objects.add(g, x) for g, x in clip])
(a2,) = fresh()
assert L.ends(a2) == [(0, 0), (20, 0)] and sorted(meta.params(o)["station"] for o in L.windows()) == [48, 180], "with its windows"
clean("pasted")
L.undo()
L.undo()
assert L.fresh(a) is not None and len(L.windows()) == 2
clean("back")
before = set(str(w.Id) for w in L.walls())

# -- Mirror ------------------------------------------------------------------------------------------------------------------------------------
side = lambda w: wallnet.find(wallnet.net(doc, L.lib), w.Id)
r = side(a)
assert not L.params(a).get("flip")
L.click(own(a)[0])
L.transform(ld.mirror_x(30), copy=True, name="Mirror")
(m,) = fresh()
assert L.ends(m) == [(60, 0), (40, 0)] and L.params(m)["flip"] is True
q = side(m)
assert abs(sum(r.core)) > 0.1 and near(q.core[0], -r.core[1]) and near(q.core[1], -r.core[0]), "its outside is on the same side"
md = [o for o in grouping.core.hosted(doc, m.Id) if meta.get(o, meta.ASSEMBLY) == door][0]
t = grouping.core.merged_type(L.lib, door)
assert meta.params(md)["hinge"] != t["hinge"] and meta.params(md)["swing"] == t["swing"] and meta.params(md)["station"] == 180
clean("mirrored copy")
L.undo()
L.click(own(a)[0])
L.transform(ld.mirror_x(30), name="Mirror")
assert L.params(a)["flip"] is True and L.params(dr)["hinge"] != t["hinge"]
assert L.undo() and not L.params(a).get("flip") and L.params(dr).get("hinge", t["hinge"]) == t["hinge"]
clean("mirror undone")
# a door on its own turns around in its wall
L.click(grouping.opening_parts(doc, L.fresh(dr))[0])
L.transform(ld.mirror_x(15), name="Mirror")
assert L.params(dr)["hinge"] != t["hinge"] and L.params(dr)["swing"] == t["swing"] and near(L.params(dr)["station"], 180)
L.undo()
L.click(grouping.opening_parts(doc, L.fresh(dr))[0])
L.transform(ld.matrix([[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), name="Mirror")
assert L.params(dr)["swing"] != t["swing"] and L.params(dr).get("hinge", t["hinge"]) == t["hinge"]
L.undo()
# a closed wall keeps its outside outside
room = L.wall(W, (100, 0), (100, 10), (110, 10), (110, 0), (100, 0))
L.click(own(room)[0])
L.transform(ld.mirror_x(100), name="Mirror")
assert not L.params(room).get("flip") and L.ends(room)[2] == (90, 10)
L.undo()

# -- Scale ---------------------------------------------------------------------------------------------------------------------------------------
L.click(own(b)[0])
L.transform(ld.scale(sz=1.5), name="Scale1D")
assert L.params(b)["height"] == 162 and L.ends(b) == [(7, 0), (7, 12)]
L.undo()
L.click(own(b)[0])
L.transform(ld.scale(sy=0.5), name="Scale1D")
assert L.params(b)["height"] == 108 and L.ends(b) == [(7, 0), (7, 6)]
clean("scaled")
L.undo()

# the model goes from feet to inches: everything is scaled by 12, no wall gets higher
for o in alive():
    doc.Objects.Select(o.Id)
type(doc).ModelUnitSystem = "in"
L.transform(ld.scale(12, 12, 12), name="Units")
assert L.params(b)["height"] == 108 and L.ends(b) == [(84, 0), (84, 144)] and L.params(win)["station"] == 48
type(doc).ModelUnitSystem = "ft"
L.undo()
clean("units")

# -- windows between walls -----------------------------------------------------------------------------------------------------------------------------
far = L.wall(W, (0, 40), (20, 40))
L.click(grouping.opening_parts(doc, L.fresh(win))[0])
L.move(2, 40)
assert meta.get(L.fresh(win), "mc.host") == str(far.Id) and near(L.params(win)["station"], 72) and L.picked() == [win.Id]
assert len(grouping.opening_parts(doc, L.fresh(win))) == 1 and len(L.windows()) == 2
clean("into another wall")
assert L.undo() and meta.get(L.fresh(win), "mc.host") == str(a.Id)
clean("and back")
L.click(grouping.opening_parts(doc, L.fresh(win))[0])
L.copy(5)
assert sorted(L.params(o)["station"] for o in L.windows()) == [48, 108, 180]
clean("a window copied along its wall")
L.undo()
L.click(grouping.opening_parts(doc, L.fresh(win))[0])
L.copy(0, 40)
assert len(L.windows()) == 3 and len(grouping.core.hosted(doc, far.Id)) == 1
L.undo()
del L.said[:]
L.click(grouping.opening_parts(doc, L.fresh(win))[0])
L.copy(0.5)
assert len(L.windows()) == 2 and "was not copied" in " ".join(L.said) and grouping.opening_parts(doc, L.fresh(win))
clean("no room for a copy")

# -- Delete ----------------------------------------------------------------------------------------------------------------------------------------------
builds = dict(engine.BUILDS)
L.click(own(a)[0])
L.delete()
assert L.fresh(a) is None and L.fresh(win) is None and engine.BUILDS[str(b.Id)] == builds[str(b.Id)] + 1, "its neighbor closes up"
assert not [o for o in alive() if o.Geometry is a.Geometry], "no curve left behind"
clean("deleted")
assert L.undo() and L.fresh(a) is not None and len(L.windows()) == 2
clean("delete undone")
assert L.redo() and L.fresh(a) is None and not L.windows()
clean("delete redone")
L.undo()
# its parts deleted while its path could not be (locked layer)
for o in own(far):
    doc.Objects.Select(o.Id)
L.click(own(far)[0])
doc.Objects.selected.remove(str(far.Id))
L.delete()
assert L.fresh(far) is None
clean("deleted without its path")

# -- SelCrv picks the lines nobody sees: what is done to them is not done to the walls
def curves():
    doc.Objects.UnselectAll()
    for o in [L.fresh(a), L.fresh(b), L.fresh(win), sketch]:
        doc.Objects.Select(o.Id)


sketch = doc.Objects.add(ld.fd.curve((0, 70), (9, 70)))
builds, n = dict(engine.BUILDS), len(L.windows())
curves()
L.delete()
assert L.fresh(sketch) is None and L.fresh(a) is not None and L.fresh(win) is not None and engine.BUILDS == builds
clean("SelCrv, Delete")
assert L.undo() and L.fresh(sketch) is not None
curves()
L.move(3)
assert L.ends(sketch) == [(3, 70), (12, 70)] and L.ends(a) == [(0, 0), (20, 0)] and L.ends(b)[0] == (7, 0) and engine.BUILDS == builds
curves()
k = len(L.walls())
L.copy(3)
assert len(L.walls()) == k and len(L.windows()) == n and engine.BUILDS == builds
clean("SelCrv, Copy")

# -- a model from an older version ------------------------------------------------------------------------------------------------------------------------
for x in meta.all_drivers(doc):
    q = x.Attributes.Duplicate()
    q.RemoveFromAllGroups()
    q.DeleteUserString(meta.SELF)
    q.DeleteUserString(meta.OPENINGS)
    doc.Objects.ModifyAttributes(x, q, True)
pathlines._state()["ids"].clear()
builds, n = dict(engine.BUILDS), len(L.undos)
shell.regroup()
assert engine.BUILDS == builds and len(L.undos) == n
clean("brought along")
assert c.Enabled and str(a.Id) in c.ids and str(win.Id) in c.ids
assert grouping.upgrade(doc) == 0
before = set(str(w.Id) for w in L.walls())
L.click(own(a)[0])
L.copy(0, 60)
assert len(fresh()) == 1 and len(grouping.core.hosted(doc, fresh()[0].Id)) == 2
clean("a copy in it")

# -- the model was in an older version for a while and comes back -------------------------------------------------------------------------------
def reopen(events=False):
    """Everything is in the model already when the UI looks at it; with events: Rhino also tells about every object it reads."""
    if events:
        for o in alive():
            ld.Rhino.RhinoDoc.AddRhinoObject(None, ld.types.SimpleNamespace(TheObject=o, ObjectId=o.Id))
        L.idle()
    shell.regroup()
    L.idle()


def stale(w, text):
    q = L.fresh(w).Attributes.Duplicate()
    q.SetUserString(meta.OPENINGS, text)
    doc.Objects.ModifyAttributes(L.fresh(w), q, True)


far = L.wall(W, (0, 200), (20, 200))
L.window(far, 60)
kept = L.fresh(far).Attributes.GetUserString(meta.OPENINGS)
new = L.window(far, 160)                    # the older version builds it and doesn't note it
stale(far, kept)
reopen()
before = set(str(w.Id) for w in L.walls())
L.click(own(far)[0])
L.copy(0, 20)
assert len(grouping.core.hosted(doc, fresh()[0].Id)) == 2, "the copy has the window from the older version too"
clean("a window from an older version")
L.undo()
grouping.core.hosted(doc, far.Id)
for events in (False, True):
    # a wall copied there: a line, and parts that name the first wall
    before = set(str(w.Id) for w in L.walls())
    L.live.disable()
    L.click(own(far)[0])
    L.click(grouping.opening_parts(doc, L.fresh(new))[0], add=True)
    L.copy(0, 30)
    L.live.enable()
    ids = set(str(p.Id) for p in own(far) if L.group(p)[0:] and str(far.Id) in set(str(x.Id) for x in L.group(p)))
    assert len(own(far)) == 2 * len(ids), "the fault: the first wall has everything twice"
    reopen(events)
    (c1,) = fresh()
    assert L.ends(c1) == [(0, 230), (20, 230)] and len(grouping.core.hosted(doc, c1.Id)) == 2 and len(grouping.core.hosted(doc, far.Id)) == 2
    assert set(str(p.Id) for p in own(far)) == ids, "the first wall's own parts were not touched"
    clean("a wall copied in an older version")
    # and there the first wall was rebuilt, which took the copied parts away: only the line is left
    before.add(str(c1.Id))
    L.live.disable()
    L.click(own(far)[0])
    L.copy(0, 60)
    engine.build(doc, far.Id, L.lib)
    L.live.enable()
    assert not own(fresh()[0])
    reopen(events)
    (c2,) = fresh()
    assert L.ends(c2) == [(0, 260), (20, 260)] and own(c2) and len(grouping.core.hosted(doc, c2.Id)) == 2
    clean("only its line was left")
    for x in (c1, c2):
        L.click(own(x)[0])
        L.delete()
# a copy that was built there is a wall already: nothing is built again
before = set(str(w.Id) for w in L.walls())
L.live.disable()
L.click(own(far)[0])
L.copy(0, 30)
engine.build(doc, far.Id, L.lib)
(c1,) = fresh()
engine.build(doc, c1.Id, L.lib)
q = L.fresh(c1).Attributes.Duplicate()
q.SetUserString(meta.SELF, str(far.Id))
doc.Objects.ModifyAttributes(L.fresh(c1), q, True)
L.live.enable()
builds = dict(engine.BUILDS)
reopen(True)
assert engine.BUILDS == builds and meta.get(L.fresh(c1), meta.SELF) == str(c1.Id)
clean("built in an older version")

# -- opening a file adds everything; nothing is a copy then -------------------------------------------------------------------------------------------------
builds, n = dict(engine.BUILDS), len(L.undos)
for o in alive():
    ld.Rhino.RhinoDoc.AddRhinoObject(None, ld.types.SimpleNamespace(TheObject=o, ObjectId=o.Id))
L.idle()
assert engine.BUILDS == builds and len(L.undos) == n

# -- off ------------------------------------------------------------------------------------------------------------------------------------------------------
L.live.disable()
assert not c.Enabled and not ld.Rhino.RhinoDoc.BeforeTransformObjects.fns and not ld.Rhino.Commands.Command.UndoRedo.fns[1:]
print("test_direct_walls: OK")
