"""Stands in for Eto, the panel's window library: controls that lay themselves out, take clicks and keys, and can be drawn
into a picture (with Pillow, only when one is asked for). So a part of the panel runs offline as it is.

    import fakeeto; fakeeto.install()       before mindcanvas.eto is imported
    w = Window(control, width)              lays it out; again after anything changed: w.layout()
    w.click(control, x, y)                  w.drag(control, (x, y), (x, y))        w.type(textbox, "2'")
    w.texts()                               every word on it, top to bottom
    w.picture(scale) -> PIL.Image
"""
import sys
import types


# -- drawing --------------------------------------------------------------------------------------------------------
class Color(tuple):
    @staticmethod
    def FromArgb(r, g, b, a=255):
        return Color((r, g, b, a))


class Font(object):
    def __init__(self, family, size, style=0):
        self.family, self.size, self.bold = family, size, bool(style)


class Pen(object):
    def __init__(self, color, width=1.0):
        assert isinstance(color, Color) and isinstance(width, float), (color, width)
        self.color, self.width, self.DashStyle = color, width, None


NARROW, WIDE = set("iljtfr.,'\"|!:;()[] "), set("mwMW@%")


class Graphics(object):
    """What is drawn, as a list. A number has to be a float, as pythonnet needs it to find the right method."""

    def __init__(self):
        self.ops = []

    def MeasureString(self, f, s):
        w = sum(0.32 if c in NARROW else 0.86 if c in WIDE else 0.56 for c in s) * f.size * 4 / 3.0
        if _pil["on"]:
            w = _font(f, 1).getlength(s)
        return types.SimpleNamespace(Width=w, Height=f.size * 4 / 3.0 * 1.3)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        def call(*a):
            for k, v in enumerate(a):
                assert v is not None and (not isinstance(v, int) or isinstance(v, bool)), (name, a)
            self.ops.append((name, a))
        return call


class Path(object):
    @staticmethod
    def GetRoundRect(r, radius):
        return (r, radius)


class Bitmap(object):
    def __init__(self, w, h, fmt=None):
        self.Width, self.Height, self.g = w, h, None


def _bitmap_graphics(b=None):
    g = Graphics()
    if b is not None:
        b.g = g
    g.Dispose = lambda: None
    return g


Drawing = types.SimpleNamespace(
    Color=Color, Font=Font, Pen=Pen, GraphicsPath=Path, Bitmap=Bitmap, Graphics=_bitmap_graphics,
    PixelFormat=types.SimpleNamespace(Format32bppRgba=1), FontStyle=types.SimpleNamespace(Bold=1, **{"None": 0}),
    SystemFont=types.SimpleNamespace(Default=0, Bold=1), DashStyle=lambda *a: a,
    PenLineCap=types.SimpleNamespace(Round=1), PenLineJoin=types.SimpleNamespace(Round=1),
    PointF=lambda x, y: (x, y), RectangleF=lambda x, y, w, h: (x, y, w, h), Size=lambda w, h: (int(w), int(h)))


class FontFamily(object):
    def __init__(self, name):
        self.name, self.Typefaces = name, []


class Padding(object):
    def __init__(self, *a):
        l, t, r, b = {1: a * 4, 2: (a + a), 4: a}[len(a)]
        self.l, self.t, self.r, self.b = l, t, r, b


Drawing.FontFamily, Drawing.Padding = FontFamily, Padding


# -- controls --------------------------------------------------------------------------------------------------------
class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self

    def fire(self, s, e=None):
        for f in list(self.fns):
            f(s, e or types.SimpleNamespace(Handled=False))


