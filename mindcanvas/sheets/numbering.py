"""Sheet numbers, paper sizes, drawing scales, and how drawings fill sheets. No Rhino.

A sheet's number is the first word of its layout's name ("A-101 First floor plan"), so renaming the layout in
Rhino renumbers the sheet. The series follow the sheet types of the U.S. National CAD Standard (docs/SHEETS.md
names the sources): 0 general, 1 plans, 2 elevations, 3 sections, 4 enlarged views and interior elevations,
5 details, 6 schedules.
"""

import re

SERIES = {"cover": 0, "plan": 1, "roof_plan": 1, "elevation": 2, "section": 3, "interior": 4, "detail": 5, "table": 6}
SERIES_NAME = {0: "Cover", 1: "Plans", 2: "Exterior elevations", 3: "Building sections", 4: "Interior elevations",
               5: "Details", 6: "Schedules"}
STYLES = ("A-101", "A101", "A1.1")

_NUMBER = re.compile(r"^\s*([A-Z]{1,3}-?\d+(?:\.\d+)?[a-z]?)(?=$|[\s:,_\u2013\u2014-])[\s:,_\u2013\u2014-]*(.*?)\s*$")


class Number(object):
    """A-101: letter A, series 1, sequence 1. Anything else that starts a layout's name is kept as text."""

    _FORMS = ((re.compile(r"^([A-Z]{1,3})-(\d)(\d\d)$"), "A-101"), (re.compile(r"^([A-Z]{1,3})(\d)(\d\d)$"), "A101"),
              (re.compile(r"^([A-Z]{1,3})-?(\d)\.(\d+)$"), "A1.1"))

    def __init__(self, letter, series, seq, style="A-101"):
        self.letter, self.series, self.seq, self.style = letter, series, seq, style

    def __str__(self):
        if self.style == "A1.1":
            return "{}{}.{}".format(self.letter, self.series, self.seq)
        return "{}{}{}{:02d}".format(self.letter, "-" if self.style == "A-101" else "", self.series, self.seq)

    @classmethod
    def parse(cls, text):
        for rx, style in cls._FORMS:
            m = rx.match(text or "")
            if m:
                return cls(m.group(1), int(m.group(2)), int(m.group(3)), style)
        return None


def split_name(name):
    """'A-101 First floor plan' -> ('A-101', 'First floor plan'); no number: ('', name)."""
    m = _NUMBER.match(name or "")
    return (m.group(1), m.group(2)) if m else ("", (name or "").strip())


def join_name(number, title):
    return "{} {}".format(number, title).strip()


def sort_key(number):
    n = Number.parse(number)
    if n is None:
        return (1, number, 0, 0)
    return (0, n.letter, n.series, n.seq)


def next_number(series, used, letter="A", style="A-101"):
    """The number after the last one used in the series."""
    top = 0
    for u in used:
        n = Number.parse(u)
        if n is not None and n.letter == letter and n.series == series:
            top = max(top, n.seq)
    return str(Number(letter, series, top + 1, style))


def renumber(numbers, style=None):
    """New numbers for sheets in the order of their tabs: each series counts 1, 2, 3 ... in that order.
    numbers = the current ones; those that aren't sheet numbers stay. Returns a list as long."""
    count, out = {}, []
    for text in numbers:
        n = Number.parse(text)
        if n is None:
            out.append(text)
            continue
        k = (n.letter, n.series)
        count[k] = count.get(k, 0) + 1
        out.append(str(Number(n.letter, n.series, count[k], style or n.style)))
    return out


# -- paper ----------------------------------------------------------------------------------------------------
SIZES = [("ARCH D", 36.0, 24.0), ("ARCH C", 24.0, 18.0), ("ARCH B", 18.0, 12.0), ("ARCH E1", 42.0, 30.0),
         ("ANSI D", 34.0, 22.0), ("ANSI B", 17.0, 11.0), ("A1", 841 / 25.4, 594 / 25.4), ("A2", 594 / 25.4, 420 / 25.4),
         ("A3", 420 / 25.4, 297 / 25.4)]
DEFAULT_SIZE = "ARCH D"


def paper(name):
    for n, w, h in SIZES:
        if n == name:
            return w, h
    raise ValueError("Unknown sheet size '{}'. Known: {}.".format(name, ", ".join(s[0] for s in SIZES)))


