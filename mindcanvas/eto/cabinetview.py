"""Paints the drawing instructions of cabinets/elevation.py with Eto: the elevation of the cabinet window
and the style tiles of the palette and the style window."""

import Eto.Drawing as drawing
import Eto.Forms as forms

from .. import enums
from ..cabinets import elevation, look


def _c(rgb):
    return drawing.Color.FromArgb(rgb[0], rgb[1], rgb[2], 255)


def _font(token, bold):
    """The design guide's font for a text style, or the system's when there is none."""
    f = look.font(token)
    if f is not None:
        for family in f[0]:
            try:
                return drawing.Font(family, float(f[1]), drawing.FontStyle.Bold if f[2] else enums.none(drawing.FontStyle))
            except Exception:
                continue
    return drawing.Font(drawing.SystemFont.Bold if bold else drawing.SystemFont.Default, 8)


class _Tools(object):
    """Pens, fonts and colors of one paint, each made once."""

    def __init__(self):
        self.pens = {}
        self.fonts = {False: _font("note", False), True: _font("canvas_number", True)}

    def pen(self, rgb, width, dash):
        k = (rgb, width, dash)
        if k not in self.pens:
            p = drawing.Pen(_c(rgb), float(width))
            if dash:
                p.DashStyle = drawing.DashStyles.Dash
            self.pens[k] = p
        return self.pens[k]


def paint(g, ops):
    t = _Tools()
    for op in ops:
        if op[0] == "rect":
            _, x, y, w, h, fill, line, width, dash = op
            if fill is not None and w > 0 and h > 0:
                g.FillRectangle(_c(fill), float(x), float(y), float(w), float(h))
            if line is not None:
                g.DrawRectangle(t.pen(line, width, dash), float(x), float(y), float(w), float(h))
        elif op[0] == "line":
            _, x1, y1, x2, y2, color, width, dash = op
            g.DrawLine(t.pen(color, width, dash), float(x1), float(y1), float(x2), float(y2))
        else:
            _, x, y, text, color, align, bold = op
            f = t.fonts[bool(bold)]
            if align != "left":
                w = g.MeasureString(f, text).Width
                x -= w if align == "right" else 0.5 * w
            g.DrawText(f, _c(color), float(x), float(y), text)


def tile(g, lib, name, width, height):
    """A cabinet style's picture (eto/tiles.py)."""
    d = lib.assembly(name)
    m = lib.data["materials"].get(d.get("front_material")) or {}
    paint(g, elevation.style_picture(d, m.get("color"), width, height))


class ElevationView(object):
    """An Eto Drawable over an elevation.Controller. changed(edited) after each event that changed the
    picture; width_clicked() when a width was clicked."""

    def __init__(self, ctl, changed, width_clicked, width=960, height=420):
        self.ctl, self.changed, self.width_clicked = ctl, changed, width_clicked
        self.control = d = forms.Drawable()
        d.Size = drawing.Size(width, height)
        d.CanFocus = True
        d.Paint += self._paint
        d.SizeChanged += self._resized
        d.MouseDown += self._down
        d.MouseMove += self._move
        d.MouseUp += self._up
        d.MouseLeave += self._leave
        d.KeyDown += self._key

    def redraw(self):
        self.control.Invalidate()

    def _paint(self, sender, e):
        try:
            paint(e.Graphics, elevation.picture(self.ctl))
        except Exception as ex:
            print("Mind Canvas cabinet window: {}".format(ex))

    def _resized(self, sender, e):
        s = self.control.Size
        self.ctl.resize(s.Width, s.Height)
        self.redraw()

    def _down(self, sender, e):
        self.control.Focus()
        if e.Buttons != forms.MouseButtons.Primary:
            return
        what = self.ctl.mouse_down(e.Location.X, e.Location.Y)
        self.changed(False)
        if what == "width":
            self.width_clicked()

    def _move(self, sender, e):
        if self.ctl.mouse_move(e.Location.X, e.Location.Y, e.Modifiers.HasFlag(forms.Keys.Shift)):
            self.redraw()

    def _up(self, sender, e):
        self.changed(self.ctl.mouse_up(e.Location.X, e.Location.Y))

    def _leave(self, sender, e):
        self.ctl.hover = None
        self.redraw()

    def _key(self, sender, e):
        c, k = self.ctl, e.Key
        ctrl = e.Modifiers.HasFlag(forms.Keys.Control)
        edited = False
        if ctrl and k == forms.Keys.Z:
            edited = c.undo()
        elif ctrl and k == forms.Keys.Y:
            edited = c.redo()
        elif k == forms.Keys.Delete or k == forms.Keys.Backspace:
            edited = c.remove()
        elif k == forms.Keys.Left:
            c.step(-1)
        elif k == forms.Keys.Right:
            c.step(1)
        elif k == forms.Keys.Escape:
            c.cancel()
            c.select(None)
        elif k == forms.Keys.Enter:
            self.width_clicked()
        else:
            return
        e.Handled = True
        self.changed(edited)
