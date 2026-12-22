"""Where a click belongs (mindcanvas/snaps.py). Plain Python 3: python tests/offline/test_snaps.py"""
import math
import os
import random
import sys
import time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from mindcanvas import runs, snaps

X, Y = (1.0, 0.0), (0.0, 1.0)


def look(ix, at, ppi=2.0, **k):
    """The Snap for a mouse at `at`, at ppi pixels per inch and 12 pixels of reach."""
    px = lambda p: runs.length(runs.sub(p, at)) * ppi
    return snaps.solve(ix, snaps.View(at, px, 12 / ppi * 1.2, 12.0), **k)


def is_(s, kind, p):
    assert s is not None and s.kind == kind and abs(s.p[0] - p[0]) < 1e-6 and abs(s.p[1] - p[1]) < 1e-6, (s, kind, p)
    return s


# one wall 10' long, its body from 3" right to 4" left of the line
w = runs.Wall("a", [(0, 0), (120, 0)], -3, 4)
ix = snaps.Index([w])
is_(look(ix, (121, 5)), "end", (120, 4))
is_(look(ix, (119, -4)), "end", (120, -3))
is_(look(ix, (121, 0.4)), "end", (120, 0))
f = is_(look(ix, (60, 5)), "face", (60, 4))
assert f.label == "Wall face" and not f.sharp and look(ix, (60, 0.2)).label == "Wall line"
assert look(ix, (60, 30)) is None
is_(look(ix, (61, 5), middles=True), "mid", (60, 4))
assert look(ix, (121, 5), walls=False) is None, "Osnap off: no walls"
assert ix.inside((60, 5)) and not ix.inside((60, 20))

# a bend: both faces are mitered, and so are their corners
bend = snaps.Index([runs.Wall("b", [(0, 0), (120, 0), (120, 120)], -3, 4)])
is_(look(bend, (124, -4)), "corner", (123, -3))
is_(look(bend, (115, 5)), "corner", (116, 4))

# two walls that meet: the corner of their faces belongs to neither of them
two = snaps.Index([w, runs.Wall("c", [(120, 0), (120, 120)], -3, 4)])
is_(look(two, (124, -4)), "corner", (123, -3))
# a partition that ends on a face
tee = snaps.Index([w, runs.Wall("p", [(60, 4), (60, 100)], -2, 2)])
is_(look(tee, (63, 5)), "end", (62, 4))

# points picked before
is_(look(ix, (201, 99), picked=[((200, 100), "Start")]), "picked", (200, 100))
s = is_(look(ix, (300, 101), tracks=[snaps.Track((200, 100), (X, Y))]), "track", (300, 100))
assert s.guides == [((200, 100), (300, 100))] and s.label == "In line"
s = is_(look(ix, (301, 51), tracks=[snaps.Track((200, 50), (X, Y)), snaps.Track((300, 400), (X, Y))]), "cross", (300, 50))
assert len(s.guides) == 2
assert look(ix, (203, 101), tracks=[snaps.Track((200, 100), (X, Y))]) is None, "too close to it to be in line with it"
s = is_(look(ix, (41, 5), tracks=[snaps.Track((40, 90), (X, Y))], base=(40, 90)), "cross", (40, 4))
assert s.label == "Wall face, in line"
# many points in a row are one line, from the nearest of them
row = [snaps.Track((x, 100), (X, Y)) for x in range(0, 200, 10)] + [snaps.Track((300, 400), (X, Y))]
s = is_(look(ix, (301, 101), tracks=row), "cross", (300, 100))
assert ((190, 100), (300, 100)) in s.guides

# Ortho or Tab: the piece never leaves its direction, and stops at a face or level with a corner
is_(look(ix, (60, 5), base=(60, 90), along=Y), "cross", (60, 4))
s = is_(look(snaps.Index([runs.Wall("d", [(68, 50), (68, 80)], -3, 4)]), (62, 49), base=(62, 0), along=Y), "cross", (62, 50))
assert s.p[0] == 62
is_(look(ix, (119, 0), base=(-90, 0), along=X), "corner", (120, 0))
assert look(ix, (300, 60), base=(60, 60), along=X) is None

# square onto a wall at an angle
a = math.sqrt(0.5)
slant = snaps.Index([runs.Wall("e", [(0, 0), (100, 100)], -3, 3)])
foot = (50 + 3 * a, 50 - 3 * a)
is_(look(slant, (foot[0] + 1, foot[1] + 1), base=(foot[0] + 40, foot[1] - 40), square=True), "square", foot)

# a typed length keeps its length
s = look(ix, (300, 162), tracks=[snaps.Track((200, 160), (X, Y))], base=(200, 160), held=100.0)
assert s.p == (300, 160) and abs(runs.length(runs.sub(s.p, (200, 160))) - 100) < 1e-9
assert look(ix, (280, 220), tracks=[snaps.Track((200, 160), (X, Y))], base=(200, 160), held=100.0) is None

# a curved wall counts with its ends only; a wall without length doesn't stop the others
curve = [(100 * math.cos(t), 100 * math.sin(t)) for t in [i * math.pi / 32 for i in range(17)]]
c = snaps.Index([runs.Wall("r", curve, -3, 4, curved=True), runs.Wall("z", [(5, 5), (5, 5)], -3, 4), w])
assert look(c, (100, 1)).kind == "end" and look(c, curve[8]) is None and c.walls == 3

# the start of a piece is no place to end it
assert look(ix, (119.5, 0.2), base=(120, 0)) is None or look(ix, (119.5, 0.2), base=(120, 0)).p != (120, 0)

# every snap is within reach, wherever the mouse is; and a big model stays quick
rnd = random.Random(1)
many = []
for i in range(500):
    x, y, d = rnd.uniform(0, 3000), rnd.uniform(0, 3000), rnd.choice((X, Y, (a, a)))
    many.append(runs.Wall(i, [(x, y), (x + 150 * d[0], y + 150 * d[1])], -3, 4))
t = time.time()
big = snaps.Index(many)
made = time.time() - t
t = time.time()
for ppi in (0.02, 0.2, 2.0, 20.0):
    for _ in range(100):
        at = (rnd.uniform(0, 3000), rnd.uniform(0, 3000))
        tr = [snaps.Track((rnd.uniform(0, 3000), rnd.uniform(0, 3000)), (X, Y)) for _ in range(12)]
        s = look(big, at, ppi, tracks=tr, base=(1500, 1500), middles=True, square=True)
        assert s is None or runs.length(runs.sub(s.p, at)) * ppi <= 12.0 + 1e-6
each = (time.time() - t) / 400
# the cells leave nothing out: the same answer as looking at every wall
for _ in range(300):
    w1 = rnd.choice(many)
    at = (w1.pts[0][0] + rnd.uniform(-9, 9), w1.pts[0][1] + rnd.uniform(-9, 9))
    near = [w for w in many if any(runs.length(runs.sub(p, at)) < 400 for p in w.pts)]
    x, y = look(big, at), look(snaps.Index(near), at)
    assert (x is None) == (y is None) and (x is None or abs(x.px - y.px) < 1e-6), (x, y)
assert made < 2.0 and each < 0.01, (made, each)
print("test_snaps: OK (500 walls read in {:.0f} ms, {:.2f} ms a mouse move)".format(made * 1000, each * 1000))
