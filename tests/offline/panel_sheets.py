"""Pictures of the panel's settings, painted by the panel's own code (eto/toolcard.py, kit.py, toolgrid.py) on a stand-in for Eto
that draws with Pillow. Inter stands in for Rhino's font. Needs Pillow: python tests/offline/panel_sheets.py [folder]

    install()                 the stand-in as Eto.Drawing and Eto.Forms (before anything of mindcanvas.eto is loaded)
    picture(card, sub)        the panel with a card of settings, as an image
It can't tell how Eto lays things out to the pixel, only what the panel shows and in which order."""
import os
import sys
import types

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
K = 3                       # drawn this much larger, then made smaller
W = 316
INTER = "/usr/share/fonts/opentype/inter/Inter-{}.otf"


class Event(object):
    def __init__(self):
        self.fns = []

    def __iadd__(self, fn):
        self.fns.append(fn)
        return self


class Control(object):
    EVENTS = ("Paint", "MouseEnter", "MouseLeave", "MouseMove", "MouseDown", "MouseUp", "GotFocus", "LostFocus", "KeyDown", "TextChanged", "Click")
    Width = Height = -1
    Text = ToolTip = PlaceholderText = ""
    Visible, Content, Wrap = True, None, None

    def __init__(self, *a):
        for e in self.EVENTS:
            setattr(self, e, Event())
        self.Rows, self.Cells, self.Padding, self.Spacing = Adder(), Adder(), Pad(0), Size(0, 0)

    def Invalidate(self):
        pass

    Focus = SelectAll = Invalidate


class Adder(list):
    Add = list.append


class Size(object):
    def __init__(self, w, h):
        self.Width, self.Height = w, h


class Pad(object):
    def __init__(self, *a):
        a = a * 4 if len(a) == 1 else a
        self.Left, self.Top, self.Right, self.Bottom = a


class Font(object):
    def __init__(self, name, px):
        self.px = px
        self.f = ImageFont.truetype(INTER.format("SemiBold" if name else "Regular"), int(round(px * K)))


class Pen(object):
    def __init__(self, color, width=1.0):
        self.color, self.width, self.DashStyle, self.LineCap, self.LineJoin = color, width, None, None, None


class Path(object):
    @staticmethod
    def GetRoundRect(r, radius):
        return r + (radius,)


class Graphics(object):
    """Draws at an offset into one picture."""
    AntiAlias = True

    def __init__(self, img, x=0.0, y=0.0):
        self.img, self.d, self.x, self.y = img, ImageDraw.Draw(img, "RGBA"), x, y

    def p(self, x, y):
        return (x + self.x) * K, (y + self.y) * K

    def FillRectangle(self, c, x, y, w, h):
        self.d.rectangle(self.p(x, y) + self.p(x + w, y + h), fill=c)

    def DrawRectangle(self, pen, x, y, w, h):
        self.d.rectangle(self.p(x, y) + self.p(x + w, y + h), outline=pen.color, width=int(round(pen.width * K)))

    def FillPath(self, c, r):
        self.d.rounded_rectangle(self.p(r[0], r[1]) + self.p(r[0] + r[2], r[1] + r[3]), r[4] * K, fill=c)

    def DrawPath(self, pen, r):
        h = 0.5 * pen.width
        self.d.rounded_rectangle(self.p(r[0] - h, r[1] - h) + self.p(r[0] + r[2] + h, r[1] + r[3] + h), (r[4] + h) * K, outline=pen.color, width=int(round(pen.width * K)))

    def DrawLine(self, pen, x0, y0, x1, y1):
        if pen.DashStyle:
            a, b = [v * pen.width for v in pen.DashStyle[1:3]]
            n, L = 0.0, max(abs(x1 - x0), abs(y1 - y0))
            while n < L:
                f, g = n / L, min(1.0, (n + max(a, 0.6)) / L)
                self.d.line([self.p(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f), self.p(x0 + (x1 - x0) * g, y0 + (y1 - y0) * g)], pen.color, max(1, int(round(pen.width * K))))
                n += a + b
            return
        self.d.line([self.p(x0, y0), self.p(x1, y1)], pen.color, int(round(pen.width * K)))

    def DrawLines(self, pen, pts):
        q = [self.p(a, b) for a, b in pts]
        w = pen.width * K
        self.d.line(q, pen.color, int(round(w)), joint="curve")
        for x, y in (q[0], q[-1]):
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=pen.color)

    def FillEllipse(self, c, x, y, w, h):
        self.d.ellipse(self.p(x, y) + self.p(x + w, y + h), fill=c)

    def MeasureString(self, font, s):
        return Size(font.f.getlength(s) / K, font.px * 1.3)

    def DrawText(self, font, c, x, y, s):
        X, Y = self.p(x, y + 0.65 * font.px)
        self.d.text((X, Y), s, font=font.f, fill=c, anchor="lm")

    def DrawImage(self, img, x, y, w, h):
        im = img.img.resize((int(round(w * K)), int(round(h * K))))
        self.img.paste(im, tuple(int(round(v)) for v in self.p(x, y)), im)

    def ScaleTransform(self, a, b):
        pass

    def Dispose(self):
        pass


