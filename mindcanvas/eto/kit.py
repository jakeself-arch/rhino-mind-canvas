"""The UI's own controls, drawn from the theme (theme.py): buttons, segments, tabs, check boxes, style rows,
text fields. They are light on purpose: one Drawable each, repainted only when their state changes.

    Button(text, fn)            .set_text, .enabled
    Icon(name, fn, tip)         a square button with an icon
    Segments([(value, text)], value, fn)
    Tabs([(value, text)], value, fn)
    Check(text, on, fn)
    Field(read, write)          a text box: Enter or leaving it commits (then on_enter()), Esc puts the value back, a value
                                that can't be used keeps the text, outlines the box and shows why
    StyleRow(...)               swatch, name, one fact, badge
    label(text, style, color, wrap)      divider()      rows(...)      row(...)

Every callback runs inside `run`, so an error becomes a sentence in the panel instead of a dialog.
"""

import Eto.Drawing as drawing
import Eto.Forms as forms

from .. import enums, theme

_fonts, _colors = {}, {}
FIELD = 118              # width of a text box in the panel


def color(rgba):
    if rgba is None:
        return None
    k = tuple(rgba) + ((255,) if len(rgba) == 3 else ())
    if k not in _colors:
        _colors[k] = drawing.Color.FromArgb(int(k[0]), int(k[1]), int(k[2]), int(k[3]))
    return _colors[k]


def tok(name):
    return color(theme.rgba(name))


def font(style):
    if style not in _fonts:
        f = theme.font(style)
        made = None
        for fam in f.families:
            try:
                family = drawing.FontFamily(fam)
                if f.strong:
                    for face in family.Typefaces:
                        if str(face.Name).lower().replace(" ", "") == f.face.lower().replace(" ", ""):
                            made = drawing.Font(face, f.pt)
                            break
                made = made or drawing.Font(family, f.pt, drawing.FontStyle.Bold if f.strong else enums.none(drawing.FontStyle))
                break
            except Exception:
                continue
        _fonts[style] = made or drawing.Font(drawing.SystemFont.Bold if f.strong else drawing.SystemFont.Default, f.pt)
    return _fonts[style]


def forget():
    """After the theme changed."""
    _fonts.clear()
    _colors.clear()
    _faces.clear()


def pen(rgba, spec=1.0):
    width, pattern = spec if isinstance(spec, tuple) else (spec, ())
    p = drawing.Pen(color(rgba), float(width))
    if pattern:
        p.DashStyle = drawing.DashStyle(0.0, *[max(0.1, v / width) for v in pattern])
    return p


def rounded(g, x, y, w, h, r, fill=None, line=None, spec=1.0):
    """A plate; the line is drawn inside the rectangle."""
    width = spec[0] if isinstance(spec, tuple) else spec
    i = 0.5 * width if line is not None else 0.0
    path = drawing.GraphicsPath.GetRoundRect(drawing.RectangleF(x + i, y + i, w - 2 * i, h - 2 * i), float(max(0.0, r - i)))
    if fill is not None:
        g.FillPath(color(fill), path)
    if line is not None:
        g.DrawPath(pen(line, spec), path)


_faces = {}


def face(g, x, y, w, h, token):
    """The body of a button-like control in one of its states ("control.button.hover"): a solid middle that runs
    out in dots toward the edges. Drawn once per state, size and screen scale, then the picture is reused. The
    whole rectangle takes the click."""
    k = _scale[0]
    key = (token, int(w), int(h), k)
    if key not in _faces:
        if len(_faces) > 200:
            _faces.clear()
        f = theme.face(token, w, h)
        b = None
        if f is not None:
            b = drawing.Bitmap(int(round(w * k)), int(round(h * k)), drawing.PixelFormat.Format32bppRgba)
            bg = drawing.Graphics(b)
            try:
                bg.AntiAlias = True
                bg.ScaleTransform(float(k), float(k))
                c = color(f.rgb)
                sx, sy = f.solid
                bg.FillRectangle(c, float(0.5 * w - sx), float(0.5 * h - sy), float(2 * sx), float(2 * sy))
                for dx, dy, r in f.dots:
                    bg.FillEllipse(c, float(0.5 * w + dx - r), float(0.5 * h + dy - r), float(2 * r), float(2 * r))
            finally:
                bg.Dispose()
        _faces[key] = b
    if _faces[key] is not None:
        g.DrawImage(_faces[key], float(x), float(y), float(int(w)), float(int(h)))


