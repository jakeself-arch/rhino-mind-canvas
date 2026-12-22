"""Two pictures of the curve tools: walls that they draw, with their layers on top (wall-curves.png), and what the view shows
while they draw (wall-drawing.png), painted from the plugin's own preview. Needs Pillow:
python tests/offline/wall_curve_sheets.py [folder]"""
import math
import os
import sys
import types

from PIL import Image, ImageDraw, ImageFont

import fakedoc as fd
import fakeinput as fi

doc, engine, library, meta = fd.install()
fi.install()
import curvedoc as cd
import Rhino

cd.install()
doc.Views.ActiveView = types.SimpleNamespace(ActiveViewport=Rhino.fake_view)
from mindcanvas import curves
from mindcanvas.cmd import drawwall, ui
from mindcanvas.kinds import wall as wallkind
from mindcanvas.openings import core

lib = library.get()
W = "Ext - 2x6 Wood, Fiber Cement"
G, K = Rhino.Geometry, 3
INTER = "/usr/share/fonts/opentype/inter/Inter-{}.otf"
font = lambda px, strong=False: ImageFont.truetype(INTER.format("SemiBold" if strong else "Regular"), int(px * K))
T, way = (lambda n: ("Tool", n)), (lambda n: ("Way", n))


def draw(*steps):
    for o in list(doc.Objects.d.values()):
        o.IsDeleted = True
    from mindcanvas import selection
    selection.touch_model()
    ui.set_current_assembly("wall", W, doc)
    fi.script(*(steps + ("esc",)))
    drawwall.run()
    return meta.all_drivers(doc, "wall")