class Bitmap(object):
    def __init__(self, w, h, fmt=None):
        self.img = Image.new("RGBA", (int(w * K), int(h * K)), (0, 0, 0, 0))
        self.Width, self.Height = w, h


def install():
    d, f = types.ModuleType("Eto.Drawing"), types.ModuleType("Eto.Forms")
    d.Color = types.SimpleNamespace(FromArgb=lambda r, g, b, a=255: (r, g, b, a))
    d.Font, d.Pen, d.GraphicsPath, d.Size, d.Padding, d.Bitmap = Font, Pen, Path, Size, Pad, Bitmap
    d.Graphics = lambda b: Graphics(b.img)
    d.DashStyle = lambda off, *p: (off,) + p
    d.RectangleF = lambda *a: a
    d.PointF = lambda x, y: (x, y)
    any_ = type("Any", (), {"__getattr__": lambda s, k: k})()
    d.PenLineCap = d.PenLineJoin = d.PixelFormat = d.FontStyle = d.FontDecoration = any_
    for n in ("Drawable", "Label", "TableLayout", "TableRow", "Panel", "TextBox", "ContextMenu"):
        setattr(f, n, type(n, (Control,), {}))

    def cell(c, wide=False):
        return types.SimpleNamespace(c=c, wide=wide)
    f.TableCell = cell
    for n in ("VerticalAlignment", "TextAlignment", "WrapMode", "Keys", "MouseButtons"):
        setattr(f, n, any_)
    sys.modules.update({"Eto": types.ModuleType("Eto"), "Eto.Drawing": d, "Eto.Forms": f})
    from mindcanvas.eto import kit
    kit.color = lambda rgba: tuple(rgba) + ((255,) if len(rgba) == 3 else ())
    from mindcanvas import theme
    kit.font = lambda style: Font(theme.font(style).strong, theme.font(style).px)


# -- laying out ----------------------------------------------------------------------------------------------------------------
def _lines(c, w):
    out, cur = [], ""
    for word in c.Text.split(" "):
        t = (cur + " " + word).strip()
        if c.Wrap and cur and c.Font.f.getlength(t) / K > w:
            out.append(cur)
            t = word
        cur = t
    return out + [cur]


def size(c, w=None):
    """(natural width, height when it is w wide)"""
    if c is None or not c.Visible:
        return 0, 0
    kind = type(c).__name__
    if kind == "Label":
        tw = max(c.Font.f.getlength(t) for t in _lines(c, c.Width if c.Width > 0 else 1e9)) / K
        return tw, len(_lines(c, c.Width if c.Width > 0 else 1e9)) * c.Font.px * 1.32
    if kind == "Panel":
        return size(c.Content, w)
    if kind == "TableLayout":
        hs, ws = [], []
        for r in c.Rows:
            cols = columns(c, r, w)
            hs.append(max([size(x.c, cw)[1] for x, cw in zip(r.Cells, cols)] + [0]))
            ws.append(sum(size(x.c)[0] for x in r.Cells) + c.Spacing.Width * (len(r.Cells) - 1))
        shown = [h for h in hs if h]
        return max(ws + [0]), sum(shown) + c.Spacing.Height * max(0, len(shown) - 1)
    return max(c.Width, 0), max(c.Height, 0)


def columns(t, r, w):
    if w is None:
        return [None] * len(r.Cells)
    fixed = [0 if x.wide else size(x.c)[0] for x in r.Cells]
    left = w - sum(fixed) - t.Spacing.Width * (len(r.Cells) - 1)
    n = sum(1 for x in r.Cells if x.wide) or 1
    return [left / n if x.wide else f for x, f in zip(r.Cells, fixed)]