class Control(object):
    EVENTS = ("Paint", "MouseEnter", "MouseLeave", "MouseMove", "MouseDown", "MouseUp", "GotFocus", "LostFocus", "KeyDown", "TextChanged",
              "Click", "SizeChanged")

    def __init__(self):
        self.Visible, self.Width, self.Height, self.ToolTip = True, -1, -1, None
        self.want_w = self.want_h = None
        self.at = (0, 0, 0, 0)
        for e in self.EVENTS:
            setattr(self, e, Event())

    def Invalidate(self):
        pass

    Focus = SelectAll = Invalidate

    def __setattr__(self, k, v):
        if k in ("Width", "Height") and not getattr(self, "laying", False):
            assert isinstance(v, int), (k, v)
            object.__setattr__(self, "want_" + k[0].lower(), v if v >= 0 else None)
        object.__setattr__(self, k, v)

    def put(self, x, y, w, h):
        self.at, self.laying = (x, y, w, h), True
        self.Width, self.Height = int(w), int(h)
        self.laying = False

    def kids(self):
        return []

    def natural(self):
        return 0

    def needs(self, w):
        """Height at a width."""
        return self.want_h or 0


class Drawable(Control):
    Content = None

    def __init__(self):
        Control.__init__(self)
        self.Padding = Padding(0)

    def kids(self):
        return [self.Content] if self.Content is not None else []

    def natural(self):
        return self.want_w or 0

    def put(self, x, y, w, h):
        Control.put(self, x, y, w, h)
        p = self.Padding
        for c in self.kids():
            c.put(x + p.l, y + p.t, w - p.l - p.r, h - p.t - p.b)


class Panel(Drawable):
    def needs(self, w):
        p = self.Padding
        return self.want_h or p.t + p.b + sum(c.needs(w - p.l - p.r) for c in self.kids() if c.Visible)


class Label(Control):
    Text, Wrap, TextAlignment = "", None, "left"

    def natural(self):
        return self.want_w or Graphics().MeasureString(self.Font, self.Text).Width + 2

    def lines(self, w):
        if not self.Wrap:
            return [self.Text]
        out, g = [""], Graphics()
        for word in self.Text.split(" "):
            t = (out[-1] + " " + word).strip()
            if out[-1] and g.MeasureString(self.Font, t).Width > w:
                out.append(word)
            else:
                out[-1] = t
        return out

    def needs(self, w):
        return self.want_h or int(len(self.lines(min(w, self.want_w or w))) * self.Font.size * 4 / 3.0 * 1.35 + 1)


class TextBox(Control):
    PlaceholderText = ""

    def __init__(self):
        object.__setattr__(self, "_text", "")
        Control.__init__(self)

    @property
    def Text(self):
        return self._text

    @Text.setter
    def Text(self, v):
        if v != self._text:
            object.__setattr__(self, "_text", v)
            self.TextChanged.fire(self)


class TableRow(object):
    def __init__(self):
        self.Cells, self.ScaleHeight = Adder(), False


class Adder(list):
    def Add(self, v):
        self.append(v)


class TableLayout(Control):
    def __init__(self):
        Control.__init__(self)
        self.Rows, self.Spacing, self.Padding = Adder(), (0, 0), Padding(0)

    def kids(self):
        return [c for r in self.Rows for c, _ in r.Cells if c is not None]

    def natural(self):
        g = [sum(c.natural() for c, _ in r.Cells if c.Visible) + self.Spacing[0] * (len(r.Cells) - 1) for r in self.Rows if r.Cells]
        return self.want_w or max(g or [0])

    def cells(self, r, w):
        got = [None if wide else (c.natural() if c.Visible else 0) for c, wide in r.Cells]
        wide = got.count(None)
        rest = w - sum(v for v in got if v is not None) - self.Spacing[0] * (len(got) - 1)
        return [rest / wide if v is None else v for v in got]

    def heights(self, w):
        w -= self.Padding.l + self.Padding.r
        return [max([0] + [c.needs(cw) for (c, _), cw in zip(r.Cells, self.cells(r, w)) if c.Visible]) for r in self.Rows]

    def needs(self, w):
        return self.want_h or sum(self.heights(w)) + self.Spacing[1] * (len(self.Rows) - 1) + self.Padding.t + self.Padding.b

    def put(self, x, y, w, h):
        Control.put(self, x, y, w, h)
        p, y = self.Padding, y + self.Padding.t
        for r, rh in zip(self.Rows, self.heights(w)):
            cx = x + p.l
            for (c, _), cw in zip(r.Cells, self.cells(r, w - p.l - p.r)):
                c.put(cx, y + (0 if isinstance(c, TableLayout) or c.needs(cw) > rh - 1 else 0.5 * (rh - c.needs(cw)) if isinstance(c, Label) else 0),
                      cw, min(rh, c.needs(cw)) if not isinstance(c, Label) else c.needs(cw))
                cx += cw + self.Spacing[0]
            y += rh + self.Spacing[1]


