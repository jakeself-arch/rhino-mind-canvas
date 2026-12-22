"""The set's symbols as plain shapes, in inches on paper, their insertion point at (0, 0). No Rhino.

symbols.py makes a Rhino block from each one, once: a block that is already in the model is used as it is, so
he can redraw any of them with BlockEdit, or put his own in the template under the same name. The texts are
Rhino text fields, so a block of his only has to use the same keys.

    line    (pts, pen)              pen: "Callouts", "Titles" ... a layer of store.LAYERS
    fill    (pts, "black" | "white")
    text    (text, x, y, height, align, bold)      anchored at the middle of a line of capitals
            text = Field(key, sample) shows the block's own attribute user text; Doc(key) the model's
"""

import math

from . import numbering

R = 0.25                # callout circle: 1/2 in. across
TAG_R = 0.1875          # door tag: 3/8 in. across
SMALL = 3.0 / 32        # smallest text on a sheet
ELEV_W, ELEV_H = 0.3, 0.42              # elevation tag: its triangle
ELEV_TEXT, ELEV_GAP = (0.2, -0.155, 0.175), 0.05        # half the width, bottom and top of its words; room between


class Field(object):
    def __init__(self, key, sample):
        self.key, self.sample = key, sample

    def rhino(self):
        return '%<UserText("block","{0}","{0}","{1}")>%'.format(self.key, self.sample)


class Doc(object):
    def __init__(self, key):
        self.key = key

    def rhino(self):
        return '%<DocumentText("{}")>%'.format(self.key)


class Glyph(object):
    """box = the space it takes (x0, y0, x1, y1), for placing."""

    def __init__(self, name, box, lines=(), fills=(), texts=(), about=""):
        self.name, self.box, self.lines, self.fills, self.texts, self.about = name, box, list(lines), list(fills), list(texts), about

    def keys(self):
        return [t[0].key for t in self.texts if isinstance(t[0], Field)]


def arc(cx, cy, r, a0, a1, n=24):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def circle(cx, cy, r, n=48):
    p = arc(cx, cy, r, 0, 360, n)
    p[-1] = p[0]
    return p


def ngon(n, r, turn=0.0):
    p = [(r * math.cos(math.radians(turn + 360.0 * i / n)), r * math.sin(math.radians(turn + 360.0 * i / n))) for i in range(n)]
    return p + [p[0]]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _square(r):
    return (-r, -r, r, r)


def door_tag():
    c = circle(0, 0, TAG_R)
    return Glyph("MC Door Tag", _square(TAG_R), [(c, "Tags")], [(c, "white")], [(Field("Mark", "101"), 0, 0, SMALL, "center", False)],
                 "Door number")


def window_tag():
    c = ngon(6, 0.2, 0)
    return Glyph("MC Window Tag", (-0.2, -0.174, 0.2, 0.174), [(c, "Tags")], [(c, "white")],
                 [(Field("Mark", "A"), 0, 0, SMALL, "center", False)], "Window type")


def tag():
    c = rect(-0.33, -0.1, 0.33, 0.1)
    return Glyph("MC Tag", (-0.33, -0.1, 0.33, 0.1), [(c, "Tags")], [(c, "white")], [(Field("Mark", "W3036"), 0, 0, SMALL, "center", False)],
                 "Mark of anything else that is scheduled")


def callout():
    c = circle(0, 0, R)
    return Glyph("MC Callout", _square(R), [(c, "Callouts"), ([(-R, 0), (R, 0)], "Callouts")], [(c, "white")],
                 [(Field("Number", "1"), 0, 0.115, 0.115, "center", False), (Field("Sheet", "A-101"), 0, -0.095, SMALL, "center", False)],
                 "Number of a drawing over the sheet it is on")


def pointer():
    """Points up; turned to the direction of view. It hugs the callout's circle and leaves it free."""
    a = math.sqrt(2) * R
    p = arc(0, 0, R + 0.012, 135, 45, 12) + [(0, a + 0.05), None]
    p[-1] = p[0]
    return Glyph("MC Callout Pointer", (-0.19, 0.17, 0.19, a + 0.05), [], [(p, "black")], [], "Direction a section or elevation looks")


def elevation_text():
    """The words of an elevation tag stay level and stand behind its triangle, whichever way that points."""
    x, y0, y1 = ELEV_TEXT
    return Glyph("MC Elevation Tag", (-x, y0, x, y1), [([(-x, 0), (x, 0)], "Tags")], [(rect(-x, y0, x, y1), "white")],
                 [(Field("Number", "1"), 0, 0.105, 0.115, "center", False), (Field("Sheet", "A-201"), 0, -0.095, SMALL, "center", False)],
                 "Number of an elevation over the sheet it is on")


