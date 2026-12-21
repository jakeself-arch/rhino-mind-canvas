"""What the drawing set commands share: finding the drawing under a click, points on a sheet as points of the drawing."""

import Rhino

from .. import units
from ..sheets import store
from . import ui

RI = Rhino.Input
G = Rhino.Geometry
D = Rhino.DocObjects
NUMBERS = [("Dash_A_101", "A-101"), ("Plain_A101", "A101"), ("Dot_A1_1", "A1.1")]


def drawing_of(book, obj):
    """The Entry an object belongs to: a detail, a title, a tag, a line of the drawing or its section line."""
    if obj is None:
        return None
    did = store.text(obj, store.ID)
    e = book.entries.get(did)
    if e is not None:
        return e
    for p in book.pages:                      # a title or a detail of a copied sheet
        for pl in p.sheet.placed:
            if pl.detail == str(obj.Id):
                return book.entries.get(pl.drawing)
    return None


def pick_drawing(doc, book, prompt, preselect=True):
    go = RI.Custom.GetObject()
    go.SetCommandPrompt(prompt)
    go.SubObjectSelect = False
    go.GroupSelect = False
    go.EnablePreSelect(preselect, True)
    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(lambda o, g, ci: drawing_of(book, o) is not None))
    if go.Get() != RI.GetResult.Object:
        return None
    e = drawing_of(book, go.Object(0).Object())
    doc.Objects.UnselectAll()
    return e


def ask_text(prompt, default):
    """A text, Enter for the default, None for Esc."""
    gs = RI.Custom.GetString()
    gs.SetCommandPrompt(prompt)
    gs.SetDefaultString(default or "")
    gs.AcceptNothing(True)
    r = gs.GetLiteralString()
    if r == RI.GetResult.String:
        return gs.StringResult().strip() or default
    return default if r == RI.GetResult.Nothing else None


def region_on_drawing(doc, book):
    """Drag a rectangle over part of a drawing, on a sheet or inside an activated detail: (Entry, (u0, v0, u1, v1))
    in the drawing's own measures. (None, message) when there is no drawing there, (None, None) for Esc."""
    rc, corners = RI.RhinoGet.GetRectangle()
    if rc != ui.Result.Success or corners is None:
        return None, None
    xs, ys = [p.X for p in corners], [p.Y for p in corners]
    r = (min(xs), min(ys), max(xs), max(ys))
    c = (0.5 * (r[0] + r[2]), 0.5 * (r[1] + r[3]))
    view = doc.Views.ActiveView
    if isinstance(view, Rhino.Display.RhinoPageView) and view.PageIsActive:
        k = store.page_inch(doc)
        page = book.page(str(view.MainViewport.Id))
        for pl in page.sheet.placed if page else ():
            q = [v * k for v in pl.rect]
            e = book.entries.get(pl.drawing)
            if e is not None and not e.d.table and q[0] <= c[0] <= q[2] and q[1] <= c[1] <= q[3]:
                f = e.d.scale * units.inch_scale(doc) / k
                b = e.d.crop
                m = (0.5 * (b[0] + b[2]) - 0.5 * (q[0] + q[2]) * f, 0.5 * (b[1] + b[3]) - 0.5 * (q[1] + q[3]) * f)
                return e, (m[0] + r[0] * f, m[1] + r[1] * f, m[0] + r[2] * f, m[1] + r[3] * f)
        return None, "Draw the rectangle over a drawing on a sheet."
    for e in book.entries.values():
        b = e.d.board_crop()
        if not e.d.table and b[0] <= c[0] <= b[2] and b[1] <= c[1] <= b[3]:
            return e, (r[0] - e.d.board[0], r[1] - e.d.board[1], r[2] - e.d.board[0], r[3] - e.d.board[1])
    return None, "Draw the rectangle over a drawing on a sheet."


def place_text(book, did):
    """'3 on A-301', for messages."""
    n = book.places().get(did)
    return "not on a sheet" if n is None else ("{} on {}".format(n[0], n[1]) if n[0] else "on {}".format(n[1]))


def tell(rep):
    ui.say(rep.text())
    for e, msg in rep.failed:
        ui.say("  {} could not be drawn and keeps its old lines: {}".format(e.d.title, msg))
    for m in rep.notes:
        ui.say("  " + m)


def progress(n, total, title):
    Rhino.RhinoApp.SetCommandPrompt("Drawing {} of {}: {}".format(n + 1, total, title))


def show_page(doc, page_id):
    v = doc.Views.Find(store.guid(page_id))
    if v is not None:
        doc.Views.ActiveView = v
        v.Redraw()


def ready(doc):
    """The book of a model that has drawings, or None with a message."""
    book = store.read(doc)
    if not book.entries:
        ui.say("This model has no sheets yet. MCSheets makes them.")
        return None
    return book

