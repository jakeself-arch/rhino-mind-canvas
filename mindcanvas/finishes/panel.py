"""Siding and trim in the UI's Styles tab, search and toolbar, through its own interface (docs/UI.md):

    register()      call once, after mindcanvas/styles.py and uicommands.py are loaded. Without that UI it
                    does nothing.

A card shows a patch of the pattern, or the trim's profiles cut through, drawn with the design tokens.
"Make active" is what MCSiding / MCTrim click with; "Edit" starts them on that style.
"""

import Rhino

from .. import meta
from . import edit, picture, styles

SCRIPTS = {"siding": "MCSiding", "trim": "MCTrim"}


def _bitmap(lib, rec, w, h):
    import Eto.Drawing as drawing
    from .. import theme
    color = lambda c: drawing.Color.FromArgb(*[int(x) for x in c[:3]])
    ink = color(theme.rgb("swatch.cut_fill"))
    bmp = drawing.Bitmap(int(w), int(h), drawing.PixelFormat.Format32bppRgba)
    g = drawing.Graphics(bmp)
    try:
        g.AntiAlias = True
        g.Clear(color((255, 255, 255)))
        lines, polys = picture.swatch(rec, lib, float(w), float(h), inches=0.45 * w)
        pen = drawing.Pen(ink, float(theme.num("swatch.drawing_line")))
        for a, b in lines:
            g.DrawLine(pen, float(a[0]), float(a[1]), float(b[0]), float(b[1]))
        for p in polys:
            path = drawing.GraphicsPath()
            pts = p + p[:1]
            for a, b in zip(pts, pts[1:]):
                path.AddLine(float(a[0]), float(a[1]), float(b[0]), float(b[1]))
            path.CloseFigure()
            g.FillPath(ink, path)
        m = lib.data["materials"].get(rec.get("material")) or {}
        c = m.get("color")
        if c:
            s = float(theme.num("swatch.material_chip"))
            x, y = w - s - 3.0, h - s - 3.0
            g.FillRectangle(color((255, 255, 255)), x - 1.5, y - 1.5, s + 3.0, s + 3.0)
            g.FillRectangle(color(c), x, y, s, s)
    finally:
        g.Dispose()
    return bmp


def _doc():
    return Rhino.RhinoDoc.ActiveDoc


def provider(base, kind, title, key):
    """An instance of the UI's KindStyles for "siding" or "trim"."""

    class FinishStyles(base):
        def view(self, lib):
            return styles.library_of(_doc(), lib)

        def names(self, lib):
            return styles.names(self.view(lib), kind)

        def active(self, doc, lib):
            from ..cmd import finish
            return finish.current(doc, lib, kind)

        def activate(self, doc, lib, name):
            from ..cmd import ui
            ui.set_current_assembly(kind, name, doc)

        def summary(self, lib, name):
            n = edit.usage(_doc()).get(name, 0)
            fact = styles.describe(styles.record(self.view(lib), name))
            return "{}{}".format(fact, " \u00b7 {} wall{}".format(n, "" if n == 1 else "s") if n else "")

        def bands(self, lib, name):
            return []

        def picture(self, lib, name, width, height):
            v = self.view(lib)
            return _bitmap(v, styles.record(v, name), width, height)

        def assign(self, doc, lib, drivers, name):
            """Walls get it on the face it is made for."""
            f = styles.default_face(styles.record(self.view(lib), name))
            edit.apply(doc, lib, [(str(d.Id), f) for d in drivers if meta.get(d, meta.TYPE) == "wall"], name)
            return []                       # the UI reads BuildResults; only the finishes were built

        def editable(self, lib, name):
            return False

        def open_editor(self, doc, lib, name):
            self.activate(doc, lib, name)
            Rhino.RhinoApp.RunScript("_{} _Edit".format(SCRIPTS[kind]), False)

    return FinishStyles(kind, title, key)


def register():
    try:
        from .. import props, styles as uistyles, uicommands
        base = uistyles.KindStyles
    except (ImportError, AttributeError):
        return False
    props.KIND_NAMES.setdefault("siding", ("wall", "walls"))
    props.KIND_NAMES.setdefault("trim", ("wall", "walls"))
    uistyles.register_kind(provider(base, "siding", "Siding", "SD"))
    uistyles.register_kind(provider(base, "trim", "Trim", "TM"))
    uicommands.register_tool(uicommands.Command(
        "Siding", "SD", "MCSiding", "Click wall faces to give them wood siding.", icon="siding", tool=True,
        words="shiplap lap shake shingle batten boards cladding"))
    uicommands.register_tool(uicommands.Command(
        "Trim", "TM", "MCTrim", "Click wall faces to give them base, casings and corners.", icon="trim", tool=True,
        words="base crown casing molding kerf steel reveal"))
    return True
