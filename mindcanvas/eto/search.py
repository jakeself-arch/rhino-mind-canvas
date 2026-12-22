"""The command search (Ctrl+K, MCSearch): type a few letters, Enter runs the top match, arrows choose another,
Esc closes. Everything it finds comes from uicommands."""

import os

import Eto.Drawing as drawing
import Eto.Forms as forms
import Rhino

from .. import enums, launch, library, theme, uicommands
from . import kit
from . import widgets as w

ROWS = 8
_open = {"box": None}


def installed():
    folder = os.path.join(library.ROOT, "commands")
    try:
        return [f[:-3] for f in os.listdir(folder) if f.startswith("MC") and f.endswith(".py")]
    except OSError:
        return []


class Results(kit.Drawn):
    """The matches, drawn in one control."""

    keyboard = False

    def __init__(self, owner):
        self.rh = theme.num("size.search_row")
        super(Results, self).__init__(theme.num("size.search_width"), self.rh * ROWS)
        self.owner = owner

    def where(self, x, y):
        return self.owner.top + int(y / self.rh)

    def paint(self, g, w, h):
        o = self.owner
        if not o.found:
            kit.text(g, "No command matches that.", "body", theme.rgba("color.text.muted"), 16, 0, w - 32, self.rh)
            return
        for i, c in enumerate(o.found[o.top:o.top + ROWS]):
            y, on = i * self.rh, o.top + i == o.index
            if on:
                kit.rounded(g, 6, y + 1, w - 12, self.rh - 2, theme.num("radius.control"), theme.rgba("color.surface.hover"))
            kw = 0.0
            if c.key:
                kw = g.MeasureString(kit.font("key"), c.key).Width + 12
                kh = theme.num("size.key_hint") + 2
                kit.rounded(g, w - 16 - kw, y + 0.5 * (self.rh - kh), kw, kh, theme.num("radius.small") * 0.8, None, theme.rgba("color.line.key_hint"))
                kit.text(g, c.key, "key", theme.rgba("color.text.secondary"), w - 16 - kw, y + 0.5 * (self.rh - kh), kw, kh, "center")
            tw = w - 44 - kw
            kit.text(g, c.name, "body_strong", theme.rgba("color.text.primary"), 16, y + 4, tw, 20)
            kit.text(g, c.about, "note", theme.rgba("color.text.muted"), 16, y + 23, tw, 18)

    def _move(self, s, e):
        i = self.where(float(e.Location.X), float(e.Location.Y))
        if i != self.owner.index and 0 <= i < len(self.owner.found):
            self.owner.index = i
            self.redraw()

    def click(self, x, y):
        self.owner.run(self.where(x, y))


class Search(object):
    def __init__(self):
        self.commands = installed()
        self.found, self.index, self.top, self.done = [], 0, 0, False
        self.results = Results(self)
        b = self.box = forms.TextBox()
        b.ShowBorder = False
        b.Font = kit.font("search")
        b.BackgroundColor, b.TextColor = kit.tok("color.surface.panel"), kit.tok("color.text.primary")
        b.PlaceholderText = "Search walls, openings, dimensions..."
        b.TextChanged += lambda s, e: self.refresh()
        b.KeyDown += self._key
        head = forms.Panel()
        head.Padding = drawing.Padding(16, 12, 16, 8)
        head.Content = b
        foot = forms.Panel()
        foot.Padding = drawing.Padding(16, 4, 16, 10)
        foot.Content = kit.label("Enter runs the marked command. The letters on the right are its short name.", "note", "color.text.muted")
        self.form = forms.Form()
        self.form.WindowStyle = enums.none(forms.WindowStyle)
        self.form.ShowInTaskbar = self.form.Resizable = False
        self.form.BackgroundColor = kit.tok("color.surface.panel")
        frame = forms.Drawable()
        frame.Padding = drawing.Padding(1)
        frame.Content = kit.stack(head, kit.divider(), self.results.control, kit.divider(), foot, spacing=0)
        frame.Paint += lambda s, e: e.Graphics.DrawRectangle(kit.pen(theme.rgba("color.line.divider")), 0.0, 0.0, frame.Width - 1.0, frame.Height - 1.0)
        self.form.Content = frame
        self.form.Shown += lambda s, e: b.Focus()
        self.form.LostFocus += lambda s, e: launch.later(self.close)
        self.form.Closed += lambda s, e: _open.update(box=None)
        self.refresh()

    def refresh(self):
        self.found = uicommands.search(self.box.Text or "", self.commands, launch.recent())
        self.index = self.top = 0
        self.results.redraw()

    def _step(self, n):
        self.index = max(0, min(len(self.found) - 1, self.index + n))
        if self.index < self.top:
            self.top = self.index
        elif self.index >= self.top + ROWS:
            self.top = self.index - ROWS + 1
        self.results.redraw()

    def _key(self, s, e):
        K = forms.Keys
        if e.Key == K.Escape:
            e.Handled = True
            self.close()
        elif e.Key == K.Enter:
            e.Handled = True
            self.run(self.index)
        elif e.Key in (K.Down, K.Up, K.PageDown, K.PageUp):
            e.Handled = True
            self._step({K.Down: 1, K.Up: -1, K.PageDown: ROWS, K.PageUp: -ROWS}[e.Key])

    def run(self, i):
        if not 0 <= i < len(self.found):
            return
        name = self.found[i].command
        self.close()
        launch.command(name)

    def close(self):
        if not self.done:
            self.done = True
            self.form.Close()

    def show(self):
        self.form.Owner = w.owner()
        try:
            r = self.form.Owner.Bounds
            self.form.Location = drawing.Point(int(r.X + 0.5 * (r.Width - theme.num("size.search_width"))), int(r.Y + 0.16 * r.Height))
        except Exception:
            pass
        self.form.Show()


def open_search():
    b = _open["box"]
    if b is not None:
        b.close()
    b = _open["box"] = Search()
    b.show()
    return b


def close():
    if _open["box"] is not None:
        _open["box"].close()
