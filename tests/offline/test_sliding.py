"""Where a window stops while it is dragged along its wall (mindcanvas/sliding.py). Plain Python 3:
python tests/offline/test_sliding.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
from mindcanvas import runs, sliding

near = lambda a, b: abs(a - b) < 1e-6
# 20' of wall drawn on its middle, a 4" partition ending on it at 10' (faces at 118 and 122), 6" thick itself
a = runs.Wall("a", [(0, 0), (240, 0)], -3, 3)
p = runs.Wall("p", [(120, 0), (120, 100)], -2, 2)
walls = [a, p]
T = sliding.Track(walls, a)
s = T.at(40, 18.5)
assert near(s.before, 22.0) and near(s.station, 40.5), "whole inches from the nearer side: {}".format(s.before)
assert near(s.before + s.after + 37, 118) and not s.middle and not s.blocked
assert near(T.at(40.3, 18.5, fine=True).before * 8 % 1, 0)
s = T.at(60, 18.5)
assert s.middle and near(s.before, s.after) and "middle" in s.text()
assert not T.at(60, 18.5, fine=True).middle
assert near(T.at(-50, 18.5).before, 0) and near(T.at(-50, 18.5).station, 18.5), "it stops at the wall's end"
assert near(T.at(110, 18.5).after, 0), "and at the partition"
s = T.at(130, 18.5)
assert near(s.before, 0) and near(s.station, 140.5), "past the partition it goes on, on the other side"
assert near(T.at(900, 18.5).after, 0)
# another window: it stops beside it, 3" between the rough openings, and jumps past it when the mouse is past it
T = sliding.Track(walls, a, [(60, 12.5, 35, 85)])
assert near(T.at(50, 12.5, 35, 85).station, 60 - 28) and near(T.at(61, 12.5, 35, 85).station, 88)
assert T.at(50, 12.5, 90, 100).station > 49, "a window high above it is not in the way"
assert T.at(60, 45, 35, 85).blocked, "no room on either side"
assert sliding.Track(walls, a).at(60, 70).blocked
# two walls in one line with a corner: the station goes on around it
b = runs.Wall("b", [(0, 0), (120, 0), (120, 120)], -3, 3)
T = sliding.Track([b], b)
assert T.at(100, 12).station < 120 < T.at(170, 12).station
s = T.at(180, 12)
assert s.middle or near(s.station, 180)
# a curved wall only has a length
c = runs.Wall("c", [(0, 0), (60, 20), (120, 0)], -3, 3, curved=True)
T = sliding.Track([c], c, length=130.0)
assert near(T.at(5, 12).station, 12) and near(T.at(400, 12).station, 118) and T.at(60, 12).before is None
print("test_sliding: OK")
