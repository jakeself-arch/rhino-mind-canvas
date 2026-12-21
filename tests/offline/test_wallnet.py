"""Typed distances, locks, windows and Split written to a (stand-in) model (mindcanvas/wallnet.py).
Plain Python 3: python tests/offline/test_wallnet.py"""
import json

import fakedoc as fd

doc, engine, library, meta = fd.install()
from mindcanvas import runs, safe, selection, wallnet as wn
from mindcanvas.openings import core

W = "Ext - 2x6 Wood, Fiber Cement"
P = "Int - 2x4 Wood Partition"
lib = library.get()
near = lambda a, b, tol=1e-3: abs(a - b) < tol


def raises(fn, word="", exc=(runs.Refused, safe.EditFailed)):
    try:
        fn()
    except exc as ex:
        assert word.lower() in str(ex).lower(), str(ex)
        return
    raise AssertionError("nothing was refused")


def fresh(o):
    return doc.Objects.FindId(o.Id)


def xs(o):
    return [(round(p.X, 4), round(p.Y, 4)) for p in fresh(o).Geometry.TryGetPolyline()[1]]


# a 20' x 14' box drawn clockwise on the interior face, a partition at x = 10' (4 1/2" thick, on center)
a = fd.wall(doc, engine, W, (0, 0), (0, 14))
b = fd.wall(doc, engine, W, (0, 14), (20, 14))
c = fd.wall(doc, engine, W, (20, 14), (20, 0))
d = fd.wall(doc, engine, W, (20, 0), (0, 0))
p = fd.wall(doc, engine, P, (10, 0), (10, 14))
net = wn.net(doc, lib)
assert len(net) == 5 and all(not w.fixed for w in net)
wa = wn.find(net, a.Id)
assert near(wa.lo, 0) and wa.hi > 7                                # drawn on the inside face, body to the left
dims = runs.neighbors(net, wn.find(net, p.Id).run(0))
assert [round(x.value, 3) for x in dims] == [117.75, 117.75]       # 10' less half the partition, face to face
assert all(near(x.value, 120) or near(x.value, 120 + wa.hi / 2) for x in runs.neighbors(net, wn.find(net, p.Id).run(0), "centers"))

# a flipped and a closed counter-clockwise wall have their body on the other side
f = fd.wall(doc, engine, W, (100, 0), (100, 14), flip=True)
wf = wn.find(wn.net(doc, lib), f.Id)
assert near(wf.hi, 0) and wf.lo < -7
q = fd.wall(doc, engine, W, (200, 0), (220, 0), (220, 14), (200, 14), (200, 0))
wq = wn.find(wn.net(doc, lib), q.Id)
assert near(wq.hi, 0) and wq.lo < -7 and wq.closed

# a window in the north wall, 5' along it, and a door in the partition
win = doc.Objects.add(fd.curve((4, 14), (6, 14)))
core.write(doc, win, "Window - Fixed", {"width": 24, "height": 48, "sill": 36, "station": 60.0}, b.Id)
door = doc.Objects.add(fd.curve((10, 4), (10, 7)))
core.write(doc, door, "Door - Wood Flush", {"width": 36, "height": 84, "sill": 0, "station": 66.0}, p.Id)
engine.build(doc, b.Id, lib)

# type a distance: the partition moves, one undo step, its door rides along, the window stays
n = len(doc.records)
walls = wn.net(doc, lib)
left = [x for x in runs.neighbors(walls, wn.find(walls, p.Id).run(0)) if x.other[0] == str(a.Id)][0]
rs = wn.apply(doc, lib, runs.set_dim(walls, left, 96))
assert len(doc.records) == n + 1 and doc.open is None and rs
assert near(xs(p)[0][0], (96 + 2.25) / 12) and near(xs(p)[1][0], (96 + 2.25) / 12)
assert meta.params(fresh(door))["station"] == 66.0 and meta.params(fresh(win))["station"] == 60.0
walls = wn.net(doc, lib)
assert near([x for x in runs.neighbors(walls, wn.find(walls, p.Id).run(0)) if x.other[0] == str(a.Id)][0].value, 96)

# move the west wall out by 2': its corners follow and the window keeps its place in plan
west = [x for x in runs.neighbors(walls, wn.find(walls, a.Id).run(0))][0]
wn.apply(doc, lib, runs.set_dim(walls, west, west.value + 24))
assert near(xs(a)[0][0], -2) and near(xs(b)[0][0], -2) and near(xs(d)[1][0], -2)
assert near(meta.params(fresh(win))["station"], 84)                 # the wall now starts 2' further west