MENUS = []


class ContextMenu(object):
    def __init__(self):
        self.Items = Adder()

    def Show(self, control=None):
        MENUS.append(self)

    def pick(self, text):
        next(i for i in self.Items if getattr(i, "Text", None) == text).Click.fire(self)


class MenuItem(object):
    def __init__(self):
        self.Click, self.Text, self.Checked = Event(), "", False


Keys = types.SimpleNamespace(**dict((k, k) for k in ("Space", "Enter", "Escape", "Left", "Right", "Up", "Down", "Tab", "Shift", "Control", "Alt")))
setattr(Keys, "None", "")
Forms = types.SimpleNamespace(
    Drawable=Drawable, Panel=Panel, Label=Label, TextBox=TextBox, TableLayout=TableLayout, TableRow=TableRow, TableCell=lambda c, wide=False: (c, wide),
    ContextMenu=ContextMenu, ButtonMenuItem=MenuItem, CheckMenuItem=MenuItem, SeparatorMenuItem=object, Keys=Keys,
    MouseButtons=types.SimpleNamespace(Primary=1, Alternate=2), VerticalAlignment=types.SimpleNamespace(Center=1, Top=0),
    TextAlignment=types.SimpleNamespace(Left="left", Right="right", Center="center"), WrapMode=types.SimpleNamespace(Word=1), UITimer=None)


def install():
    sys.modules["Eto"] = types.SimpleNamespace(Forms=Forms, Drawing=Drawing)
    sys.modules["Eto.Forms"], sys.modules["Eto.Drawing"] = Forms, Drawing


# -- a window ---------------------------------------------------------------------------------------------------------
class Window(object):
    def __init__(self, control, width, padding=0):
        self.root = Panel()
        self.root.Content, self.root.Padding, self.width = control, Padding(padding), width
        self.layout()

    def layout(self):
        self.height = self.root.needs(self.width)
        self.root.put(0, 0, self.width, self.height)
        return self

    def walk(self, c=None):
        c = c or self.root
        yield c
        for k in c.kids():
            if k.Visible:
                for q in self.walk(k):
                    yield q

    def paint(self, c):
        g = Graphics()
        c.Paint.fire(c, types.SimpleNamespace(Graphics=g))
        return g.ops

    def texts(self):
        out = []
        for c in self.walk():
            if isinstance(c, (Label, TextBox)) and c.Text:
                out.append(c.Text)
            out += [a[-1] for n, a in self.paint(c) if n == "DrawText"]
        return out

    def _mouse(self, c, name, x, y, **k):
        getattr(c, name).fire(c, types.SimpleNamespace(Location=types.SimpleNamespace(X=x, Y=y), Buttons=1, Modifiers=k.get("keys", ""), Handled=False))

    def click(self, c, x=None, y=None):
        c = getattr(c, "control", c)
        x, y = 0.5 * c.Width if x is None else x, 0.5 * c.Height if y is None else y
        assert c in list(self.walk()), "it is not on the panel"
        for n in ("MouseEnter", "MouseMove", "MouseDown", "MouseUp"):
            self._mouse(c, n, x, y)

    def drag(self, c, a, b, drop=True, keys=""):
        c = getattr(c, "control", c)
        for n in ("MouseEnter", "MouseMove", "MouseDown"):
            self._mouse(c, n, *a)
        for t in (0.3, 0.7, 1.0):
            self._mouse(c, "MouseMove", a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), keys=keys)
        if drop:
            self._mouse(c, "MouseUp", *b)

    def type(self, box, text):
        box = getattr(box, "box", box)
        assert box in list(self.walk()), "it is not on the panel"
        box.GotFocus.fire(box)
        box.Text = text
        box.KeyDown.fire(box, types.SimpleNamespace(Key=Keys.Enter, Handled=False))
        box.LostFocus.fire(box)

    def drawn(self, text):
        """The control that paints a text (a button, a card)."""
        return next(c for c in self.walk() if any(n == "DrawText" and a[-1].startswith(text) for n, a in self.paint(c)))

    def picture(self, scale=2):
        from PIL import Image, ImageDraw
        _pil["on"] = True
        try:
            self.layout()
            im = Image.new("RGB", (int(self.width * scale), int(self.height * scale)), "white")
            d = ImageDraw.Draw(im)
            for c in self.walk():
                x, y, w, h = c.at
                _paint(im, d, self.paint(c), x, y, scale)
                if isinstance(c, Label):
                    for k, s in enumerate(c.lines(c.Width)):
                        f = _font(c.Font, scale)
                        lw = f.getlength(s)
                        tx = x * scale + ((w * scale - lw) if c.TextAlignment == "right" else 0)
                        d.text((tx, (y + k * c.Font.size * 4 / 3.0 * 1.35) * scale), s, fill=c.TextColor[:3], font=f)
                if isinstance(c, TextBox):
                    f = _font(c.Font, scale)
                    s = c.Text or c.PlaceholderText
                    d.text(((x + w) * scale - f.getlength(s), y * scale + 1.5 * scale), s, fill=c.TextColor[:3], font=f)
            return im
        finally:
            _pil["on"] = False