_scale = [1.0]


def screen_scale(control):
    """Pictures are made for the screen the control is on, so they stay sharp at 150%."""
    try:
        _scale[0] = float(control.ParentWindow.Screen.LogicalPixelSize) or 1.0
    except Exception:
        _scale[0] = 1.0


def underline(g, s, style, rgba, w, h):
    """Keyboard focus: a line under the label."""
    if rgba is not None:
        m = g.MeasureString(font(style), s)
        tw = min(m.Width, w - 8)
        g.FillRectangle(color(rgba), float(0.5 * (w - tw)), float(0.5 * (h + m.Height)), float(tw), 2.0)


def icon(g, name, x, y, size, rgba, stroke=None):
    """An icon in a square; False when the theme has no such icon."""
    try:
        strokes = theme.icon(name)
    except theme.ThemeError:
        return False
    k = size / 24.0
    p = drawing.Pen(color(rgba), float((stroke or theme.num("icon.stroke")) * max(k, 0.6)))
    p.LineCap = drawing.PenLineCap.Round
    p.LineJoin = drawing.PenLineJoin.Round
    for st in strokes:
        g.DrawLines(p, [drawing.PointF(float(x + a * k), float(y + b * k)) for a, b in st])
    return True


def text(g, s, style, rgba, x, y, w, h, align="left"):
    """One line inside a box, cut with ... when it is too long. Returns its width."""
    f = font(style)
    m = g.MeasureString(f, s)
    if m.Width > w + 0.5:
        while len(s) > 1 and m.Width > w:
            s = s[:-1]
            m = g.MeasureString(f, s + "\u2026")
        s += "\u2026"
    tx = x if align == "left" else (x + w - m.Width if align == "right" else x + 0.5 * (w - m.Width))
    g.DrawText(f, color(rgba), float(tx), float(y + 0.5 * (h - m.Height)), s)
    return m.Width


# -- plain pieces -----------------------------------------------------------------------------------------
def label(s, style="body", tone="color.text.primary", wrap=0, align=None):
    c = forms.Label()
    f = theme.font(style)
    c.Text = s.upper() if f.capitals else s
    c.Font, c.TextColor = font(style), tok(tone)
    c.VerticalAlignment = forms.VerticalAlignment.Center
    if wrap:
        c.Wrap = forms.WrapMode.Word
        c.Width = int(wrap)
        c.VerticalAlignment = forms.VerticalAlignment.Top
    if align == "right":
        c.TextAlignment = forms.TextAlignment.Right
    return c


def divider():
    d = forms.Drawable()
    d.Height = 3

    def paint(s, e):
        e.Graphics.DrawLine(pen(theme.rgba("color.line.divider"), theme.pen("line.divider")), 0.0, 1.0, float(d.Width), 1.0)
    d.Paint += paint
    return d


def stack(*items, spacing="space.between_controls", padding=0):
    """Controls above each other, each as wide as the panel (None: the rest of the height)."""
    t = forms.TableLayout()
    gap = int(theme.num(spacing)) if isinstance(spacing, str) else int(spacing)
    t.Spacing = drawing.Size(0, gap)
    t.Padding = padding if isinstance(padding, drawing.Padding) else drawing.Padding(int(padding))
    for c in items:
        r = forms.TableRow()
        r.ScaleHeight = c is None
        if c is not None:
            r.Cells.Add(forms.TableCell(c, True))
        t.Rows.Add(r)
    return t


