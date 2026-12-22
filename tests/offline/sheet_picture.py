"""Draws the sheets of the stand-in document (sheet_doc.py) the way Rhino prints them: each layout with its details,
blocks and text fields, by the plot weights of the layers.

    python3 tests/offline/sheet_picture.py docs/sheets        the sample house's sheets as PNG files
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sheet_doc as sd  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

FONTS = {False: "LiberationSans-Regular.ttf", True: "LiberationSans-Bold.ttf"}
_cache = {}


def _font(bold, px):
    k = (bold, px)
    if k not in _cache:
        _cache[k] = ImageFont.truetype("/usr/share/fonts/truetype/liberation/" + FONTS[bold], px)
    return _cache[k]


class Sheet(object):
    def __init__(self, doc, view, dpi=150, over=2):
        self.doc, self.view, self.k = doc, view, float(dpi * over)
        self.over = over
        self.w, self.h = int(view.PageWidth / doc.k_page * self.k), int(view.PageHeight / doc.k_page * self.k)
        self.im = Image.new("RGB", (self.w, self.h), "white")
        self.d = ImageDraw.Draw(self.im)

    def px(self, x, y):
        return (x * self.k, self.h - y * self.k)

    # one object: T maps a point to inches on the page, f = inches on the page for a unit of the object
    def draw(self, geom, attrs, T, f, fields=None, box=None):
        L = self.doc.Layers[attrs.LayerIndex]
        pen = attrs.PlotWeight if attrs.PlotWeightSource == "PlotWeightFromObject" else L.PlotWeight
        color = attrs.PlotColor if attrs.PlotColorSource == "PlotColorFromObject" else (L.PlotColor or (0, 0, 0))
        color = tuple(color[:3])
        if pen < 0:
            return
        if isinstance(geom, sd.Hatch):
            self.d.polygon([self.px(*T(p)) for p in geom.outer.P], fill=color)
        elif isinstance(geom, sd.PolylineCurve):
            w = max(1, int(round(max(pen, 0.05) / 25.4 * self.k)))
            pts = [self.px(*T(p)) for p in geom.P]
            dash = attrs.LinetypeIndex if attrs.LinetypeSource == "LinetypeFromObject" else L.LinetypeIndex
            if dash > 0:
                self.dashed(pts, color, w)
            else:
                self.d.line(pts, fill=color, width=w, joint="curve")
                r = 0.5 * w
                if w > 3:
                    for x, y in (pts[0], pts[-1]):
                        self.d.rectangle([x - r + 1, y - r + 1, x + r - 1, y + r - 1], fill=color)
        elif isinstance(geom, sd.TextEntity):
            text = geom.PlainText
            if fields is not None:
                text = re.sub(r'%<UserText\("block","([^"]*)"[^)]*\)>%', lambda m: fields.get(m.group(1), "####"), text)
            text = re.sub(r'%<DocumentText\("([^"]*)"\)>%', lambda m: self.doc.Strings.GetValue(m.group(1)) or "####", text)
            self.text(text, T(geom.P[0]), geom.TextHeight * f, geom.TextHorizontalAlignment, geom.Font == "bold", color)

    def text(self, text, p, h, align, bold, color):
        px = int(round(h * self.k / 0.716))
        if px < 3:
            return
        font = _font(bold, px)
        x, y = self.px(*p)
        for i, line in enumerate(text.split("\n")):
            self.d.text((x, y + 0.5 * h * self.k + i * h * 1.6 * self.k), line, fill=color, font=font, anchor={"Left": "ls", "Center": "ms", "Right": "rs"}[align])

    def dashed(self, pts, color, w, on=0.09, off=0.05):
        import math
        for a, b in zip(pts, pts[1:]):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            s = 0.0
            while s < L:
                e = min(L, s + on * self.k)
                q = [(a[0] + (b[0] - a[0]) * v / L, a[1] + (b[1] - a[1]) * v / L) for v in (s, e)]
                self.d.line(q, fill=color, width=w)
                s = e + off * self.k

    def objects(self, objs, T, f):
        for o in sorted(objs, key=lambda o: o.Attributes.DisplayOrder):
            if isinstance(o, sd.InstanceObject):
                x = o.InstanceXform
                scale = abs(x[2, 2])

                def TT(p, x=x):
                    q = sd.Point3d(p)
                    q.Transform(x)
                    return T(q)
                for q in sorted(o.InstanceDefinition.objects, key=lambda q: q.Attributes.DisplayOrder):
                    self.draw(q.Geometry, q.Attributes, TT, f * scale, o.Attributes.user)
            else:
                self.draw(o.Geometry, o.Attributes, T, f)

    def make(self):
        kp, km = self.doc.k_page, self.doc.k_model
        page_id = self.view.MainViewport.Id
        for o in self.view.GetDetailViews():
            x = o.WorldToPageTransform
            b = o.Geometry.GetBoundingBox(True)
            f = o.Geometry.scale / km

            def T(p, x=x):
                q = sd.Point3d(p)
                q.Transform(x)
                return (q.X / kp, q.Y / kp)
            r = [b.Min.X / kp, b.Min.Y / kp, b.Max.X / kp, b.Max.Y / kp]
            inside = []
            for q in self.doc.Objects.live():
                if q.Attributes.Space == "PageSpace" or isinstance(q.Geometry, (sd.Brep,)) or q.Attributes.GetUserString("mc.kind") == "driver":
                    continue
                bb = q.Geometry.GetBoundingBox(True)
                (x0, y0), (x1, y1) = T(bb.Min), T(bb.Max)
                if x1 > r[0] and x0 < r[2] and y1 > r[1] and y0 < r[3] and not (x1 - x0 < 1e-9 and y1 - y0 < 1e-9):
                    inside.append(q)
            self.objects(inside, T, f)
        self.objects([o for o in self.doc.Objects.live() if o.Attributes.ViewportId == page_id and not isinstance(o, sd.DetailViewObject)],
                     lambda p: (p.X / kp, p.Y / kp), 1.0 / kp)
        return self.im.resize((self.w // self.over, self.h // self.over), Image.LANCZOS)


def bold_fonts():
    sd.Rhino.DocObjects.Font = type("Font", (), {"FromQuartetProperties": staticmethod(lambda n, b, i: "bold" if b else "plain")})


def sample(doc=None):
    """The sample house with its whole set, plus two interior elevations and a detail."""
    import sheet_house as sh
    from mindcanvas.sheets import levels as lv
    from mindcanvas.sheets import refresh, setup, store
    from mindcanvas.sheets.model import Drawing
    bold_fonts()
    H = sh.cottage(doc)
    d = H.doc
    for k, v in (("Project name", "Sample House"), ("Project address", "1 Example Street"), ("Client", "Client name"), ("Drawn by", "XX"),
                 ("Issue date", "Progress set")):
        store.set_project(d, k, v)
    setup.make(d)
    facts = refresh.Facts(d)
    for title, a, b in (("Kitchen, north", (0.5, 5, 0), (18, 5, 0)), ("Living, east", (24, 15.5, 0), (24, 0.5, 0))):
        x = Drawing(kind="interior", title=title, depth=11.0, source={"type": "line", "v": lv.room_height(facts.levels, 0.0, facts.box, facts.inch)})
        x.ends = (a, b)
        setup.add(d, x)
    book = store.read(d)
    sec = next(e for e in book.entries.values() if e.d.kind == "section")
    c = sec.d.crop
    top = max(p.local((44, 0, 10))[1] for p in [sec.d])
    setup.add(d, lv.region(sec.d, (sec.d.local((44, 13, 0))[0] - 2.5, top - 3.2, sec.d.local((44, 13, 0))[0] + 2.6, top + 1.4), "Roof edge"))
    assert c == next(e for e in store.read(d).entries.values() if e.id == sec.id).d.crop
    return H


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    H = sample()
    for v in H.doc.Views.GetPageViews():
        path = os.path.join(out, v.PageName.replace(" ", "-").lower() + ".png")
        Sheet(H.doc, v).make().convert("L").quantize(32).save(path, optimize=True)
        print(path)