_pil = {"on": False}


def _font(f, scale):
    from PIL import ImageFont
    k = (f.size, f.bold, scale)
    if k not in _pil:
        _pil[k] = None
        for n in (("Inter-SemiBold.otf", "DejaVuSans-Bold.ttf") if f.bold else ("Inter-Regular.otf", "DejaVuSans.ttf")):
            try:
                _pil[k] = ImageFont.truetype(n, f.size * 4 / 3.0 * scale)
                break
            except OSError:
                continue
    return _pil[k]


def _paint(im, d, ops, x, y, s):
    X, Y = lambda v: (x + v) * s, lambda v: (y + v) * s
    for n, a in ops:
        if n == "FillRectangle":
            c, l, t, w, h = a
            d.rectangle([X(l), Y(t), X(l + w) - 1, Y(t + h) - 1], fill=c[:3])
        elif n == "DrawRectangle":
            p, l, t, w, h = a
            d.rectangle([X(l), Y(t), X(l + w), Y(t + h)], outline=p.color[:3], width=max(1, int(round(p.width * s))))
        elif n == "DrawLine":
            p, x0, y0, x1, y1 = a
            d.line([X(x0), Y(y0), X(x1), Y(y1)], fill=p.color[:3], width=max(1, int(round(p.width * s))))
        elif n == "DrawLines":
            p, pts = a
            d.line([(X(u), Y(v)) for u, v in pts], fill=p.color[:3], width=max(1, int(round(p.width * s))), joint="curve")
        elif n in ("FillPath", "DrawPath"):
            c, ((l, t, w, h), r) = a
            box = [X(l), Y(t), X(l + w), Y(t + h)]
            if n == "FillPath":
                d.rounded_rectangle(box, r * s, fill=c[:3])
            else:
                d.rounded_rectangle(box, r * s, outline=c.color[:3], width=max(1, int(round(c.width * s))))
        elif n == "FillEllipse":
            c, l, t, w, h = a
            d.ellipse([X(l), Y(t), X(l + w), Y(t + h)], fill=c[:3])
        elif n == "DrawText":
            f, c, l, t, text = a
            d.text((X(l), Y(t)), text, fill=c[:3], font=_font(f, s))
        elif n == "DrawImage" and a[0].g is not None:
            _paint(im, d, [o for o in a[0].g.ops if o[0] != "ScaleTransform"], x + a[1], y + a[2], s)