def row(*items, spacing="space.between_rows"):
    """Controls beside each other; (control, True) takes the free width."""
    t = forms.TableLayout()
    t.Spacing = drawing.Size(int(theme.num(spacing)) if isinstance(spacing, str) else int(spacing), 0)
    r = forms.TableRow()
    for c in items:
        c, wide = c if isinstance(c, tuple) else (c, False)
        r.Cells.Add(forms.TableCell(c, wide))
    t.Rows.Add(r)
    return t


def named(name, control):
    """A setting: its name on the left, its box on the right."""
    return row((label(name), True), control)


# -- drawn controls ------------------------------------------------------------------------------------------
class Drawn(object):
    """A Drawable with a hover and a pressed state. Subclasses paint(g, w, h) and click(x, y)."""

    keyboard = True

    def __init__(self, width=None, height=None, tip=None):
        self.hover = self.down = self.focus = False
        self.at = (0.0, 0.0)
        self.on = True
        c = self.control = forms.Drawable()
        if width:
            c.Width = int(width)
        if height:
            c.Height = int(height)
        if tip:
            c.ToolTip = tip
        c.CanFocus = self.keyboard
        c.Paint += self._paint
        c.MouseEnter += lambda s, e: self._set(hover=True)
        c.MouseLeave += lambda s, e: self._set(hover=False, down=False)
        c.MouseMove += self._move
        c.MouseDown += self._press
        c.MouseUp += self._release
        c.GotFocus += lambda s, e: self._set(focus=True)
        c.LostFocus += lambda s, e: self._set(focus=False)
        c.KeyDown += self._key

    def _set(self, **kw):
        if any(getattr(self, k) != v for k, v in kw.items()):
            for k, v in kw.items():
                setattr(self, k, v)
            self.control.Invalidate()

    def redraw(self):
        self.control.Invalidate()

    def enable(self, on):
        self._set(on=bool(on))

    def _paint(self, s, e):
        w, h = self.control.Width, self.control.Height
        try:
            screen_scale(self.control)
            self.paint(e.Graphics, float(w), float(h))
        except Exception as ex:
            print("Mind Canvas panel (drawing {}): {}".format(type(self).__name__, ex))

    def _move(self, s, e):
        old, self.at = self.where(*self.at), (float(e.Location.X), float(e.Location.Y))
        if self.where(*self.at) != old:
            self.redraw()

    def where(self, x, y):
        """Which part of the control a point is in (the hover repaints when it changes)."""
        return 0

    def _press(self, s, e):
        if e.Buttons == forms.MouseButtons.Primary and self.on:
            self.at = (float(e.Location.X), float(e.Location.Y))
            self._set(down=True)
            e.Handled = True

    def _release(self, s, e):
        if self.down:
            self._set(down=False)
            x, y = float(e.Location.X), float(e.Location.Y)
            if self.on and 0 <= x <= self.control.Width and 0 <= y <= self.control.Height:
                e.Handled = True
                self.click(x, y)

    def _key(self, s, e):
        if self.on and e.Key in (forms.Keys.Space, forms.Keys.Enter):
            e.Handled = True
            self.click(0.5 * self.control.Width, 0.5 * self.control.Height)

    def click(self, x, y):
        pass

    def state(self):
        return "disabled" if not self.on else "pressed" if self.down else "hover" if self.hover else "focus" if self.focus else "normal"


class Button(Drawn):
    """add: puts something into a list (a plus in front, strong text)."""

    def __init__(self, s, fn, width=None, tip=None, danger=False, add=False, strong=False, icon=None):
        super(Button, self).__init__(width, theme.num("size.control"), tip)
        self.text, self.fn, self.danger = s, fn, danger
        self.strong, self.icon = strong or add, "add" if add else icon

    def set_text(self, s):
        if s != self.text:
            self.text = s
            self.redraw()

    def paint(self, g, w, h):
        kind, st = "button", self.state()
        if self.danger and st in ("normal", "hover"):
            kind = "button_danger"
        t = "control.{}.{}".format(kind, st)
        face(g, 0, 0, w, h, t)
        ink, style = theme.rgba(t + ".text"), "body_strong" if self.strong else "body"
        d = theme.num("icon.size.small") + theme.num("space.icon_to_text") if self.icon else 0.0
        tw = min(g.MeasureString(font(style), self.text).Width, w - 16 - d)
        x = 0.5 * (w - tw - d)
        if self.icon:
            px = theme.num("icon.size.small")
            icon(g, self.icon, x, 0.5 * (h - px), px, ink)
        text(g, self.text, style, ink, x + d, 0, tw + 1, h)
        if st == "focus":
            underline(g, self.text, style, theme.rgba(t + ".underline"), w, h)

    def click(self, x, y):
        self.fn()