def elevation_arrow(inside):
    """A slim triangle, its base at (0, 0), pointing up; turned to the direction of view. Outside: solid black."""
    p = [(-0.5 * ELEV_W, 0), (0.5 * ELEV_W, 0), (0, ELEV_H), (-0.5 * ELEV_W, 0)]
    return Glyph("MC Interior Elevation" if inside else "MC Exterior Elevation", (-0.5 * ELEV_W, 0, 0.5 * ELEV_W, ELEV_H), [(p, "Callouts")],
                 [(p, "white" if inside else "black")], [], "Direction an {} elevation looks".format("interior" if inside else "exterior"))


def elevation_reach(v):
    """How far the triangle's base is from the middle of the words when it points along v (a unit vector)."""
    x, y0, y1 = ELEV_TEXT
    y = y1 if v[1] > 0 else -y0
    return min(x / abs(v[0]) if abs(v[0]) > 1e-6 else 1e9, y / abs(v[1]) if abs(v[1]) > 1e-6 else 1e9) + ELEV_GAP


def drawing_title():
    c = circle(R, 0, R)
    return Glyph("MC Drawing Title", (0, -R, 4.5, R), [(c, "Titles")], [],
                 [(Field("Number", "1"), R, 0, 0.16, "center", True), (Field("Title", "Drawing"), 2 * R + 0.14, 0.115, 0.15, "left", True),
                  (Field("Scale", "Scale"), 2 * R + 0.14, -0.115, SMALL, "left", False)],
                 "Number, title and scale of a drawing")


def north():
    r = 0.26
    c = circle(0, 0, r)
    return Glyph("MC North", (-r, -r, r, r + 0.24), [(c, "Titles")], [([(0, r), (-0.12, -0.2), (0, -0.09), (0, r)], "black")],
                 [("N", 0, r + 0.13, 0.12, "center", True)], "North arrow")


def cover_title():
    return Glyph("MC Cover Title", (0, -0.75, 14, 0.4), [([(0, -0.42), (14, -0.42)], "Titles")], [],
                 [(Doc("Project name"), 0, 0, 0.5, "left", True), (Doc("Project address"), 0, -0.68, 0.1875, "left", False)],
                 "Project name on the cover")


def title_block(w, h):
    """The plain title block: a border and a strip along the right edge. No firm name: there is an empty field for
    a logo or a stamp at the top."""
    f = numbering.Frame(w, h)
    x0, y0, x1, y1 = f.border
    s = f.strip_x
    big = w >= 30
    k = 1.0 if big else (0.82 if w >= 20 else 0.68)
    p = 0.16 * k
    small, mid = max(SMALL, 0.1 * k), 0.15 * k
    lines = [(rect(*f.border), "Title block"), ([(s, y0), (s, y1)], "Title block")]
    texts = []

    def rule(y):
        lines.append(([(s, y), (x1, y)], "Titles"))

    def field(label, value, top, size, bold=False):
        texts.append((label, s + p, top - 0.13 * k - 0.04, max(0.07, 0.075 * k), "left", False))
        texts.append((value, s + p, top - 0.42 * k, size, "left", bold))
    # from the bottom: number, sheet title, then dates and people
    y = y0 + 1.25 * k
    texts.append(("SHEET", s + p, y - 0.13 * k - 0.04, max(0.07, 0.075 * k), "left", False))
    texts.append((Field("Sheet number", "A-101"), s + p, y0 + 0.45 * k, 0.45 * k, "left", True))
    rule(y)
    y += 0.8 * k
    field("SHEET TITLE", Field("Sheet title", "Sheet title"), y, mid, True)
    rule(y)
    for label, key in (("DRAWN BY", "Drawn by"), ("ISSUE DATE", "Issue date"), ("CLIENT", "Client")):
        y += 0.62 * k
        field(label, Doc(key), y, small)
        rule(y)
    y += 0.95 * k
    texts.append(("PROJECT", s + p, y - 0.13 * k - 0.04, max(0.07, 0.075 * k), "left", False))
    texts.append((Doc("Project name"), s + p, y - 0.42 * k, mid, "left", True))
    texts.append((Doc("Project address"), s + p, y - 0.7 * k, small, "left", False))
    rule(y)
    y += 1.7 * k
    texts.append(("REVISIONS", s + p, y - 0.13 * k - 0.04, max(0.07, 0.075 * k), "left", False))
    rule(y)
    name = "MC Title Block {:g}x{:g}".format(round(w, 2), round(h, 2))
    return Glyph(name, (0, 0, w, h), lines, [], texts, "Title block, plain. Swap it with MCSheets, TitleBlock")


SYMBOLS = dict((g.name, g) for g in (door_tag(), window_tag(), tag(), callout(), pointer(), elevation_text(), elevation_arrow(True),
                                    elevation_arrow(False), drawing_title(), north(), cover_title()))
TAG_OF = {"Door": "MC Door Tag", "Window": "MC Window Tag", "": "MC Tag"}


def tag_glyph(shape):
    return SYMBOLS[TAG_OF.get(shape, "MC Tag")]
