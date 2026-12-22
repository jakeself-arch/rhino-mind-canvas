"""Where a dragged wall goes: python tests/offline/test_pushing.py"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
from mindcanvas import pushing, runs

near = lambda a, b, t=1e-6: abs(a - b) < t
W = lambda i, *pts, **k: runs.Wall(i, pts, -2.5, 2.5, **k)


def same(a, b):
    return len(a) == len(b) and all(near(p[0], q[0]) and near(p[1], q[1]) for p, q in zip(a, b))


# a room of four separate walls with a partition ending on two of them
s, e, n, w = W("s", (0, 0), (240, 0)), W("e", (240, 0), (240, 120)), W("n", (240, 120), (0, 120)), W("w", (0, 120), (0, 0))
p = W("p", (100, 0), (100, 120))
room = [s, e, n, w, p]
assert pushing.touching(room, p) and isinstance(pushing.grab(room, p, 0), pushing.Push)
g = pushing.grab(room, p, 0)
q = g.at(-10.3)
assert same(q.move.pts["p"], [(90, 0), (90, 120)]) or near(q.move.pts["p"][0][0] % 1, 0), q.move.pts
# whole inches of clear distance from the nearer wall
right = 240 - q.move.pts["p"][0][0] - 5
left = q.move.pts["p"][0][0] - 5
assert near(min(right, left) % 1, 0) or near(min(right, left) % 1, 1), (left, right)
assert "|" in q.text
assert g.at(0.2).move is None, "back where it was"
f = g.at(-10.3, fine=True)
assert near((f.move.pts["p"][0][0] * 8) % 1, 0)

# an outside wall takes the walls joined to it along: corners stay closed
q = pushing.grab(room, n, 0).at(-24)                 # n runs right to left, so its left is down
assert same(q.move.pts["n"], [(240, 144), (0, 144)]) and same(q.move.pts["e"], [(240, 0), (240, 144)])
assert same(q.move.pts["w"], [(0, 144), (0, 0)]) and same(q.move.pts["p"], [(100, 0), (100, 144)])
q = pushing.grab(room, n, 0).at(119)
assert q.move is None and q.blocked, "no wall gets shorter than it can be"

# faces line up with a wall further on
far = W("far", (300, 90), (400, 90))
near_ = W("near", (0, 60), (200, 60))
q = pushing.Push([far, near_], near_, 0).at(28.5)
assert same(q.move.pts["near"], [(0, 90), (200, 90)]) and "in line" in q.text
assert not same(pushing.Push([far, near_], near_, 0).at(28.5, fine=True).move.pts["near"], [(0, 90), (200, 90)])

# a wall with corners: the piece that was pressed moves, the ones beside it stretch
c = W("c", (0, 0), (100, 0), (100, 100), (0, 100), (0, 0))
q = pushing.grab([c], c, 1).at(-20.2)
assert same(q.move.pts["c"], [(0, 0), (120, 0), (120, 100), (0, 100), (0, 0)]), q.move.pts

# a wall on its own goes anywhere, and its ends catch other walls
lone = W("lone", (30, 40), (90, 40))
g = pushing.grab([s, lone], lone, 0)
assert isinstance(g, pushing.Free)
q = g.at((10.2, 7.7))
assert same(q.move.pts["lone"], [(40, 48), (100, 48)]) and q.move.carried == set(["lone"]) and q.text == "Moved 10\", 8\"", q.text
q = g.at((148, -38))
assert same(q.move.pts["lone"], [(180, 0), (240, 0)]) and "corner" in q.text, q.move.pts
v = W("v", (200, -50), (200, 90))
q = pushing.grab([v, lone], lone, 0).at((108, 3))
assert same(q.move.pts["lone"], [(140, 43), (200, 43)]) and "on the wall" in q.text
assert not isinstance(pushing.grab([s, lone], lone, 0, [(("lone", 0), ("s", 0))]), pushing.Free), "a locked wall moves sideways"

# a corner
k = pushing.Corner(room, e, 1)                      # the end of e, where n starts
q = k.at((240.8, 150.3))
assert same(q.move.pts["e"], [(240, 0), (240, 150)]) and same(q.move.pts["n"], [(240, 150), (0, 120)]), (q.move.pts, q.text)
assert same(q.move.pts["p"], [(100, 0), (100, 132.5)]), "the wall that ends on the turned one follows its line"
assert q.move.pivot == {"e": 1, "n": 0, "p": 1}
q = pushing.Corner([c], c, 2).at((131, 101))
assert same(q.move.pts["c"], [(0, 0), (100, 0), (131, 100), (0, 100), (0, 0)])
q = pushing.Corner([c], c, 0).at((-31, 2))
assert same(q.move.pts["c"], [(-31, 0), (100, 0), (100, 100), (0, 100), (-31, 0)]), q.move.pts
assert pushing.Corner([c], c, 0).at((99, 1)).blocked
free = W("free", (0, 40), (150, 40))
q = pushing.Corner([v, free], free, 1).at((198, 42))
assert same(q.move.pts["free"], [(0, 40), (200, 40)]) and "on the wall" in q.text, "on that wall and still square"
q = pushing.Corner([v, free], free, 1).at((201, 88))
assert same(q.move.pts["free"], [(0, 40), (200, 90)]) and "corner" in q.text

# windows keep their distance to the end that stays
R = pushing.restation
assert R([(0, 0), (100, 0)], [(0, 0), (0, 120)], 30, 1) == (30, 0, 120)
assert R([(0, 0), (100, 0)], [(-20, 0), (100, 0)], 30, 0) == (50, 0, 120)
assert R([(0, 0), (100, 0), (100, 80)], [(0, 0), (100, 0), (100, 60)], 130, 2) == (130, 1, 60)
assert R([(0, 0), (100, 0), (100, 80)], [(0, 0), (110, 0), (100, 80)], 50, 1)[0] == 50
assert near(R([(0, 0), (100, 0), (100, 80)], [(0, 0), (110, 0), (110, 80)], 170, 1)[0], 180)
assert near(R(c.pts, [(-20, 0), (100, 0), (100, 100), (0, 100), (-20, 0)], 30, 0)[0], 50)
assert near(R(c.pts, [(-20, 0), (100, 0), (100, 100), (0, 100), (-20, 0)], 30, 4)[0], 50)

# fast enough to follow the mouse in a big model
big = []
for y in range(10):
    for x in range(10):
        big.append(W("h{}.{}".format(x, y), (x * 120, y * 120), (x * 120 + 120, y * 120)))
        big.append(W("v{}.{}".format(x, y), (x * 120, y * 120), (x * 120, y * 120 + 120)))
g = pushing.grab(big, big[112], 0)
t = time.time()
for i in range(10):
    g.at(10.3 + i)
ms = 100.0 * (time.time() - t)
t = time.time()
g = pushing.grab(big, big[112], 0)
print("test_pushing: OK ({} walls: {:.1f} ms a move, {:.1f} ms to grab)".format(len(big), ms, 1000 * (time.time() - t)))
assert ms < 60