class Icon(Drawn):
    """framed: shows its face at rest too."""

    def __init__(self, name, fn, tip=None, size=None, framed=True, small=False):
        d = size or theme.num("size.control")
        super(Icon, self).__init__(d, theme.num("size.control"), tip)
        self.name, self.fn, self.framed = name, fn, framed
        self.px = theme.num("icon.size.small" if small else "icon.size.control")

    def paint(self, g, w, h):
        t = "control.button.{}".format(self.state())
        if self.framed or self.state() != "normal":
            face(g, 0, 0, w, h, t)
        ink = theme.rgba(t + ".text")
        icon(g, self.name, 0.5 * (w - self.px), 0.5 * (h - self.px), self.px, ink)
        if self.focus and self.state() == "focus":
            g.FillRectangle(color(theme.rgba(t + ".underline")), float(0.5 * (w - self.px)), float(0.5 * (h + self.px) + 2), float(self.px), 2.0)

    def click(self, x, y):
        self.fn()


class Segments(Drawn):
    """One choice out of a few, side by side."""

    def __init__(self, options, value, fn, width=None):
        super(Segments, self).__init__(width, theme.num("size.segment") + 2 * theme.num("size.segment_inset"))
        self.options, self.value, self.fn = list(options), value, fn

    def set(self, value):
        if value != self.value:
            self.value = value
            self.redraw()

    def where(self, x, y):
        n = len(self.options)
        return min(n - 1, max(0, int(x / max(1.0, self.control.Width) * n)))

    def paint(self, g, w, h):
        i = theme.num("size.segment_inset")
        rounded(g, 0, 0, w, h, theme.num("radius.control"), theme.rgba("color.surface.track"))
        n = len(self.options)
        cw = (w - 2 * i) / n
        over = self.where(*self.at) if self.hover else -1
        for k, (v, s) in enumerate(self.options):
            st = "on" if v == self.value else "hover" if k == over else "off"
            t = "control.segment.{}.".format(st)
            if st != "off":
                rounded(g, i + k * cw, i, cw, h - 2 * i, theme.num("radius.small"), theme.rgba(t + "fill"), theme.rgba(t + "line"))
            text(g, s, "note", theme.rgba(t + "text"), i + k * cw + 3, i, cw - 6, h - 2 * i, "center")
        if self.focus:
            rounded(g, 0, 0, w, h, theme.num("radius.control"), None, theme.rgba("color.state.focus"), theme.pen("line.focus"))

    def click(self, x, y):
        v = self.options[self.where(x, y)][0]
        if v != self.value:
            self.fn(v)

    def _key(self, s, e):
        step = {forms.Keys.Left: -1, forms.Keys.Right: 1}.get(e.Key)
        if step and self.on:
            e.Handled = True
            vs = [v for v, _ in self.options]
            i = (vs.index(self.value) if self.value in vs else 0) + step
            if 0 <= i < len(vs):
                self.fn(vs[i])