# a move that would squeeze the window out is refused and nothing changes
walls = wn.net(doc, lib)
before = dict((str(o.Id), xs(o)) for o in (a, b, c, d, p))
raises(lambda: wn.apply(doc, lib, runs.move(walls, (str(a.Id), 0), -80)), "no longer fit")
# a rebuild that fails puts every line, window and part back
fd.FAIL.add(str(b.Id))
raises(lambda: wn.apply(doc, lib, runs.move(walls, (str(a.Id), 0), 12)), "Nothing changed")
fd.FAIL.clear()
assert dict((str(o.Id), xs(o)) for o in (a, b, c, d, p)) == before and near(meta.params(fresh(win))["station"], 84)
assert len(fd.parts(doc, meta, b)) == 6 and doc.open is None

# type where the window sits
walls = wn.net(doc, lib)
run, s, half, before_ = wn.opening_run(doc, lib, fresh(win), walls)
od = runs.opening_dims(walls, run, s, half)
st = wn.slide_opening(doc, lib, fresh(win), od[0], od[0].value + 12)
assert near(st, 96)
raises(lambda: wn.slide_opening(doc, lib, fresh(win), od[0], 900), "left on the other side")
raises(lambda: wn.slide_opening(doc, lib, fresh(win), od[0], -1), "negative")

# locks: both walls agree, a typed move carries the locked wall along
walls = wn.net(doc, lib)
lid = wn.lock(doc, walls, (str(p.Id), 0), (str(c.Id), 0))
ls = wn.locks(doc)
assert len(ls) == 1 and wn.lock_between(doc, (str(c.Id), 0), (str(p.Id), 0)) == lid
walls = wn.net(doc, lib)
room = [x for x in runs.neighbors(walls, wn.find(walls, p.Id).run(0)) if x.other[0] == str(c.Id)][0].value
left = [x for x in runs.neighbors(walls, wn.find(walls, p.Id).run(0)) if x.other[0] == str(a.Id)][0]
wn.apply(doc, lib, runs.set_dim(walls, left, left.value + 6, wn.pairs(ls)))
walls = wn.net(doc, lib)
assert near([x for x in runs.neighbors(walls, wn.find(walls, p.Id).run(0)) if x.other[0] == str(c.Id)][0].value, room)
assert near(xs(c)[0][0], 20.5)

# the gumball moved the partition: the locked wall follows, and nothing else
x0 = xs(c)[0][0]
g = [(x + 1, y) for x, y in xs(p)]
doc.Objects.Replace(p.Id, fd.curve(*g))
selection.touch_model()
rs, notes = wn.hold(doc, lib, [p.Id])
assert near(xs(c)[0][0], x0 + 1) and not notes and rs and near(xs(a)[0][0], -2)
assert wn.hold(doc, lib, [p.Id]) == ([], [])

# a copied wall's lock holds nothing; a freed one neither
copy = doc.Objects.add(fd.curve((40, 0), (40, 14)), fresh(p).Attributes.Duplicate())
assert wn.locks_of(doc, copy) == {} and len(wn.locks(doc)) == 1
wn.unlock(doc, lid, p.Id, c.Id)
assert wn.locks(doc) == [] and not fresh(p).Attributes.GetUserString(wn.LOCKS)
raises(lambda: wn.lock(doc, wn.net(doc, lib), (str(a.Id), 0), (str(b.Id), 0)), "parallel")
doc.Objects.Delete(copy, True)

# split the north wall right of the window
L = 12 * (xs(b)[1][0] - xs(b)[0][0])
i1, i2 = wn.split(doc, lib, fresh(b), 150.0)
assert near(xs(b)[1][0], -2 + 12.5) and near(doc.Objects.FindId(i2).Geometry.PointAtStart.X, 10.5)
assert str(core.host_of(doc, fresh(win)).Id) == str(b.Id)
assert meta.get(doc.Objects.FindId(i2), meta.ASSEMBLY) == W and fd.parts(doc, meta, doc.Objects.FindId(i2))
raises(lambda: wn.split(doc, lib, fresh(b), 84.0), "in the way")
raises(lambda: wn.split(doc, lib, fresh(b), 2.0), "ends")
raises(lambda: wn.split(doc, lib, fresh(q), 50.0), "closed")
i1, i3 = wn.split(doc, lib, fresh(b), 40.0)
assert str(core.host_of(doc, fresh(win)).Id) == str(i3) and near(meta.params(fresh(win))["station"], 44)
print("test_wallnet: OK")
