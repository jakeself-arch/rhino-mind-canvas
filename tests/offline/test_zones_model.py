"""The numbers of wall zones (mindcanvas/zones/model.py): reading, strips, edits. Plain Python 3:
python tests/offline/test_zones_model.py"""
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")]
from mindcanvas.zones import model as m

L, H = 240.0, 120.0
A, B = "Ext - A", "Ext - B"


def line(raw, i=0):
    return raw[i]["line"]


def refused(fn, *words):
    try:
        fn()
    except m.ZoneError as ex:
        assert all(w in str(ex) for w in words), str(ex)
        return
    raise AssertionError("not refused")


def boxes(raw, n):
    return [q.key() for q in m.strips(m.parse(raw), L, H)[n]]


# splitting
z, i = m.add([], A, 24, H)
assert i == 0 and line(z) == [[0.0, 24.0]] and boxes(z, 0) == [(0, L, 0, 24)] and boxes(z, 1) == [(0, L, 24, H)]
z2, i = m.add(z, B, 60, H)
assert i == 1 and [q["style"] for q in z2] == [A, B] and boxes(z2, 1) == [(0, L, 24, 60)]
z3, i = m.add(z2, "Ext - C", 12, H)
assert i == 0 and [q["style"] for q in z3] == ["Ext - C", A, B]
assert z == [{"style": A, "line": [[0.0, 24.0]], "align": "interior", "joint": "ledge"}], "an edit changed its input"
refused(lambda: m.add(z, B, 25, H), "already a line")
refused(lambda: m.add(z, B, 0.5, H), "at least")
refused(lambda: m.add(z, B, 130, H), "below the top")
refused(lambda: m.add(z, B, "tall", H), "not a length")
# stepping: a stretch up, windows of any length stay, the ends snap to the wall's ends
s = m.step(z, 0, 96, 160, 48, L, H)
assert line(s) == [[0.0, 24.0], [96.0, 48.0], [160.0, 24.0]] and boxes(s, 0) == [(0, 96, 0, 24), (96, 160, 0, 48), (160, L, 0, 24)]
assert line(m.step(z, 0, 160, 237, 48, L, H)) == [[0.0, 24.0], [160.0, 48.0]]
assert line(m.step(s, 0, 0, L, 30, L, H)) == [[0.0, 30.0]]
assert line(m.step(s, 0, 160, 96, 24, L, H)) == [[0.0, 24.0]], "stepping back joins the line again"
assert line(m.step(z, 0, 96, 160, 0, L, H)) == [[0.0, 24.0], [96.0, 0.0], [160.0, 24.0]]
assert line(m.step(z, 0, 96, 160, 120, L, H)) == [[0.0, 24.0], [96.0, "top"], [160.0, 24.0]]
assert m.step(z, 0, 0, L, 0, L, H) == [], "a line all the way down takes the part out"
refused(lambda: m.step(z, 0, 96, 99, 48, L, H), "at least")
refused(lambda: m.step(z2, 0, 0, 96, 70, L, H), "past the next line")
refused(lambda: m.step(z2, 1, 0, 96, 10, L, H), "past the next line")
# moving
assert line(m.move(s, 0, 120, 60, L, H)) == [[0.0, 24.0], [96.0, 60.0], [160.0, 24.0]]
assert line(m.move(s, 0, 10, 30, L, H, all_=True)) == [[0.0, 30.0], [96.0, 54.0], [160.0, 30.0]]
refused(lambda: m.move(s, 0, 120, 25, L, H, all_=True), "less than")
assert line(m.slide(s, 0, 96, 60, L)) == [[0.0, 24.0], [60.0, 48.0], [160.0, 24.0]]
refused(lambda: m.slide(s, 0, 96, 158, L), "next one")
refused(lambda: m.slide(s, 0, 50, 60, L), "no step")
# a new line in a stepped wall runs along the steps it would cross
z4, i = m.add(s, B, 36, H, station=10)
assert i == 1 and line(z4, 1) == [[0.0, 36.0], [96.0, 48.0], [160.0, 36.0]] and boxes(z4, 1) == [(0, 96, 24, 36), (160, L, 24, 36)]
# settings
assert m.change(z, 0, joint="gap")[0]["align"] == "exterior" and m.change(z, 0, joint="none")[0]["align"] == "interior"
refused(lambda: m.change(z, 0, joint="glue"), "glue")
assert "shift" not in m.change(m.change(z, 0, shift=2), 0, shift=None)[0]
assert m.remove(z2, 0)[0][0]["style"] == B
# cutting a wall in two, longer and shorter walls, a line that runs the other way, another wall
a, b = m.split(s, 120)
assert line(a) == [[0.0, 24.0], [96.0, 48.0]] and line(b) == [[0.0, 48.0], [40.0, 24.0]]
assert line(m.mapped(s, lambda v: v + 24)) == [[0.0, 24.0], [120.0, 48.0], [184.0, 24.0]]
assert line(m.mapped(s, lambda v: max(0.0, v - 100))) == [[0.0, 48.0], [60.0, 24.0]]
t = m.step(z, 0, 160, L, 48, L, H)
assert line(m.mapped(t, lambda v: L - v)) == [[0.0, 48.0], [80.0, 24.0]]
assert line(m.levelled(s)) == [[0, 24.0]]
# odd data: a line above the next one, one above the wall, a missing height
assert [len(r) for r in m.strips(m.parse([{"style": A, "line": 60}, {"style": B, "line": 30}]), L, H)] == [1, 0, 1]
assert [len(r) for r in m.strips(m.parse([{"style": A, "line": 500}]), L, H)] == [1, 0]
refused(lambda: m.parse([{"line": 24}]), "no style")
refused(lambda: m.parse([{"style": A, "line": []}]), "height")
# the level stretches where two parts meet, for joints
assert m.lines(m.strips(m.parse(s), L, H)) == [(0, 1, 0.0, 96.0, 24.0), (0, 1, 96.0, 160.0, 48.0), (0, 1, 160.0, L, 24.0)]
print("test_zones_model: OK")