class Tabs(Drawn):
    def __init__(self, options, value, fn):
        super(Tabs, self).__init__(None, theme.num("size.tab"))
        self.options, self.value, self.fn = list(options), value, fn
        self.boxes = []

    def set(self, value):
        if value != self.value:
            self.value = value
            self.redraw()

    def where(self, x, y):
        for i, (a, b) in enumerate(self.boxes):
            if a <= x <= b:
                return i
        return -1

    def paint(self, g, w, h):
        g.DrawLine(pen(theme.rgba("color.line.divider"), theme.pen("line.divider")), 0.0, h - 1.0, w, h - 1.0)
        x, over = 4.0, self.where(*self.at) if self.hover else -1
        boxes = []
        for i, (v, s) in enumerate(self.options):
            st = "on" if v == self.value else "hover" if i == over else "normal"
            style = "body_strong" if theme.get("control.tab.{}.weight".format(st)) == "strong" else "body"
            tw = g.MeasureString(font("body_strong"), s).Width + 24
            text(g, s, style, theme.rgba("control.tab.{}.text".format(st)), x, 0, tw, h - 2, "center")
            mark = theme.rgba("control.tab.{}.mark".format(st))
            if mark is not None:
                m = theme.num("size.tab_mark")
                g.FillRectangle(color(mark), float(x), float(h - m), float(tw), float(m))
            boxes.append((x, x + tw))
            x += tw + 2
        self.boxes = boxes

    def click(self, x, y):
        i = self.where(x, y)
        if i >= 0 and self.options[i][0] != self.value:
            self.fn(self.options[i][0])


class Check(Drawn):
    def __init__(self, s, value, fn):
        super(Check, self).__init__(None, theme.num("size.segment"))
        self.text, self.value, self.fn = s, value, fn

    def set(self, value):
        if value != self.value:
            self.value = value
            self.redraw()

    def paint(self, g, w, h):
        b = theme.num("size.checkbox")
        y = 0.5 * (h - b)
        t = "control.checkbox.{}.".format("on" if self.value else "off")
        rounded(g, 0, y, b, b, theme.num("radius.small") * 0.7, theme.rgba(t + "fill"),
                theme.rgba("color.state.focus") if self.focus else theme.rgba(t + "line"))
        if self.value is None:                                          # they differ
            g.FillRectangle(tok("color.text.muted"), 5.0, float(y + 0.5 * b - 1), float(b - 10), 2.0)
        elif self.value:
            icon(g, "check", 1, y + 1, b - 2, theme.rgba(t + "check"), 2.6)
        text(g, self.text, "body", theme.rgba("color.text.primary" if self.on else "color.text.disabled"),
             b + theme.num("space.icon_to_text"), 0, w - b - 8, h)

    def click(self, x, y):
        self.fn(not self.value)


class Choice(Drawn):
    """A closed list: the current value, a click opens the choices as a menu."""

    def __init__(self, options, value, fn, width=None):
        super(Choice, self).__init__(width, theme.num("size.control"))
        self.options, self.value, self.fn = list(options), value, fn
        self.menu = None

    def set(self, options, value):
        if value != self.value or list(options) != self.options:
            self.options, self.value = list(options), value
            self.control.ToolTip = self.shown()
            self.redraw()

    def shown(self):
        return dict(self.options).get(self.value, "(varies)" if self.value is None else str(self.value))

    def paint(self, g, w, h):
        t = "control.field.{}.".format(self.state() if self.state() in ("hover", "focus", "disabled") else "normal")
        rounded(g, 0, 0, w, h, theme.num("radius.control"), theme.rgba(t + "fill"), theme.rgba(t + "line"),
                theme.pen("line.focus" if self.focus else "line.control"))
        s = theme.num("icon.size.small")
        text(g, self.shown(), "body", theme.rgba(t + "text" if self.value is not None else "color.text.muted"), 9, 0, w - s - 20, h)
        icon(g, "open", w - s - 7, 0.5 * (h - s), s, theme.rgba("color.text.muted"))

    def click(self, x, y):
        self.menu = popup(self.control, [(s, "", (lambda v=v: self._pick(v)), v == self.value, False) for v, s in self.options])

    def _pick(self, v):
        if v != self.value:
            self.fn(v)


