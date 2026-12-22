"""MCDrawWall (W): draw walls with the active style, one after the other, until Esc.

Click points, Enter finishes a wall and the next click starts another one. Options while drawing: Style, Height,
Location (which line of the wall you draw), Flip, Arc, Close, Undo. With curves selected, W turns them into
walls instead (MCWall)."""

import scriptcontext
import Rhino

from .. import ask, library, meta, units
from ..kinds import wall as wallkind
from . import chain, ui
from .wall import REF_OPTIONS, STICKY

RI = ask


class WallSettings(object):
    def __init__(self, doc, lib):
        self.doc, self.lib = doc, lib
        self.st = dict(scriptcontext.sticky.get(STICKY) or {})
        self.flip = bool(self.st.get("flip", False))
        self.name = None
        self.use(ui.current_assembly(lib, "wall", doc))

    def use(self, name):
        if not name or name == self.name:
            return False
        asm = self.lib.assembly(name)
        first = self.name is None
        self.name = name
        if first:
            self.height = ui.length_option(units.parse_length(self.st.get("height", asm.get("default_height", "10'"))), self.doc)
        self.reference = asm.get("default_reference", self.st.get("reference", "center"))
        return True

    def style_changed(self):
        """Another style became active (a click in the panel) while the tool is on."""
        from .. import launch
        changed = self.use(ui.current_assembly(self.lib, "wall", self.doc))
        launch.drawing_with(self.name)
        return changed

    def options(self, gp):
        self.i_style = ui.add_option_style(gp, self.lib, "wall", self.name)
        ui.add_option_double(gp, "Height", self.height)
        self.i_ref = ui.add_option_list(gp, "Location", REF_OPTIONS, wallkind.REFERENCES.index(self.reference), label="Location line")
        self.opt_flip = RI.Custom.OptionToggle(self.flip, "No", "Yes")
        ui.add_option_toggle(gp, "Flip", self.opt_flip, label="Finish on the other side")

    def picked(self, gp):
        i = gp.OptionIndex()
        if i == self.i_style:
            ui.style_option(gp, self.lib, "wall")
            self.style_changed()
        elif i == self.i_ref:
            self.reference = wallkind.REFERENCES[gp.Option().CurrentListOptionIndex]
        self.flip = bool(self.opt_flip.CurrentValue)
        if units.to_inches(self.doc, self.height.CurrentValue) < 1.0:
            ui.say("A wall needs a height above zero.")
            self.height.CurrentValue = units.to_model(self.doc, 120.0)
        return True

    def params(self):
        return {"height": round(units.to_inches(self.doc, self.height.CurrentValue), 4), "reference": self.reference,
                "flip": self.flip, "lod": self.st.get("lod", "detail")}

    def band(self):
        from ..viewport import ghost
        return ghost.WallBand(self.doc, self.lib, self.name, self.params())

    def remember(self):
        self.st = self.params()
        scriptcontext.sticky[STICKY] = dict(self.st)


def selected_curves(doc, closed=False):
    """Plain curves in the selection (nothing Rhino Mind made)."""
    out = [o for o in doc.Objects.GetSelectedObjects(False, False)
           if isinstance(o.Geometry, Rhino.Geometry.Curve) and not meta.is_driver(o) and not meta.is_part(o)]
    return [o for o in out if o.Geometry.IsClosed] if closed else out


def run():
    doc = ui.doc()
    if selected_curves(doc):
        from . import wall
        return wall.run()
    lib = library.get()
    s = WallSettings(doc, lib)
    if s.name is None:
        ui.say("There are no wall styles yet. MCLibrary shows where they come from.")
        return ui.Result.Cancel
    doc.Objects.UnselectAll()
    return chain.Loop(doc, lib, "wall").run("wall", s)
