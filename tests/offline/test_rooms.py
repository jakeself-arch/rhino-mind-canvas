"""Rooms and building outlines from wall lines (mindcanvas/rooms.py).
Plain Python 3: python tests/offline/test_rooms.py"""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from mindcanvas import rooms, runs


def wall(id_, pts, lo, hi, core=None, z0=0.0, z1=108.0):
    w = runs.Wall(id_, pts, lo, hi, z0, z1)
    w.core = core or (lo, hi)
    return w


def corners(pts):
    return sorted((round(x, 2), round(y, 2)) for x, y in pts)


# a 20' x 14' box drawn clockwise on the inside face (framing 0..5.5 to the left, siding outside of it) and a
# partition on center at x = 120 that stops at the inside faces
E = lambda i, a, b: wall(i, [a, b], 0.0, 7.0, (0.0, 5.5))
box = [E("w", (0, 0), (0, 168)), E("n", (0, 168), (240, 168)), E("e", (240, 168), (240, 0)), E("s", (240, 0), (0, 0))]
part = wall("p", [(120, 0), (120, 168)], -2.25, 2.25, (-1.75, 1.75))
plan = rooms.Plan(box + [part])
assert len(plan.rooms) == 2 and len(plan.outlines) == 1
room = plan.at((60, 60))
assert corners(room.pts) == [(0, 0), (0, 168), (120, 0), (120, 168)]
assert corners(room.boundary()) == [(-5.5, -5.5), (-5.5, 173.5), (120, -5.5), (120, 173.5)]      # framing outside, partition middle
whole = plan.at((60, 60), whole=True)
assert corners(whole.boundary()) == [(-5.5, -5.5), (-5.5, 173.5), (245.5, -5.5), (245.5, 173.5)]  # the partition leaves no kink
assert plan.at((500, 60)) is None and plan.at((-3, 60)) is None
assert room.levels() == (0.0, 108.0) and len(whole.walls) == 4
assert rooms.area(room.boundary()) > 0

# counterclockwise and flipped walls: the framing is on the other side of the line
back = [wall(w.id, w.pts[::-1], -7.0, 0.0, (-5.5, 0.0)) for w in box]
assert corners(rooms.Plan(back).at((60, 60)).boundary()) == corners(rooms.Plan(box).at((60, 60)).boundary())

# one closed wall
one = wall("c", [(0, 0), (0, 100), (200, 100), (200, 0), (0, 0)], -2.0, 4.0, (-2.0, 3.5))
assert corners(rooms.Plan([one]).at((10, 10)).boundary()) == [(-3.5, -3.5), (-3.5, 103.5), (203.5, -3.5), (203.5, 103.5)]

# walls that stop at each other's faces instead of meeting on a line, an end in the open, and an L shape
loose = [wall("a", [(0, 3), (0, 97)], -3, 3), wall("b", [(-3, 100), (203, 100)], -3, 3), wall("c", [(200, 97), (200, 3)], -3, 3),
         wall("d", [(203, 0), (-3, 0)], -3, 3), wall("x", [(100, 0), (100, 50)], -3, 3)]
pl = rooms.Plan(loose)
assert len(pl.rooms) == 1 and corners(pl.rooms[0].boundary()) == [(-3, -3), (-3, 103), (203, -3), (203, 103)]
ell = wall("l", [(0, 0), (0, 300), (100, 300), (100, 100), (300, 100), (300, 0), (0, 0)], 0, 6)
assert len(rooms.Plan([ell]).at((50, 250)).boundary()) == 6
assert rooms.Plan([ell]).at((200, 200), whole=True) is None

# a thicker wall on the same line makes a square step
step = [wall("a", [(0, 0), (0, 100)], 0, 6), wall("b", [(0, 100), (100, 100)], 0, 6), wall("b2", [(100, 100), (200, 100)], 0, 10),
        wall("c", [(200, 100), (200, 0)], 0, 6), wall("d", [(200, 0), (0, 0)], 0, 6)]
assert corners(rooms.Plan(step).at((50, 50)).boundary()) == [(-6, -6), (-6, 106), (100, 106), (100, 110), (206, -6), (206, 110)]

# not a wall in sight, one line, crossing lines
assert rooms.Plan([]).at((0, 0)) is None
assert rooms.Plan([wall("a", [(0, 0), (10, 0)], 0, 1)]).rooms == []

# stories: the level nearest to the construction plane first
up = [wall("u", w.pts, w.lo, w.hi, z0=120, z1=228) for w in box]
assert [g[0].z0 for g in rooms.stories(box + up, 118)] == [120, 0]
assert [len(g) for g in rooms.stories(box + up, 0)] == [4, 4]

# a grid of rooms: every room is found, quickly
n = 10
grid = [wall("v%d" % i, [(i * 120, 0), (i * 120, n * 120)], -2, 2) for i in range(n + 1)]
grid += [wall("h%d" % i, [(0, i * 120), (n * 120, i * 120)], -2, 2) for i in range(n + 1)]
random.Random(3).shuffle(grid)
t = time.time()
pl = rooms.Plan(grid)
assert len(pl.rooms) == n * n and len(pl.outlines) == 1
assert time.time() - t < 1.0
print("rooms: ok")