def popup(control, items):
    """A menu under a control. items: (text, key hint, fn, checked, danger); None is a line."""
    m = forms.ContextMenu()
    for it in items:
        if it is None:
            m.Items.Add(forms.SeparatorMenuItem())
            continue
        s, key, fn, checked, danger = it
        item = forms.CheckMenuItem() if checked else forms.ButtonMenuItem()
        item.Text = "{}     {}".format(s, key).replace("&", "&&") if key else s.replace("&", "&&")
        if checked:
            item.Checked = True
        item.Click += (lambda sender, e, f=fn: f())
        m.Items.Add(item)
    m.Show(control) if control is not None else m.Show()
    return m


class Field(object):
    """A text box on a drawn plate. read() -> the text to show (None: they differ); write(text) uses it and
    raises with a sentence when it can't."""

    def __init__(self, read, write, width=None, height=None, hint="", align="right", on_text=None):
        self.read, self.write, self.on_text = read, write, on_text
        self.loaded, self.error, self.busy = "", None, False
        self.hint, self.on_enter = hint, None
        self.width, self.height = FIELD if width is None else width, height or theme.num("size.control")
        b = self.box = forms.TextBox()
        b.ShowBorder = False
        b.Font, b.TextColor = font("body"), tok("control.field.normal.text")
        b.BackgroundColor = tok("control.field.normal.fill")
        b.TextAlignment = forms.TextAlignment.Right if align == "right" else forms.TextAlignment.Left
        self.focus = False
        self.plate = forms.Drawable()
        self.plate.Height = int(self.height)
        if self.width > 0:
            self.plate.Width = int(self.width)
        pad = theme.num("space.inside_field")
        self.plate.Padding = drawing.Padding(int(pad), int(max(2, 0.5 * (self.height - 22))), int(pad), 2)
        self.plate.Content = b
        self.plate.Paint += self._paint
        b.GotFocus += lambda s, e: self._focus(True)
        b.LostFocus += lambda s, e: self._focus(False)
        b.KeyDown += self._key
        b.TextChanged += self._typed
        self.note = label("", "note", "control.field.error.note", wrap=240)
        self.note.Visible = False
        self.control = self.plate

    def _paint(self, s, e):
        st = "error" if self.error else "focus" if self.focus else "normal"
        rounded(e.Graphics, 0, 0, self.plate.Width, self.plate.Height, theme.num("radius.control"),
                theme.rgba("control.field.{}.fill".format(st)), theme.rgba("control.field.{}.line".format(st)),
                theme.pen({"error": "line.error", "focus": "line.focus"}.get(st, "line.control")))

    def load(self):
        if self.focus and self.box.Text != self.loaded:
            return                              # never wipe what is being typed
        v = self.read()
        self.busy = True
        try:
            self.loaded = "" if v is None else v
            self.box.PlaceholderText = "(varies)" if v is None else self.hint
            self.box.Text = self.loaded
        finally:
            self.busy = False
        self._error(None)

    def _error(self, msg):
        if msg != self.error:
            self.error = msg
            self.note.Text = msg or ""
            self.note.Visible = bool(msg)
            self.plate.Invalidate()

    def _focus(self, on):
        self.focus = on
        self.plate.Invalidate()
        if on:
            self.box.SelectAll()
        else:
            self.commit(leaving=True)

    def _typed(self, s, e):
        if not self.busy:
            self._error(None)
            if self.on_text is not None:
                self.on_text(self.box.Text)

    def _key(self, s, e):
        if e.Key == forms.Keys.Enter:
            e.Handled = True
            self.commit()
            if not self.error:
                self.box.SelectAll()
                if self.on_enter is not None:
                    self.on_enter()
        elif e.Key == forms.Keys.Escape:
            e.Handled = True
            self.busy = True
            self.box.Text = self.loaded
            self.busy = False
            self._error(None)
            self.box.SelectAll()

    def commit(self, leaving=False):
        t = self.box.Text.strip()
        if self.busy or t == self.loaded or (not t and leaving):
            return
        self.busy = True
        try:
            self.write(t)
        except Exception as ex:
            self.busy = False
            self._error(str(ex))
            return
        self.busy = False
        self._error(None)


