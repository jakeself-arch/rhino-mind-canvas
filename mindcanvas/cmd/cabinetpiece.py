"""MCCabinetPiece: click cabinets in the model to change them.

Do = Type       the cabinet you click becomes a Type: Sink, Drawers, Pantry, Floating shelves, Range opening ... Openings
                for appliances go where you click; the others share the rest of the run equally
     Width      type the width of the cabinet you click (Enter = equal again)
     Hold       the cabinet keeps its exact place when the run changes; click again to let go
     Clear      back to an equal cabinet
     Equalize   drop every typed width in the run you click

Width with Do = Type: 0 = the type's usual width. The run shows as it will be before you click. The
command stays on until Enter or Esc. Its Undo option takes back one click; Rhino's Undo afterwards
takes back everything the command did."""

import scriptcontext

from .. import ask, library, units
from ..cabinets import catalog as cat
from ..cabinets import edit, layout, pieces
from ..viewport import cabinets as view
from . import ui

RI = ask
STICKY = "mindcanvas.cabinetpiece.settings"
DO = ["Type", "Width", "Hold", "Clear", "Equalize"]
DO_LABELS = ["Changes what it is", "Sets its width", "Holds it in place", "Makes it equal again", "Makes the run equal"]
KEYS = [t.key for t in cat.TYPES]
OPTIONS = [cat.option(k) for k in KEYS]


def place(params, run, unit, at, key, width=0.0):
    """The run's params after making `unit` (or the spot `at` inches along the line) a `key`."""
    t = cat.type_of(key)
    row = unit.row if unit.row in t.rows else t.rows[0]
    w = width if width else "own"
    if row == unit.row and (unit.piece is not None and not unit.piece.get("auto") or (t.width is None and not width)):
        return pieces.set_type(params, run, unit, key, w)
    return pieces.put(params, run, row, at, key, w)


class State(object):
    def __init__(self, doc):
        st = scriptcontext.sticky.get(STICKY, {})
        self.doc = doc
        self.do = st.get("do") if st.get("do") in DO else "Type"
        self.key = st.get("key") if st.get("key") in KEYS else "sink"
        self.width = 0.0

    def save(self):
        scriptcontext.sticky[STICKY] = {"do": self.do, "key": self.key}

    def change(self, params, run, unit, at):
        if self.do == "Type":
            return place(params, run, unit, at, self.key, self.width)
        if self.do == "Hold":
            return pieces.set_pin(params, run, unit, not (unit.piece and unit.piece["pin"]))
        if self.do == "Clear":
            return pieces.remove(params, run, unit)
        if self.do == "Equalize":
            return pieces.equalize(params)
        return params

    def text(self):
        if self.do == "Type":
            return "Click: " + cat.label(self.key) + (", " + layout.fmt(self.width) if self.width else "")
        return {"Width": "Click to type its width", "Hold": "Click to hold it in place, or let go",
                "Clear": "Click: back to equal", "Equalize": "Click: the whole run equal"}[self.do]


def ask_width(unit):
    """The typed width, "equal", or None (Esc)."""
    txt = ask.text("Width of this cabinet (empty = equal)", layout.fmt(unit.width) if not unit.equal else "")
    if txt is None:
        return None
    return txt if txt and txt.lower() not in ("equal", "=") else "equal"


def run():
    doc = ui.doc()
    lib = library.get()
    if not edit.runs(doc):
        ui.say("There are no cabinets yet. Draw a run with MCCabinet.")
        return ui.Result.Cancel
    st = State(doc)
    ghost = view.PieceGhost(doc, lib, st.change, st.text)
    done = []                       # (run, its params before) of each click
    while True:
        gp = RI.Custom.GetPoint()
        gp.SetCommandPrompt("Click a cabinet (Enter to finish)")
        gp.AcceptNothing(True)
        gp.PermitObjectSnap(False)
        i_do = ui.add_option_list(gp, "Do", DO, DO.index(st.do), label="A click", labels=DO_LABELS)
        i_type = i_w = -1
        opt_w = ui.length_option(st.width, doc)
        if st.do == "Type":
            i_type = ui.add_option_list(gp, "Type", OPTIONS, KEYS.index(st.key), label="It becomes")
            i_w = ui.add_option_double(gp, "Width", opt_w, label="Width (0 = its usual)")
        gp.AcceptUndo(bool(done))
        gp.MouseMove += ghost.on_mouse_move
        gp.DynamicDraw += ghost.on_draw
        res = gp.Get()
        if res == RI.GetResult.Option:
            oi = gp.OptionIndex()
            if oi == i_do:
                st.do = DO[gp.Option().CurrentListOptionIndex]
            elif oi == i_type:
                st.key, st.width = KEYS[gp.Option().CurrentListOptionIndex], 0.0
            elif oi == i_w:
                w = units.to_inches(doc, opt_w.CurrentValue)
                if w == 0 or 1 <= w <= 240:
                    st.width = w
                else:
                    ui.say("A width is between 1\" and 20', or 0 for the usual one.")
            st.save()
            continue
        if res == RI.GetResult.Undo:
            did, old = done.pop()
            try:
                edit.commit(doc, lib, doc.Objects.FindId(did), old)
            except Exception as ex:
                ui.say("Mind Canvas: {}".format(ex))
            ghost.reload()
            doc.Views.Redraw()
            continue
        if res != RI.GetResult.Point:
            break
        w = gp.Point2d()
        found = ghost.pick(gp.View().ActiveViewport, (w.X, w.Y)) or ghost.found
        if found is None:
            ui.say("Click on a cabinet (the preview shows which one).")
            continue
        drv, ctx, unit, at = found
        try:
            if st.do == "Width":
                typed = ask_width(unit)
                if typed is None:
                    continue
                new = pieces.set_width(ctx.params, ctx.run, unit, None if typed == "equal" else typed)
            else:
                new = st.change(ctx.params, ctx.run, unit, at)
            r = edit.commit(doc, lib, drv, new)
        except Exception as ex:
            ui.say("Mind Canvas: {}".format(ex))
            continue
        done.append((drv.Id, ctx.params))
        ui.report(r, layout.describe(edit.context(doc, lib, doc.Objects.FindId(drv.Id)).run) + ":")
        ghost.reload()
        doc.Views.Redraw()
    return ui.Result.Success if done else ui.Result.Cancel
