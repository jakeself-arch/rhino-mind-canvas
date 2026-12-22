"""The toolbar at the bottom of the active view: one small window without a frame, drawn in one control.

It is a window of its own (not drawn into the view), so it costs nothing while the view turns, its clicks never
pick a point in a running command, and it works in the middle of one. follow() keeps it at the bottom of the
active view; it runs on Idle and compares four numbers unless the view moved."""

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino

from .. import enums, launch, theme, uicommands
from . import kit
from . import widgets as w

_open = {"bar": None}


class Bar(kit.Drawn):
    keyboard = False

    def __init__(self):
        super(Bar, self).__init__()
        self.size()
        self.tip = None

    def size(self):
        self.b, self.pad, self.gap = theme.num("size.tool"), theme.num("space.inside_floating"), theme.num("space.between_tools")
        self.tools = list(uicommands.TOOLBAR)
        self.search_w = 118.0
        n = len(self.tools)
        self.total = 2 * self.pad + n * self.b + n * self.gap + 9 + self.search_w
        self.control.Width, self.control.Height = int(self.total), int(self.b + 2 * self.pad)

    def left(self, i):
        return self.pad + i * (self.b + self.gap)

    def where(self, x, y):
        n = len(self.tools)
        for i in range(n):
            if self.left(i) <= x < self.left(i) + self.b:
                return i
        return n if x >= self.left(n) + 9 else -1

    def _move(self, s, e):
        super(Bar, self)._move(s, e)
        i = self.where(*self.at)
        if i != self.tip:
            self.tip = i
            n = len(self.tools)
            self.control.ToolTip = "" if i < 0 else "Search commands (Ctrl K)" if i == n else \
                "{} ({})".format(self.tools[i].name, self.tools[i].key) if self.tools[i].key else self.tools[i].name

    def paint(self, g, w, h):
        g.FillRectangle(kit.tok("color.surface.panel"), 0.0, 0.0, w, h)
        g.DrawRectangle(kit.pen(theme.rgba("color.line.floating")), 0.0, 0.0, w - 1, h - 1)
        on = launch.tool()
        over = self.where(*self.at) if self.hover else -2
        px = theme.num("icon.size.tool")
        for i, c in enumerate(self.tools):
            active = c.command == on or (on is None and c is uicommands.SELECT)
            st = "on" if active else "pressed" if over == i and self.down else "hover" if over == i else "normal"
            t = "control.tool.{}.".format(st)
            x, y = self.left(i), self.pad
            if st != "normal":
                kit.face(g, x, y, self.b, self.b, t[:-1])
            if not kit.icon(g, c.icon or "", x + 0.5 * (self.b - px) - 3, y + 0.5 * (self.b - px) - 4, px, theme.rgba(t + "text")):
                kit.text(g, c.key or c.name[:2], "name", theme.rgba(t + "text"), x, y, self.b, self.b, "center")
                continue
            kit.text(g, c.key, "tool_key", theme.rgba(t + "key"), x, y + self.b - 18, self.b - 8, 11, "right")     # inside the solid part of the face
        n = len(self.tools)
        x = self.left(n) + 4
        g.DrawLine(kit.pen(theme.rgba("color.line.floating")), float(x), float(self.pad + 9), float(x), float(h - self.pad - 9))
        x += 5
        if over == n:
            kit.face(g, x, self.pad, self.search_w, self.b, "control.tool.hover")
        ink = theme.rgba("control.tool.normal.text")
        kit.icon(g, "search", x + 9, self.pad + 0.5 * (self.b - 17), 17, ink)
        kit.text(g, "Search", "body", ink, x + 32, self.pad, 46, self.b)
        kit.rounded(g, x + 78, self.pad + 0.5 * (self.b - 18), 34, 18, theme.num("radius.small") * 0.8, None, theme.rgba("color.line.key_hint"))
        kit.text(g, "Ctrl K", "tool_key", theme.rgba("color.text.muted"), x + 78, self.pad + 0.5 * (self.b - 18), 34, 18, "center")

    def click(self, x, y):
        i = self.where(x, y)
        if i == len(self.tools):
            from . import search
            launch.stop()
            launch.later(search.open_search)
        elif i >= 0:
            launch.command(self.tools[i].command)


class Toolbar(object):
    def __init__(self):
        self.bar = Bar()
        self.at = None
        f = self.form = forms.Form()
        f.WindowStyle = enums.none(forms.WindowStyle)
        f.ShowInTaskbar = f.Resizable = f.Minimizable = f.Maximizable = False
        f.ShowActivated = False
        f.CanFocus = False
        f.BackgroundColor = kit.tok("color.surface.panel")
        f.Content = self.bar.control
        f.Owner = w.owner()
        launch.on_change("toolbar", self.bar.redraw)

    def follow(self):
        """Stay at the bottom of the active view."""
        doc = Rhino.RhinoDoc.ActiveDoc
        view = doc.Views.ActiveView if doc is not None else None
        if view is None:
            if self.form.Visible:
                self.form.Visible = False
            self.at = None
            return
        r = view.ScreenRectangle
        if self.bar.tools != uicommands.TOOLBAR:        # another module added its tool
            self.bar.size()
            self.at = None
        at = (r.Left, r.Top, r.Right, r.Bottom)
        if at == self.at:
            return
        self.at = at
        k = 1.0
        try:
            k = float(self.form.Screen.LogicalPixelSize) or 1.0     # Rhino answers in pixels, Eto places in points
        except Exception:
            pass
        x = 0.5 * (r.Left + r.Right) / k - 0.5 * self.bar.total
        y = r.Bottom / k - self.bar.control.Height - 14
        self.form.Location = drawing.Point(int(x), int(y))
        if not self.form.Visible:
            self.form.Show()
            self.form.Location = drawing.Point(int(x), int(y))

    def close(self):
        launch.on_change("toolbar", None)
        self.form.Close()


def show():
    if _open["bar"] is None:
        _open["bar"] = Toolbar()
    _open["bar"].at = None
    _open["bar"].follow()
    return _open["bar"]


def hide():
    t, _open["bar"] = _open["bar"], None
    if t is not None:
        t.close()


def is_open():
    return _open["bar"] is not None


def follow():
    if _open["bar"] is not None:
        _open["bar"].follow()