class SearchField(object):
    """The box of a search: the icon on the left; on the right the key that opens the search from anywhere, or a cross that
    empties the box. typed(text) at every letter; keys(key) gets the arrows, Enter and Escape and says whether it used them."""

    def __init__(self, hint, key, typed, keys):
        self.key, self.typed, self.keys, self.on = key, typed, keys, False
        b = self.box = forms.TextBox()
        b.ShowBorder = False
        b.Font, b.TextColor = font("body"), tok("control.field.normal.text")
        b.BackgroundColor, b.PlaceholderText = tok("control.field.normal.fill"), hint
        self.control = c = forms.Drawable()
        h = theme.num("size.control")
        c.Height = int(h)
        c.Padding = drawing.Padding(32, int(max(2, 0.5 * (h - 22))), 50, 2)
        c.Content = b
        c.Paint += self._paint
        c.MouseUp += self._click
        b.GotFocus += lambda s, e: self._focus(True)
        b.LostFocus += lambda s, e: self._focus(False)
        b.TextChanged += self._typed
        b.KeyDown += self._key

    def text(self):
        return (self.box.Text or "").strip()

    def clear(self):
        if self.box.Text:
            self.box.Text = ""

    def focus(self):
        self.box.Focus()
        self.box.SelectAll()

    def _focus(self, on):
        self.on = on
        self.control.Invalidate()

    def _typed(self, s, e):
        self.control.Invalidate()
        self.typed(self.text())

    def _key(self, s, e):
        if self.keys(e.Key):
            e.Handled = True

    def _click(self, s, e):
        if float(e.Location.X) > self.control.Width - 32:
            self.clear()
        self.box.Focus()

    def _paint(self, s, e):
        g, w, h = e.Graphics, float(self.control.Width), float(self.control.Height)
        t = "control.field.{}.".format("focus" if self.on else "normal")
        rounded(g, 0, 0, w, h, theme.num("radius.control"), theme.rgba(t + "fill"), theme.rgba(t + "line"), theme.pen("line.focus" if self.on else "line.control"))
        px, muted = theme.num("icon.size.control"), theme.rgba("color.text.muted")
        icon(g, "search", 9, 0.5 * (h - px), px, muted)
        if self.text():
            px = theme.num("icon.size.small")
            icon(g, "close", w - px - 10, 0.5 * (h - px), px, muted)
        elif self.key:
            kw, kh = g.MeasureString(font("key"), self.key).Width + 10, theme.num("size.key_hint")
            rounded(g, w - kw - 8, 0.5 * (h - kh), kw, kh, theme.num("radius.small") * 0.8, None, theme.rgba("color.line.key_hint"))
            text(g, self.key, "key", theme.rgba("color.text.secondary"), w - kw - 8, 0.5 * (h - kh), kw, kh, "center")


