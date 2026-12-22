"""Which drawing is on which sheet. No Rhino.

Nothing here is remembered between runs: the sheet numbers are read from the layouts' names and the drawings
from the details that lie on them, so a callout can't point at an old number.
"""


class Sheet(object):
    """id = its layout's viewport id; number and title from the layout's name; order = its tab."""

    def __init__(self, id, number, title, order=0, w=36.0, h=24.0, placed=()):
        self.id, self.number, self.title, self.order, self.w, self.h = id, number, title, order, w, h
        self.placed = list(placed)

    def __repr__(self):
        return "<Sheet {} {}>".format(self.number, self.title)


class Placed(object):
    """A drawing's detail on a sheet: rect on paper (inches), number = its number on the sheet."""

    def __init__(self, detail, drawing, rect=(0, 0, 1, 1), number=None, scale=None):
        self.detail, self.drawing, self.rect, self.number, self.scale = detail, drawing, rect, number, scale


def reading_order(placed):
    """Rows from the top, each from the left. Details whose heights overlap by half are in one row."""
    todo = sorted(placed, key=lambda p: -p.rect[3])
    out = []
    while todo:
        first = todo[0]
        y0, y1 = first.rect[1], first.rect[3]
        row = [p for p in todo if min(y1, p.rect[3]) - max(y0, p.rect[1]) >= 0.5 * min(y1 - y0, p.rect[3] - p.rect[1])]
        out += sorted(row, key=lambda p: p.rect[0])
        todo = [p for p in todo if p not in row]
    return out


def number_drawings(sheet, skip=()):
    """{detail id: number on the sheet}: numbers that are there stay, new drawings take the next free ones in
    reading order. skip = drawings without a number (schedules)."""
    out, used = {}, set()
    items = [p for p in reading_order(sheet.placed) if p.drawing not in skip]
    for p in items:
        if p.number and p.number not in used:
            out[p.detail] = p.number
            used.add(p.number)
    n = 1
    for p in items:
        if p.detail in out:
            continue
        while n in used:
            n += 1
        out[p.detail] = n
        used.add(n)
    return out


def places(sheets, skip=()):
    """{drawing id: (number on its sheet, sheet number)}; a drawing on two sheets: the first tab."""
    out = {}
    for s in sorted(sheets, key=lambda s: s.order):
        nums = number_drawings(s, skip)
        for p in s.placed:
            if p.drawing and p.drawing not in out:
                out[p.drawing] = (nums.get(p.detail), s.number or s.title)
    return out


NOWHERE = ("-", "-")


def callout(where, drawing):
    """What a callout to this drawing says: (number, sheet)."""
    n = where.get(drawing)
    return NOWHERE if n is None else (str(n[0]) if n[0] else "-", n[1] or "-")


def index(sheets):
    """[(number, title)] of the numbered sheets, in the order of the tabs."""
    return [(s.number, s.title) for s in sorted(sheets, key=lambda s: s.order) if s.number]