class Frame(object):
    """The parts of a sheet, inches from its lower left corner: the border, the strip of the title block on the
    right and the area for drawings. Large sheets keep 1-1/2 in. free at the binding edge."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        big = w >= 30
        self.edge = 0.5 if w >= 20 else 0.375
        self.left = 1.5 if big else (0.75 if w >= 20 else self.edge)
        self.strip = 3.0 if big else (2.5 if w >= 20 else 2.0)
        self.border = (self.left, self.edge, w - self.edge, h - self.edge)
        self.strip_x = w - self.edge - self.strip
        pad = 0.5 if big else 0.3
        self.area = (self.left + pad, self.edge + pad, self.strip_x - pad, h - self.edge - pad)


# -- scales ---------------------------------------------------------------------------------------------------
# ratio: model size / paper size. base: the drawing style (library/styles) the sheet style starts from.
SCALES = [("3\"", 4), ("1-1/2\"", 8), ("1\"", 12), ("3/4\"", 16), ("1/2\"", 24), ("3/8\"", 32), ("1/4\"", 48),
          ("3/16\"", 64), ("1/8\"", 96), ("1/16\"", 192)]
PREFER = {
    "plan": (48, 64, 96, 192), "roof_plan": (48, 64, 96, 192), "elevation": (48, 64, 96, 192),
    "section": (32, 48, 64, 96, 192), "interior": (24, 32, 48, 64, 96), "detail": (8, 12, 16, 24, 32, 48), "table": (1,),
}


def scale_label(ratio):
    for name, r in SCALES:
        if abs(r - ratio) < 1e-6:
            return "{} = 1'-0\"".format(name)
    if abs(ratio - 1) < 1e-6:
        return ""
    return "1:{:g}".format(ratio)


def parse_scale(text):
    """'1/4', '1/4\"', \"1/4\\\" = 1'-0\\\"\" or '1:50' -> the ratio."""
    t = (text or "").replace(" ", "").replace("\u2033", '"').replace("\u201d", '"')
    if ":" in t:
        a, b = t.split(":", 1)
        r = float(b) / float(a)
        if r <= 0:
            raise ValueError("'{}' is not a scale.".format(text))
        return r
    t = t.split("=")[0].rstrip('"')
    for name, r in SCALES:
        if name.rstrip('"') == t:
            return float(r)
    raise ValueError("'{}' is not a scale. Use {} or 1:50.".format(text, ", ".join(n.rstrip('"') for n, _ in SCALES)))


TITLE_H = 0.7          # under a drawing: its number, title and scale
GAP = 0.6              # between drawings


def fits(w, h, ratio, area_w, area_h):
    return w / ratio <= area_w + 1e-9 and h / ratio + TITLE_H <= area_h + 1e-9


class Spot(object):
    """Where a drawing goes: page index and its lower left corner on paper (inches, the title is below it)."""

    def __init__(self, key, page, x, y, w, h):
        self.key, self.page, self.x, self.y, self.w, self.h = key, page, x, y, w, h

    def __repr__(self):
        return "<Spot {} p{} {:.2f},{:.2f} {:.2f}x{:.2f}>".format(self.key, self.page, self.x, self.y, self.w, self.h)


def pack(items, area, gap=GAP, taken=()):
    """Drawings [(key, w, h) on paper, inches] in rows from the top left, kept in order, over as many pages as
    they need. The space left on a page is shared out evenly. One that is larger than the area gets a page of
    its own. taken: rectangles already used on page 0 (the rows start under them)."""
    x0, y0, x1, y1 = area
    aw = x1 - x0
    top = min([y1] + [t[1] - gap for t in taken])
    pages = [[top, []]]
    row_h = lambda r: max(h for _, _, h in r) + TITLE_H
    row_w = lambda r: sum(w for _, w, _ in r) + gap * (len(r) - 1)
    free = lambda page: page[0] - y0 - sum(row_h(r) + gap for r in page[1])
    for it in items:
        page = pages[-1]
        rows = page[1]
        if rows:
            last, wider = rows[-1], rows[-1] + [it]
            if row_w(wider) <= aw + 1e-9 and row_h(wider) <= free(page) + row_h(last) + gap + 1e-9:
                last.append(it)
                continue
        if row_h([it]) <= free(page) + 1e-9 or (not rows and page[0] >= y1):
            rows.append([it])
            continue
        pages.append([y1, [[it]]])
    out = []
    for p, (t, rows) in enumerate(pages):
        if not rows:
            continue
        used = sum(row_h(r) for r in rows) + gap * (len(rows) - 1)
        dy = 0.0 if (taken and p == 0) else max(0.0, t - y0 - used) / (len(rows) + 1)
        y = t - dy
        for r in rows:
            dx = max(0.0, aw - row_w(r)) / (len(r) + 1)
            x, tall = x0 + dx, row_h(r) - TITLE_H
            for key, w, h in r:
                out.append(Spot(key, p, x, y - tall, w, h))
                x += w + gap + dx
            y -= row_h(r) + gap + dy
    return out


def free_spot(w, h, area, taken, gap=GAP):
    """The lower left corner for one more drawing between those on a sheet: as high as it fits, then as far left.
    taken = the rectangles of the others, their titles included. None when there is no room."""
    x0, y0, x1, y1 = area
    tall = h + TITLE_H
    best = None
    for top in sorted(set([y1] + [t[1] - gap for t in taken]), reverse=True):
        for x in sorted(set([x0] + [t[2] + gap for t in taken])):
            if x + w > x1 + 1e-6 or top - tall < y0 - 1e-6 or top > y1 + 1e-6:
                continue
            if all(x >= t[2] + gap - 1e-6 or x + w <= t[0] - gap + 1e-6 or top <= t[1] - gap + 1e-6 or top - tall >= t[3] + gap - 1e-6
                   for t in taken):
                best = (x, top - h)
                break
        if best:
            break
    return best


def unit_guess(block_w, page_w):
    """The factor that makes a title block drawn in other units as wide as the sheet: 1, 12, 25.4 ... (or their
    inverse); None when no unit explains the difference."""
    if block_w <= 0 or page_w <= 0:
        return None
    r = page_w / block_w
    for f in (1.0, 12.0, 25.4, 2.54, 304.8, 30.48, 10.0, 100.0, 1000.0, 39.3700787, 3.2808399):
        for c in (f, 1.0 / f):
            if abs(r / c - 1.0) < 0.03:
                return c
    return None