# -- walls with their layers, seen from above --------------------------------------------------------------------------------------
def paint(d, w, windows, at, scale, turn=-35.0, up=38.0):
    """One wall into a drawing: every short piece of it as a box with the layers on top, far ones first."""
    for st, wd, h, sill in windows:
        core.create(doc, w, "Window - Fixed", {"station": st, "width": wd, "height": h, "sill": sill}, None, lib)
    ctx = wallkind.make_context(doc, lib, doc.Objects.FindId(w.Id), W, meta.params(w))
    crv = ctx.curve
    pieces = curves.rows(crv, doc.ModelAbsoluteTolerance, 240) if not crv.TryGetPolyline()[0] else None
    if pieces is None:
        pts = crv.TryGetPolyline()[1]
        pieces = []
        for a, b in zip(pts, pts[1:]):
            L = math.hypot(b.X - a.X, b.Y - a.Y)
            u, v, n = (b.X - a.X) / L, (b.Y - a.Y) / L, max(1, int(L * 2))
            pieces.append([curves.Row(a.X + u * L * i / n, a.Y + v * L * i / n, u, v) for i in range(n + 1)])
    a, e = math.radians(turn), math.radians(up)
    eye = (math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))
    right, high = (math.cos(a), math.sin(a), 0), (-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e))
    dot = lambda p, q: sum(x * y for x, y in zip(p, q))
    bb = crv.GetBoundingBox(True)
    mid = (0.5 * (bb.Min.X + bb.Max.X), 0.5 * (bb.Min.Y + bb.Max.Y), 0.5 * ctx.height)
    S = lambda p: ((at[0] + dot([x - y for x, y in zip(p, mid)], right) * scale) * K, (at[1] - dot([x - y for x, y in zip(p, mid)], high) * scale) * K)
    sun = (-0.45, -0.7, 0.55)
    H = ctx.height
    quads = []
    hi, lo = max(b.d_ext for b in ctx.bands), min(b.d_int for b in ctx.bands)
    s = 0.0

    def face(r, q, n, d, z0, z1, color, lift=0.0):
        p = [r.off(d) + (z0,), q.off(d) + (z0,), q.off(d) + (z1,), r.off(d) + (z1,)]
        light = max(0.0, dot(n, sun))
        c = tuple(int(v * (0.62 + 0.42 * light)) for v in color)
        if dot(n, eye) > 0:
            quads.append((dot([0.5 * (x + y) for x, y in zip(p[0], p[1])][:2] + [0.0], eye) + lift, [S(x) for x in p], c, None))
    for piece in pieces:
        for r, q in zip(piece, piece[1:]):
            L = math.hypot(q.x - r.x, q.y - r.y)
            m = s + 0.5 * L
            s += L
            hole = next((o for o in ctx.openings if abs(o.s - m) < 0.5 * o.W), None)
            z = [(0.0, H)] if hole is None else [(0.0, hole.z0), (hole.z1, H)]
            nx, ny = -0.5 * (r.v + q.v), 0.5 * (r.u + q.u)
            for z0, z1 in z:
                if z1 - z0 > 1e-6:
                    face(r, q, (nx, ny, 0), hi, z0, z1, (236, 234, 229))
                    face(r, q, (-nx, -ny, 0), lo, z0, z1, (246, 245, 243))
            if hole is not None:
                face(r, q, (nx, ny, 0), 0.6 * hi + 0.4 * lo, hole.z0, hole.z1, (128, 158, 174), -0.01)
                face(r, q, (-nx, -ny, 0), 0.6 * hi + 0.4 * lo, hole.z0, hole.z1, (150, 176, 190), -0.01)
                p = [r.off(hi) + (hole.z0,), q.off(hi) + (hole.z0,), q.off(lo) + (hole.z0,), r.off(lo) + (hole.z0,)]
                quads.append((dot(((r.x + q.x) / 2, (r.y + q.y) / 2, 0), eye) - 0.02, [S(x) for x in p], (212, 210, 204), None))
            for b in ctx.bands:
                p = [r.off(b.d_ext) + (H,), q.off(b.d_ext) + (H,), q.off(b.d_int) + (H,), r.off(b.d_int) + (H,)]
                if b.component == "void":
                    c = (120, 120, 120)
                else:
                    c = tuple((lib.data["materials"].get(b.spec.get("material")) or {}).get("color") or (190, 190, 190))
                    c = (222, 190, 140) if b.component == "framing" else c
                quads.append((dot(((r.x + q.x) / 2, (r.y + q.y) / 2, 0), eye) + 0.03, [S(x) for x in p], c, None))
    for _, p, c, _ in sorted(quads, key=lambda q: q[0]):
        d.polygon(p, fill=c)
    ends = [(pieces[0][0], -1), (pieces[-1][-1], 1)] if not crv.IsClosed else []
    for r, side in ends:
        if dot((r.u * side, r.v * side, 0), eye) > 0:
            for b in ctx.bands:
                c = (222, 190, 140) if b.component == "framing" else tuple((lib.data["materials"].get(b.spec.get("material")) or {}).get("color") or (190, 190, 190))
                d.polygon([S(r.off(b.d_ext) + (0.0,)), S(r.off(b.d_int) + (0.0,)), S(r.off(b.d_int) + (H,)), S(r.off(b.d_ext) + (H,))], fill=c)


P3 = cd.P3
SCENES = [
    ("Arc", (T("Arc"), (0, 0), (24, 0), (12, 7)), [(96, 36, 60, 30), (168, 36, 60, 30), (240, 36, 60, 30)], 9.5),
    ("Circle", (T("Circle"), (0, 0), (11, 0)), [(120 + 90 * i, 36, 60, 30) for i in range(5)], 9.5),
    ("Ellipse", (T("Ellipse"), (0, 0), (14, 0), (0, 8)), [(500, 36, 60, 30), (620, 36, 60, 30)], 9.0),
    ("Rectangle with round corners", (T("Rectangle"), ("CornerRadius", 4.0), (0, 0), (26, 17)), [(110, 48, 60, 30), (220, 48, 60, 30)], 8.5),
    ("Smooth", (T("Smooth"), (0, 0), (9, 5), (20, -4), (31, 4)), [(110, 36, 60, 30), (300, 36, 60, 30)], 8.5),
    ("Control points", (T("Control"), (0, 0), (4, 16), (22, 16), (26, 0), (34, 0), "enter"), [], 8.0),
]


