"""Tools to draw with, side by side in the panel: a picture and a name, one click for each (ask.py options with look="tools"
or look="names"). They sit on the same track and use the same colors as the segments (kit.Segments).

    ToolsItem    5 beside each other, with pictures (the curve tools of MCDrawWall)
    NamesItem    2 beside each other, names only (Rhino's curve commands)

The pictures are drawn here and not in design/tokens.json: they are not part of the design guide yet."""

import math

import Eto.Forms as forms
import Eto.Drawing as drawing

from .. import theme
from . import kit


def _around(cx, cy, rx, ry, a0=0.0, a1=360.0, n=24):
    out = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        out.append((cx + rx * math.cos(t), cy - ry * math.sin(t)))
    return out


def _wave(a, b, c, d, n=16):
    """A Bezier curve."""
    out = []
    for i in range(n + 1):
        t = i / float(n)
        k = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
        out.append(tuple(sum(w * p[j] for w, p in zip(k, (a, b, c, d))) for j in (0, 1)))
    return out


def _dot(x, y, r=1.6):
    return [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r), (x - r, y - r)]


# on the grid of the design guide's icons: 24 by 24, y down
PICTURES = {
    "Lines": [[(3, 18), (9, 6), (15, 17), (21, 7)]],
    "Arc": [_around(12, 18, 9, 11, 180, 0)],
    "Circle": [_around(12, 12, 8.5, 8.5)],
    "Ellipse": [_around(12, 12, 9.5, 5.5)],
    "Rectangle": [[(3, 6), (21, 6), (21, 18), (3, 18), (3, 6)]],
    "Polygon": [_around(12, 12, 9, 9, 90, 450, 6)],
    "Smooth": [_wave((4, 17), (8, 0), (15, 24), (20, 7)), _dot(4, 17), _dot(20, 7), _dot(12, 12)],
    "Control": [_wave((4, 18), (7, 2), (17, 2), (20, 18)), [(4, 18), (7, 5)], [(20, 18), (17, 5)], _dot(7, 4.5), _dot(17, 4.5)],
    "Pick": [_wave((3, 13), (5, 3), (13, 3), (15, 7)), [(11, 9.5), (20.5, 15), (16.3, 16), (14.2, 20), (11, 9.5)]],
    "Rhino": [[(4, 6), (10, 12), (4, 18)], [(12, 18), (20, 18)]],
}


class Grid(kit.Drawn):
    """Cells in columns, the current one marked. now: its place, None for none."""

    def __init__(self, names, labels, now, fn, columns, row, pictures=None):
        self.columns, self.rh = columns, row
        self.rows = int(math.ceil(len(labels) / float(columns)))
        super(Grid, self).__init__(None, self.rows * row + 2 * theme.num("size.segment_inset"))
        self.names, self.labels, self.now, self.fn, self.pictures = names, labels, now, fn, pictures
        self.tips = None

    def set(self, now):
        if now != self.now:
            self.now = now
            self.redraw()

    def where(self, x, y):
        i = theme.num("size.segment_inset")
        cw = (max(1.0, self.control.Width) - 2 * i) / self.columns
        c, r = int((x - i) // cw), int((y - i) // self.rh)
        k = r * self.columns + c
        return k if 0 <= c < self.columns and 0 <= r and 0 <= k < len(self.labels) else -1

    def _move(self, s, e):
        old = self.where(*self.at)
        super(Grid, self)._move(s, e)
        k = self.where(*self.at)
        if self.tips and k != old:
            self.control.ToolTip = self.tips[k] if k >= 0 else ""

    def paint(self, g, w, h):
        i = theme.num("size.segment_inset")
        kit.rounded(g, 0, 0, w, h, theme.num("radius.control"), theme.rgba("color.surface.track"))
        cw = (w - 2 * i) / self.columns
        over = self.where(*self.at) if self.hover else -1
        for k, s in enumerate(self.labels):
            x, y = i + (k % self.columns) * cw, i + (k // self.columns) * self.rh
            st = "on" if k == self.now else "hover" if k == over else "off"
            t = "control.segment.{}.".format(st)
            if st != "off":
                kit.rounded(g, x, y, cw, self.rh, theme.num("radius.small"), theme.rgba(t + "fill"), theme.rgba(t + "line"))
            ink = theme.rgba(t + "text")
            if self.pictures is None:
                kit.text(g, s, "note", ink, x + 9, y, cw - 12, self.rh)
                continue
            px = theme.num("icon.size.tool")
            self.picture(g, self.pictures.get(self.names[k]) or [], x + 0.5 * (cw - px), y + 5, px, ink)
            kit.text(g, s, "tool_key", ink, x, y + px + 6, cw, self.rh - px - 9, "center")
        if self.focus:
            kit.rounded(g, 0, 0, w, h, theme.num("radius.control"), None, theme.rgba("color.state.focus"), theme.pen("line.focus"))

    @staticmethod
    def picture(g, lines, x, y, size, rgba):
        k = size / 24.0
        p = drawing.Pen(kit.color(rgba), float(theme.num("icon.stroke") * max(k, 0.6)))
        p.LineCap, p.LineJoin = drawing.PenLineCap.Round, drawing.PenLineJoin.Round
        for line in lines:
            g.DrawLines(p, [drawing.PointF(float(x + a * k), float(y + b * k)) for a, b in line])

    def click(self, x, y):
        k = self.where(x, y)
        if k >= 0:
            self.fn(k)

    def _key(self, s, e):
        n = {forms.Keys.Left: -1, forms.Keys.Right: 1, forms.Keys.Up: -self.columns, forms.Keys.Down: self.columns}.get(e.Key)
        if n and self.on:
            e.Handled = True
            k = (self.now if self.now is not None else 0) + n
            if 0 <= k < len(self.labels):
                self.fn(k)


class Names(Grid):
    keyboard = False                            # an arrow key would start a command


class _Item(object):
    """What toolcard.Item is to a setting. use(value) hands a click to the command."""

    def __init__(self, o, use):
        self.o = o
        self.ctl = self.grid(o, use)
        self.control = kit.stack(kit.label(o.label, "section", "color.text.muted"), self.ctl.control, spacing=5)

    def load(self, o):
        self.o = o
        self.ctl.set(o.current())

    def focus(self):
        pass


class ToolsItem(_Item):
    @staticmethod
    def grid(o, use):
        from ..cmd import curvetools
        g = Grid(o.values, o.labels, o.current(), use, 5, 46, PICTURES)
        g.tips = [curvetools.tool(n).tip for n in o.values]
        return g


class NamesItem(_Item):
    @staticmethod
    def grid(o, use):
        return Names(o.values, o.labels, o.current(), use, 2, 28)
