"""MCRefresh: bring the drawings, tags, callouts and schedules in line with the model and the sheets. Only drawings
whose part of the model changed are drawn again. With details selected first, those are drawn whether or not they
need it. What was changed on a drawing by hand stays."""

from ..sheets import refresh, watch
from . import sheetui, ui


def run():
    doc = ui.doc()
    book = sheetui.ready(doc)
    if book is None:
        return ui.Result.Nothing
    ids = set()
    for o in doc.Objects.GetSelectedObjects(False, False) or []:
        e = sheetui.drawing_of(book, o)
        if e is not None and not e.d.table:
            ids.add(e.id)
    doc.Objects.UnselectAll()
    watch.enable()
    rep = refresh.run(doc, only=ids or None, progress=sheetui.progress)
    sheetui.tell(rep)
    return ui.Result.Success