def walls(folder):
    cw, ch = 460, 330
    img = Image.new("RGB", (3 * cw * K, 2 * ch * K), (247, 247, 245))
    d = ImageDraw.Draw(img)
    for i, (name, steps, windows, scale) in enumerate(SCENES):
        x, y = (i % 3) * cw, (i // 3) * ch
        w, = draw(*steps)
        paint(d, w, windows, (x + cw / 2, y + ch / 2 - 10), scale)
        d.text(((x + 24) * K, (y + ch - 34) * K), name, (20, 20, 20), font(15, True))
    img.resize((3 * cw * 2, 2 * ch * 2), Image.LANCZOS).save(os.path.join(folder, "wall-curves.png"))


# -- the view while one is drawn --------------------------------------------------------------------------------------------------------
def screen(steps, title, scale, center):
    fi.VIEW.scale, fi.VIEW.center = scale, center
    draw(*steps)
    shots = fi.DRAWN[:]
    last = max(i for i, (n, a) in enumerate(shots) if n == "Draw2dText")
    first = max([i for i, (n, a) in enumerate(shots[:last]) if n == "MARK"] + [-1]) + 1
    img = Image.new("RGB", (800 * 2, 600 * 2), (157, 163, 170))
    d = ImageDraw.Draw(img, "RGBA")
    px = lambda p: (lambda q: (q.X * 2, q.Y * 2))(fi.VIEW.WorldToClient(p))
    rgba = lambda c: tuple(c) if isinstance(c, tuple) else (c.R, c.G, c.B, getattr(c, "A", 255))
    for n, a in shots[first:last + 1]:
        if n == "DrawPolygon":
            d.polygon([px(p) for p in a[0]], fill=rgba(a[1]))
        elif n == "DrawPolyline":
            d.line([px(p) for p in a[0]], rgba(a[1]), int(a[2]) * 2, joint="curve")
        elif n == "DrawLine":
            d.line([px(a[0]), px(a[1])], rgba(a[2]), int(a[3]) * 2)
        elif n == "Draw2dText":
            f = ImageFont.truetype(INTER.format("SemiBold" if "SemiBold" in str(a[5]) else "Regular"), int(a[4] * 2 * 0.92))
            d.text((a[2].X * 2, a[2].Y * 2), a[0], rgba(a[1]), font=f, anchor="mm")
        elif n == "PLATE":
            x, y, w, h = [v * 2 for v in a[0]]
            d.rounded_rectangle((x, y, x + w, y + h), a[1] * 2, fill=tuple(a[4]))
    d.text((24, 20), title, (20, 20, 20), ImageFont.truetype(INTER.format("SemiBold"), 30))
    return img


def drawing(folder):
    from mindcanvas.viewport import curveband, dims, ghost
    dims._plate = lambda disp, box, r, line, width, fill, *a: fi.DRAWN.append(("PLATE", (box, r, line, width, fill)))
    dims.measure = lambda disp, s, px, face: ImageFont.truetype(INTER.format("Regular"), int(px)).getlength(s)
    for cls in (curveband.CurveBand, ghost.WallBand):
        real = cls.__dict__["on_draw"]

        def on_draw(self, sender, e, real=real):
            fi.DRAWN.append(("MARK", ()))
            real(self, sender, e)
        cls.on_draw = on_draw
    import System
    System.Drawing.Color = types.SimpleNamespace(FromArgb=lambda a, r=None, g=None, b=None: (r, g, b, a) if b is not None else (a, r, g, 255))
    G.Point2d = lambda x, y: types.SimpleNamespace(X=x, Y=y)
    m = lambda x, y: fi.Mouse((x, y), click=False)
    a = screen((T("Arc"), (-7, -2), (7, -2), m(1.5, 3)), "Arc, before the last click", 42, (0, 1))
    b = screen((T("Smooth"), (-8, -2), (-3, 3), (2, -2), m(7, 2.5)), "Smooth curve, three points in", 42, (0, 0.5))
    c = screen((T("Smooth"), (-2.4, -1), (-1.2, 1.0), (-0.75, -0.8), m(1.6, 0.6)), "A bend this wall can't follow", 95, (-0.4, 0.2))
    out = Image.new("RGB", (3 * 1600 + 80, 1200), (255, 255, 255))
    for i, im in enumerate((a, b, c)):
        out.paste(im, (i * 1640, 0))
    out.resize((out.width // 2, out.height // 2), Image.LANCZOS).save(os.path.join(folder, "wall-drawing.png"))


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(folder, exist_ok=True)
    walls(folder)
    drawing(folder)
