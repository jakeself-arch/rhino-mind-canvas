"""Schedules: which rows and cells a table has, and where they go on paper. No Rhino.

A column either comes from the model or is his to fill in (hand=True: hardware, U-factor, remarks). What is
typed over a cell on the sheet is kept in `typed` {row id: {column: text}} and wins over the model; the check
before printing says where the two disagree.
"""

from . import marks, textsize

TEXT = 3.0 / 32          # cell text height, inches on paper
HEAD = 3.0 / 32
TITLE = 3.0 / 16
PAD = 0.07


class Column(object):
    def __init__(self, key, title, width, align="left", hand=False):
        self.key, self.title, self.width, self.align, self.hand = key, title, width, align, hand


class Row(object):
    """id = the mark (rows by type) or the object's own id; ids = the objects in the row."""

    def __init__(self, id, cells, ids=()):
        self.id, self.cells, self.ids = id, cells, list(ids)


class Table(object):
    def __init__(self, key, title, columns, rows):
        self.key, self.title, self.columns, self.rows = key, title, columns, rows

    def text(self, row, col, typed=None):
        """What the cell shows."""
        t = (typed or {}).get(row.id, {})
        return t[col.key] if col.key in t else str(row.cells.get(col.key, "") or "")


def build(key, title, columns, items, by_type):
    """items: objects with id, mark and cells {column: text}. by_type: one row per mark with its count in the
    column "qty"; where the objects of a row differ, the cell lists each value once."""
    rows = []
    if by_type:
        by = {}
        for it in items:
            by.setdefault(it.mark, []).append(it)
        for m in sorted(by, key=marks.order):
            cells = {}
            for c in columns:
                vals = []
                for it in by[m]:
                    v = str(it.cells.get(c.key, "") or "")
                    if v and v not in vals:
                        vals.append(v)
                cells[c.key] = " / ".join(vals[:3]) + (" ..." if len(vals) > 3 else "")
            cells["mark"], cells["qty"] = m, str(sum(getattr(it, "count", 1) for it in by[m]))
            rows.append(Row(m, cells, [it.id for it in by[m]]))
    else:
        for it in sorted(items, key=lambda i: marks.order(i.mark)):
            rows.append(Row(it.id, dict(it.cells, mark=it.mark, qty="1"), [it.id]))
    return Table(key, title, columns, rows)


class Cell(object):
    """A text on paper: id "row|column" (None: a heading), its anchor (middle of its first line) and align."""

    def __init__(self, id, text, x, y, h, align, bold=False):
        self.id, self.text, self.x, self.y, self.h, self.align, self.bold = id, text, x, y, h, align, bold


class Layout(object):
    """A drawn table; its top left corner is (0, 0), y goes down into the negative. Inches on paper."""

    def __init__(self):
        self.w = self.h = 0.0
        self.lines, self.cells = [], []         # lines: (x0, y0, x1, y1, "heavy" | "light")


def lay_out(table, typed=None, max_h=None):
    """Rows as high as their text needs. With max_h, a long table goes on beside itself under the same heads."""
    out = Layout()
    widths = [c.width for c in table.columns]
    total = sum(widths)
    head_lines = [textsize.wrap(c.title, HEAD, c.width - 2 * PAD) for c in table.columns]
    head_h = max(len(x) for x in head_lines) * HEAD * textsize.LINE + 2 * PAD
    title_h = TITLE + 0.14
    rows = []
    for r in table.rows:
        lines = [textsize.wrap(table.text(r, c, typed), TEXT, c.width - 2 * PAD) for c in table.columns]
        rows.append((r, lines, max(1, max(len(x) for x in lines)) * TEXT * textsize.LINE + 2 * PAD))
    blocks, cur, y = [], [], title_h + head_h
    for r in rows:
        if max_h and cur and y + r[2] > max_h:
            blocks.append(cur)
            cur, y = [], title_h + head_h
        cur.append(r)
        y += r[2]
    blocks.append(cur)
    out.cells.append(Cell(None, table.title.upper(), 0.0, -TITLE * 0.5, TITLE, "left", True))
    x0 = 0.0
    for b in blocks:
        top = y = -title_h
        xs = [x0]
        for w in widths:
            xs.append(xs[-1] + w)
        for c, lines, x in zip(table.columns, head_lines, xs):
            ty = y - 0.5 * (head_h - (len(lines) - 1) * HEAD * textsize.LINE)
            out.cells.append(Cell(None, "\n".join(lines), x + PAD, ty, HEAD, "left", True))
        y -= head_h
        out.lines.append((x0, y, x0 + total, y, "heavy"))
        for r, lines, h in b:
            for c, ls, x in zip(table.columns, lines, xs):
                ty = y - 0.5 * (h - (len(ls) - 1) * TEXT * textsize.LINE)
                ax = {"left": x + PAD, "center": x + 0.5 * c.width, "right": x + c.width - PAD}[c.align]
                out.cells.append(Cell("{}|{}".format(r.id, c.key), "\n".join(ls), ax, ty, TEXT, c.align))
            y -= h
            out.lines.append((x0, y, x0 + total, y, "light"))
        if not b:
            y -= TEXT * textsize.LINE + 2 * PAD
        out.lines[-1] = out.lines[-1][:4] + ("heavy",)
        for i, x in enumerate(xs):
            out.lines.append((x, top, x, y, "heavy" if i in (0, len(xs) - 1) else "light"))
        out.lines.append((x0, top, x0 + total, top, "heavy"))
        out.w, out.h = x0 + total, max(out.h, -y)
        x0 += total + 0.3
    return out


def crop_of(lay, inch):
    """The part of the board a table needs: a little more than its outer lines."""
    e = 0.04
    return (-e * inch, -(lay.h + e) * inch, (lay.w + e) * inch, e * inch)


def typed_over(baked, shown, typed):
    """What he typed on the sheet since the last refresh. baked {cell id: text we wrote}, shown {cell id: text
    that stands there now} -> the new `typed`. A cell set back to what the model says is the model's again."""
    out = dict((r, dict(c)) for r, c in (typed or {}).items())
    for cid, now in shown.items():
        if cid not in baked or _flat(now) == _flat(baked[cid]):
            continue
        row, col = cid.rsplit("|", 1)
        out.setdefault(row, {})[col] = _flat(now)
    return out


def tidy(table, typed):
    """typed without the cells that say what the model says anyway, and without rows that are gone."""
    rows = dict((r.id, r) for r in table.rows)
    cols = dict((c.key, c) for c in table.columns)
    out = {}
    for rid, cells in (typed or {}).items():
        r = rows.get(rid)
        keep = dict((k, v) for k, v in cells.items()
                    if k in cols and (r is None or _flat(v) != _flat(str(r.cells.get(k, "") or ""))))
        if keep:
            out[rid] = keep          # rows that are gone keep what was typed: undo or a new one may bring them back
    return out


def differences(table, typed):
    """[(row, column, model text, typed text)] where a typed cell hides another value from the model."""
    out = []
    for r in table.rows:
        for c in table.columns:
            t = (typed or {}).get(r.id, {}).get(c.key)
            m = str(r.cells.get(c.key, "") or "")
            if t is not None and m and not c.hand and _flat(t) != _flat(m):
                out.append((r, c, m, t))
    return out


def _flat(text):
    return " ".join(str(text or "").split())
