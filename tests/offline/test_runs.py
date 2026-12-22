"""Offline test of the temporary dimensions' geometry (mindcanvas/runs.py), the typed distances
(units.parse_typed) and the timing log. Plain Python 3: python tests/offline/test_runs.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
from mindcanvas import runs, timing, units
from mindcanvas.runs import Wall


def near(a, b, tol=1e-6):
    return abs(a - b) < tol


def pts_near(p, q):
    return len(p) == len(q) and all(near(a[0], b[0]) and near(a[1], b[1]) for a, b in zip(p, q))


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except runs.Refused as ex:
        return str(ex)
    raise AssertionError("should have been refused")


# -- typed distances ----------------------------------------------------------------------------------
for text, want in [("12' 6\"", 150), ("12'6", 150), ("12'-6\"", 150), ("12 6", 150), ("150\"", 150), ("12.5'", 150),
                   ("12", 144), ("12'", 144), ("12' 6 1/2\"", 150.5), ("12'-6-1/2", 150.5), ("12 6 1/2", 150.5),
                   ("1/2\"", .5), ("5-1/2\"", 5.5), ("5 1/2 in", 5.5), ("0' 1/4\"", .25), ("12\u2032 6\u2033", 150), ("12\u2019 6\u201d", 150),
                   ("12' 6''", 150), ("12' 6\u00bd\"", 150.5), ("3 ft 2 in", 38), ("300mm", 300 / 25.4), ("2.5 m", 2500 / 25.4),
                   ("  12'  6\"  ", 150), ("0", 0), (".5'", 6)]:
    assert near(units.parse_typed(text), want), (text, units.parse_typed(text), want)
for bad in ["", None, " ", "abc", "-5", "12' -", "12 5/8", "12'6'", "1e9", "nan", "inf", "12' 6\" 3", "1/0\"", "999999999", "12,6",
            "=2+2", "12'6\"; rm", "'", "\""]:
    try:
        got = units.parse_typed(bad)
    except ValueError as ex:
        assert "Try a distance" in str(ex), (bad, ex)
    else:
        raise AssertionError("{!r} read as {}".format(bad, got))
assert units.parse_length("12") == 12.0                     # library files still read bare numbers as inches

# -- the mockup's plan: two rooms, 30' x 20', partition at 14' ----------------------------------------------
EXT, INT = 8.0, 4.5


def plan():
    """Exterior walls drawn on their centers, clockwise; the partition from the north to the south wall."""
    h = EXT / 2
    return [Wall("N", [(0, 240), (360, 240)], -h, h), Wall("E", [(360, 240), (360, 0)], -h, h),
            Wall("S", [(360, 0), (0, 0)], -h, h), Wall("W", [(0, 0), (0, 240)], -h, h),
            Wall("P", [(168, 240), (168, 0)], -INT / 2, INT / 2)]


def by(ws):
    return dict((w.id, w) for w in ws)


ws = plan()
p = by(ws)["P"].run(0)
dims = runs.neighbors(ws, p)
assert len(dims) == 2
d = dict((x.other[0], x) for x in dims)
assert near(d["W"].value, 168 - 4 - 2.25) and near(d["E"].value, 192 - 4 - 2.25)
c = dict((x.other[0], x) for x in runs.neighbors(ws, p, "centers"))
assert near(c["W"].value, 168) and near(c["E"].value, 192)
assert [x.other[0] for x in runs.neighbors(ws, by(ws)["W"].run(0))] == ["P"]      # the nearest one only

# type a new distance: the partition slides, its ends stay on the walls
mv = runs.set_dim(ws, d["W"], 120.0)
assert set(mv.pts) == {"P"}
x = 120 + 4 + 2.25
assert pts_near(mv.pts["P"], [(x, 240), (x, 0)]), mv.pts
mv = runs.set_dim(ws, d["E"], 120.0)
assert near(mv.pts["P"][0][0], 360 - 4 - 120 - 2.25)

# move the east wall: north and south stretch, the partition stays
e = runs.neighbors(ws, by(ws)["E"].run(0))[0]
mv = runs.set_dim(ws, e, e.value + 24)
assert set(mv.pts) == {"E", "N", "S"}
assert pts_near(mv.pts["E"], [(384, 240), (384, 0)]) and pts_near(mv.pts["N"], [(0, 240), (384, 240)])
assert pts_near(mv.pts["S"], [(384, 0), (0, 0)])
# move the north wall: the partition's T end follows too
n = runs.neighbors(ws, by(ws)["N"].run(0))[0]
mv = runs.set_dim(ws, n, n.value - 12)
assert set(mv.pts) == {"N", "E", "W", "P"} and pts_near(mv.pts["P"], [(168, 228), (168, 0)])

# a locked room: the partition carries the east wall along
lock = [(("P", 0), ("E", 0))]
mv = runs.set_dim(ws, d["W"], d["W"].value + 12, lock)
assert set(mv.pts) == {"P", "E", "N", "S"} and near(mv.pts["E"][0][0], 372) and near(mv.pts["P"][0][0], 180)
# opposite drawing directions flip the sign, not the distance
ws2 = plan()
ws2[4] = Wall("P", [(168, 0), (168, 240)], -INT / 2, INT / 2)
d2 = dict((x.other[0], x) for x in runs.neighbors(ws2, ws2[4].run(0)))
mv = runs.set_dim(ws2, d2["W"], d2["W"].value + 12, lock)
assert near(mv.pts["E"][0][0], 372) and near(mv.pts["P"][0][0], 180)
# both sides of the edited distance locked together: refused, nothing half done
assert "Free a lock" in refused(runs.set_dim, ws, d["W"], 100, [(("P", 0), ("W", 0))])
# a loop of locks that agrees is fine
mv = runs.set_dim(ws, d["W"], d["W"].value + 12, [(("P", 0), ("E", 0)), (("E", 0), ("P", 0))])
assert near(mv.pts["E"][0][0], 372)

# refusals: too small, negative, a wall mass
assert "shorter" in refused(runs.move, ws, ("E", 0), -400)
assert "shorter" in refused(runs.move, ws, ("N", 0), -300)
refused(runs.set_dim, ws, d["W"], -1)
assert "through the next" in refused(runs.set_dim, ws, d["W"], 400)
assert near(runs.set_dim(ws, d["W"], 400, lock).pts["P"][0][0], 406.25)      # locked to it: it moves along
fx = plan()
fx[4].fixed = "a wall mass drives it."
assert "wall mass" in refused(runs.move, fx, ("P", 0), 5)
mv = runs.move(fx, ("N", 0), 12)                   # a fixed wall ending on it is reported, the rest moves
assert "P" not in mv.pts and mv.notes
assert "no longer" in refused(runs.move, ws, ("gone", 0), 5)

# off-center drivers (exterior-face line, like the brick walls): faces still measured face to face
wf = plan()
wf[3] = Wall("W", [(-4, 0), (-4, 240)], -8, 0)      # the line on the exterior (left) face, the body to its right
dd = dict((x.other[0], x) for x in runs.neighbors(wf, wf[4].run(0)))
assert near(dd["W"].value, 168 - 4 - 2.25), dd["W"].value

# one closed rectangle as a single wall: a segment moves, its corners slide, opposite side measured
R = Wall("R", [(0, 0), (0, 240), (360, 240), (360, 0), (0, 0)], -4, 4)
T = Wall("T", [(100, 240), (100, 0)], -2, 2)
assert R.closed
dr = runs.neighbors([R, T], R.run(1))
assert len(dr) == 1 and near(dr[0].value, 240 - 8) and dr[0].other == ("R", 3)
mv = runs.set_dim([R, T], dr[0], 240 - 8 + 12)
assert pts_near(mv.pts["R"], [(0, 0), (0, 252), (360, 252), (360, 0), (0, 0)]) and near(mv.pts["T"][0][1], 252)
mv = runs.move([R, T], ("R", 0), 10)                # the first segment: the seam stays closed
assert pts_near(mv.pts["R"], [(-10, 0), (-10, 240), (360, 240), (360, 0), (-10, 0)]), mv.pts["R"]
mv = runs.move([R, T], ("R", 3), 10)                # the last one too
assert pts_near(mv.pts["R"], [(0, -10), (0, 240), (360, 240), (360, -10), (0, -10)]), mv.pts["R"]
# straight-on segments cannot part
Z = Wall("Z", [(0, 0), (100, 0), (200, 0)], -2, 2)
assert "straight on" in refused(runs.move, [Z], ("Z", 0), 5)

# a slanted wall ending on a moved one slides along its own line
K = [Wall("H", [(0, 0), (200, 0)], -2, 2), Wall("D", [(100, 0), (200, 100)], -2, 2)]
mv = runs.move(K, ("H", 0), 10)
assert pts_near(mv.pts["D"], [(110, 10), (200, 100)])
# and a wall whose end sits on a slanted one keeps its end on that line
K = [Wall("D", [(0, 0), (100, 100)], -2, 2), Wall("H", [(50, 50), (300, 50)], -2, 2)]
mv = runs.move(K, ("H", 0), 10)
assert pts_near(mv.pts["H"], [(60, 60), (300, 60)]), mv.pts

# stories do not see each other
up = plan() + [Wall("U", [(80, 240), (80, 0)], -2, 2, 120, 240)]
assert all(x.other[0] != "U" for x in runs.neighbors(up, up[4].run(0)))

# typed length: a free end moves; a cornered wall moves the wall at its far end
F = [Wall("F", [(0, 0), (100, 0)], -2, 2)]
assert pts_near(runs.set_length(F, "F", 150).pts["F"], [(0, 0), (150, 0)])
mv = runs.set_length(ws, "N", 384)
assert near(mv.pts["E"][0][0], 384) and near(mv.pts["N"][1][0], 384)
F = [Wall("H", [(100, -50), (100, 50)], -2, 2), Wall("F", [(0, 0), (100, 0)], -2, 2)]
assert pts_near(runs.set_length(F, "F", 120).pts["F"], [(-20, 0), (100, 0)])       # the joined end stays
refused(runs.set_length, F, "F", 2)
refused(runs.set_length, [R], "R", 300)

# -- windows and doors -----------------------------------------------------------------------------------------
nr = by(ws)["N"].run(0)
o = runs.opening_dims(ws, nr, 84, 24)               # between the west wall and the partition
assert near(o[0].value, 84 - 24 - 4) and near(o[1].value, 168 - 2.25 - 108), o
assert o[0].other == ("W", 0) and o[1].other == ("P", 0)
o = runs.opening_dims(ws, nr, 300, 18)
assert near(o[0].value, 282 - 170.25) and near(o[1].value, 356 - 318)
o = runs.opening_dims([F[1]], F[1].run(0), 50, 18)  # free ends
assert near(o[0].value, 32) and near(o[1].value, 32) and o[0].other is None
o = runs.opening_dims([R, T], R.run(1), 50, 18)     # corners of the same wall
assert near(o[0].value, 32 - 4) and near(o[1].value, 98 - 68), o

# windows stay put when the line is edited
old, new = [(0, 240), (360, 240)], [(-24, 240), (360, 240)]
assert near(runs.restation(old, new, 84)[0], 108)
assert near(runs.restation(R.pts, [(0, 0), (0, 252), (360, 252), (360, 0), (0, 0)], 240 + 50, {1: (0, 12)})[0], 252 + 50)
assert runs.restation(R.pts, R.pts, 240 + 360 + 7)[1] == 2
assert near(runs.restation(old, [(100, 240), (360, 240)], 84)[0], 0)      # cut off: clamped to the new end
assert runs.segment_at(R.pts, 250)[0] == 1 and near(runs.segment_at(R.pts, 250)[1], 10)

# held distances
err, now = runs.lock_error(ws, ("P", 0), ("E", 0), 192)
assert near(err, 0)
ws3 = plan()
ws3[4] = Wall("P", [(180, 240), (180, 0)], -INT / 2, INT / 2)
assert near(runs.lock_error(ws3, ("P", 0), ("E", 0), 192)[0], -12)
assert runs.lock_error(ws3, ("P", 0), ("N", 0), 1) is None and runs.lock_error(ws3, ("P", 0), ("x", 0), 1) is None

# -- the timing log -------------------------------------------------------------------------------------------
timing.enable(False)
with timing.span("x"):
    pass
assert not timing.summary()
timing.enable(True, path=os.path.join(HERE, "timing_test.tmp"))
with timing.span("style edit", "3 walls"):
    pass
try:
    with timing.span("style edit", "bad"):
        raise RuntimeError("x")
except RuntimeError:
    pass
timing.mark("tool start")
timing.done("tool start", "wall")
timing.done("tool start", "no mark")
rows = timing.summary()
assert sorted((r[0], r[1]) for r in rows) == [("style edit", 2), ("tool start", 1)], rows
assert len(open(os.path.join(HERE, "timing_test.tmp")).read().splitlines()) == 4
assert len(timing.report()) >= 3
timing.enable(False)
os.remove(os.path.join(HERE, "timing_test.tmp"))
w = Wall("s", [(0, 0), (100, 0)], -2, 2)
assert runs.stretch([w], "s", -1, 12).pts["s"] == [(0, 0), (112, 0)] and runs.stretch([w], "s", 0, 12).pts["s"] == [(-12, 0), (100, 0)]
try:
    runs.stretch([w], "s", 0, -97)
    raise AssertionError
except runs.Refused:
    pass
o = runs.outline([(0, 0), (100, 0), (100, 50)], -2, 2)
assert o[0] == [(0, -2), (102, -2), (102, 50)] and o[1] == [(0, 2), (98, 2), (98, 50)] and len(o) == 4
assert len(runs.outline([(0, 0), (9, 0), (9, 9), (0, 9), (0, 0)], -1, 1)) == 2
print("test_runs: OK")