def paint(c, img, x, y, w, h):
    if c is None or not c.Visible:
        return
    kind = type(c).__name__
    if kind == "Label":
        g = Graphics(img)
        for i, t in enumerate(_lines(c, c.Width if c.Width > 0 else 1e9)):
            lh = c.Font.px * 1.32
            top = y + (0.5 * (h - lh) if not c.Wrap else i * lh)
            g.DrawText(c.Font, c.TextColor, x, top, t)
    elif kind == "Panel":
        paint(c.Content, img, x, y, w, h)
    elif kind == "TableLayout":
        for r in c.Rows:
            cols = columns(c, r, w)
            rh = max([size(q.c, cw)[1] for q, cw in zip(r.Cells, cols)] + [0])
            cx = x
            for q, cw in zip(r.Cells, cols):
                qh = size(q.c, cw)[1]
                paint(q.c, img, cx, y + 0.5 * (rh - qh), cw, qh)
                cx += cw + c.Spacing.Width
            y += rh + c.Spacing.Height if rh else 0
    else:
        c.Width, c.Height = int(w), int(h)
        for fn in c.Paint.fns:
            fn(c, types.SimpleNamespace(Graphics=Graphics(img, x, y)))
        if c.Content is not None:
            b, g = c.Content, Graphics(img, x, y)
            t = b.Text or b.PlaceholderText
            tw = b.Font.f.getlength(t) / K
            g.DrawText(b.Font, b.TextColor, w - tw - 10 if b.TextAlignment == "Right" else 10, 0.5 * (h - b.Font.px * 1.3), t)


def picture(card, height=None, hover=None):
    from mindcanvas import library, theme
    from mindcanvas.eto import kit, toolcard
    panel = types.SimpleNamespace(lib=library.get(), usage=lambda: {}, form=Control())
    tc = toolcard.ToolCard(panel)
    tc.load(card)
    if hover:
        hover(tc)
    head = kit.stack(kit.label(card.title, "title"), kit.label(toolcard.prompt(card), "note", "color.text.secondary"), kit.divider(), spacing=4)
    body = kit.stack(head, tc.control, spacing=10)
    w = W - 32
    h = size(body, w)[1] + 32
    img = Image.new("RGBA", (W * K, int((height or h) * K)), (255, 255, 255, 255))
    paint(body, img, 16, 14, w, h - 32)
    return img.resize((W * 2, int((height or h) * 2)), Image.LANCZOS)


def sheet(images, gap=28, back=(233, 234, 236)):
    h = max(i.height for i in images) + 2 * gap
    out = Image.new("RGB", (sum(i.width for i in images) + gap * (len(images) + 1), h), back)
    x = gap
    for i in images:
        full = Image.new("RGB", (i.width, h - 2 * gap), (255, 255, 255))
        full.paste(i, (0, 0), i)
        out.paste(full, (x, gap))
        x += i.width + gap
    return out


def main(folder):
    import fakedoc as fd
    import fakeinput as fi
    doc, engine, library, meta = fd.install()
    fi.install()
    import curvedoc
    curvedoc.install()
    import Rhino
    doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=Rhino.fake_view)
    install()
    from mindcanvas import launch
    from mindcanvas.cmd import drawwall, ui
    import fakepanel
    ui.set_current_assembly("wall", "Ext - 2x6 Wood, Fiber Cement", doc)
    Rhino.DocObjects.RhinoObject = types.SimpleNamespace(NextRuntimeSerialNumber=1)
    shots = []

    def shot(*steps):
        launch.begin("MCDrawWall")
        fi.script(*steps)
        real = fakepanel.panel
        from mindcanvas import ask
        last = []

        def keep(card):
            real(card)
            last[:] = [picture(card)] if not fi.Getter.steps else last
            return True
        ask.presenter = keep
        drawwall.run()
        shots.append(last[0])
    T = lambda n: ("Tool", n)
    shot((0, 0), (5, 0))
    shot(T("Arc"), ("Way", "Center"), (0, 0))
    shot(T("Rectangle"), ("CornerRadius", 3.0), (0, 0))
    shot(T("Smooth"), (0, 0), (5, 2), (9, 0))
    shot(T("Rhino"), ("Height", 10.0))
    sheet(shots).save(os.path.join(folder, "wall-tools-panel.png"))


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
