"""Tools to draw with, side by side in the panel: a picture and a name, one click for each (ask.py options with look="tools"
or look="names"). They sit on the same track and use the same colors as the segments (kit.Segments).

    ToolsItem    5 beside each other, with pictures (the curve tools of MCDrawWall)
    NamesItem    2 beside each other, names only (Rhino's curve commands)

The pictures are icons of the design guide (design/tokens.json, icon.path)."""

import math

import Eto.Forms as forms

from .. import theme
from . import kit


# the design guide's icon for each tool (cmd/curvetools.py)
ICONS = {"Lines": "lines", "Arc": "arc", "Circle": "circle", "Ellipse": "ellipse", "Rectangle": "rectangle", "Polygon": "polygon",
         "Smooth": "smooth", "Control": "control_curve", "Pick": "pick_curve", "Rhino": "rhino_curve"}


class Grid(kit.Drawn):
    """Cells in columns, the current one marked. now: its place, None for none."""

    def __init__(self, names, labels, now, fn, columns, row, icons=None):
        self.columns, self.rh = columns, row
        self.rows = int(math.ceil(len(labels) / float(columns)))
        super(Grid, self).__init__(None, self.rows * row + 2 * theme.num("size.segment_inset"))
        self.names, self.labels, self.now, self.fn, self.icons = names, labels, now, fn, icons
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
            if self.icons is None:
                kit.text(g, s, "note", ink, x + 9, y, cw - 12, self.rh)
                continue
            px = theme.num("icon.size.tool")
            kit.icon(g, self.icons[self.names[k]], x + 0.5 * (cw - px), y + 5, px, ink)
            kit.text(g, s, "tool_key", ink, x, y + px + 6, cw, self.rh - px - 9, "center")
        if self.focus:
            kit.rounded(g, 0, 0, w, h, theme.num("radius.control"), None, theme.rgba("color.state.focus"), theme.pen("line.focus"))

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
        g = Grid(o.values, o.labels, o.current(), use, 5, 46, ICONS)
        g.tips = [curvetools.tool(n).tip for n in o.values]
        return g


class NamesItem(_Item):
    @staticmethod
    def grid(o, use):
        return Names(o.values, o.labels, o.current(), use, 2, 28)