class StyleRow(Drawn):
    """A style: its layers as a strip (or a picture), its name, one fact and, for the one in use, a badge.
    big: the taller card of the Styles tab."""

    def __init__(self, name, fact, bands, fn, selected=False, badge="", picture=None, big=False, width=None):
        self.big = big
        super(StyleRow, self).__init__(width, 74 if big else theme.num("size.style_row"), name)
        self.name, self.fact, self.bands, self.fn = name, fact, bands, fn
        self.selected, self.badge, self.picture = selected, badge, picture

    def paint(self, g, w, h):
        st = "selected" if self.selected else "hover" if self.hover else "normal"
        t = "control.row.{}.".format(st)
        rounded(g, 0, 0, w, h, theme.num("radius.card"), theme.rgba("control.row.hover.fill" if self.hover else t + "fill"),
                theme.rgba(t + "line"), theme.pen("line.selected") if self.selected else theme.pen("line.divider"))
        pad = 10.0
        bw = 0.0
        if self.badge:
            bw = g.MeasureString(font("key"), self.badge).Width + 12
        if self.big:
            sh = theme.num("swatch.card_height")
            if self.picture is not None:
                self._picture(g, pad, pad, w - 2 * pad, 28.0)
                top = 40.0
            else:
                strip(g, self.bands, pad, pad, w - 2 * pad, sh)
                top = pad + sh + 3
            tw = w - 2 * pad - (bw + 6 if bw else 0)
            text(g, self.name, "body_strong", theme.rgba("color.text.primary"), pad, top, tw, 20)
            text(g, self.fact, "note", theme.rgba("color.text.muted"), pad, top + 17, tw, 18)
            by = top + 8
        else:
            sw, sh = theme.num("swatch.layers.width"), theme.num("swatch.layers.height")
            if self.picture is not None:
                self._picture(g, pad, 6.0, sw, h - 12.0)
            else:
                strip(g, self.bands, pad, 0.5 * (h - sh), sw, sh)
            x = pad + sw + 10
            fw = min(70.0, g.MeasureString(font("note"), self.fact).Width)
            text(g, self.name, "body", theme.rgba("color.text.primary"), x, 0, w - x - fw - 16 - (bw + 6 if bw else 0), h)
            text(g, self.fact, "note", theme.rgba("color.text.muted"), w - pad - fw - (bw + 6 if bw else 0), 0, fw, h, "right")
            by = 0.5 * (h - 19)
        if self.badge:
            rounded(g, w - pad - bw, by, bw, 19, theme.num("radius.small") * 0.8, theme.rgba("control.row.badge.fill"))
            text(g, self.badge, "key", theme.rgba("control.row.badge.text"), w - pad - bw, by, bw, 19, "center")
        if self.focus:
            rounded(g, 0, 0, w, h, theme.num("radius.card"), None, theme.rgba("color.state.focus"), theme.pen("line.focus"))

    def _picture(self, g, x, y, w, h):
        b = self.picture
        k = min(w / b.Width, h / b.Height)
        g.DrawImage(b, float(x), float(y + 0.5 * (h - b.Height * k)), float(b.Width * k), float(b.Height * k))

    def click(self, x, y):
        self.fn()


def strip(g, bands, x, y, w, h):
    """A style's layers, exterior first, as wide as they are thick (thin ones keep a hairline)."""
    total = sum(max(b[1], 0.25) for b in bands) or 1.0
    line = drawing.Pen(tok("color.line.swatch"), 1.0)
    at = x
    for i, b in enumerate(bands):
        bw = w * max(b[1], 0.25) / total
        g.FillRectangle(color(theme.layer(b[0])), float(at), float(y), float(bw), float(h))
        if i:
            g.DrawLine(line, float(at), float(y), float(at), float(y + h))
        at += bw
    g.DrawRectangle(line, float(x), float(y), float(w - 1), float(h - 1))


class Strip(Drawn):
    keyboard = False

    def __init__(self, bands, height=None):
        super(Strip, self).__init__(None, height or theme.num("swatch.editor_height"))
        self.bands = bands

    def set(self, bands):
        self.bands = bands
        self.redraw()

    def paint(self, g, w, h):
        strip(g, self.bands, 0.0, 0.0, w, h)


class Swatch(Drawn):
    """What a layer does, as its color; a click opens the choices."""

    def __init__(self, function, fn, tip=None):
        super(Swatch, self).__init__(26, theme.num("size.control"), tip)
        self.function, self.fn = function, fn

    def set(self, function, tip=None):
        if function != self.function:
            self.function = function
            self.control.ToolTip = tip or function
            self.redraw()

    def paint(self, g, w, h):
        d = 18.0
        x, y = 0.5 * (w - d), 0.5 * (h - d)
        g.FillRectangle(color(theme.layer(self.function)), x, y, d, d)
        g.DrawRectangle(drawing.Pen(tok("color.state.focus" if self.focus or self.hover else "color.line.swatch"),
                                    2.0 if self.focus or self.hover else 1.0), x, y, d, d)

    def click(self, x, y):
        self.fn()
