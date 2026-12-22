"""MCDrawCurtain (CW): draw curtain walls with the active style, one after the other, until Esc. The whole grid shows under
the mouse, with its bays counted. Options while drawing: Style, Height, Spacing, Flip, Arc, Close, Undo. With curves
selected it turns them into curtain walls instead (MCCurtainWall)."""

from .. import ask, library, units
from ..kinds import curtainwall as cwkind
from . import chain, ui
from .drawwall import selected_curves

RI = ask


class CurtainSettings(object):
    def __init__(self, doc, lib):
        self.doc, self.lib, self.flip, self.name = doc, lib, False, None
        self.use(ui.current_assembly(lib, cwkind.KIND, doc))

    def use(self, name):
        if not name or name == self.name:
            return False
        self.name = name
        asm = self.lib.assembly(name)
        self.own = units.parse_length(asm.get("spacing", 60))
        self.height = ui.length_option(units.parse_length(asm.get("default_height", "13'-4\"")), self.doc)
        self.spacing = ui.length_option(self.own, self.doc)
        return True

    def style_changed(self):
        from .. import launch
        changed = self.use(ui.current_assembly(self.lib, cwkind.KIND, self.doc))
        launch.drawing_with(self.name)
        return changed

    def options(self, gp):
        self.i_style = ui.add_option_style(gp, self.lib, cwkind.KIND, self.name)
        ui.add_option_double(gp, "Height", self.height)
        ui.add_option_double(gp, "Spacing", self.spacing)
        self.opt_flip = RI.Custom.OptionToggle(self.flip, "No", "Yes")
        ui.add_option_toggle(gp, "Flip", self.opt_flip)

    def picked(self, gp):
        if gp.OptionIndex() == self.i_style:
            ui.style_option(gp, self.lib, cwkind.KIND)
            self.style_changed()
        self.flip = bool(self.opt_flip.CurrentValue)
        for opt, least, default, what in ((self.height, 12.0, 160.0, "height"), (self.spacing, 6.0, self.own, "spacing")):
            if units.to_inches(self.doc, opt.CurrentValue) < least:
                ui.say("The {} needs to be at least {:.0f}\".".format(what, least))
                opt.CurrentValue = units.to_model(self.doc, default)
        return True

    def params(self):
        p = {"height": round(units.to_inches(self.doc, self.height.CurrentValue), 4), "flip": self.flip, "lod": "detail"}
        sp = round(units.to_inches(self.doc, self.spacing.CurrentValue), 4)
        if abs(sp - self.own) > 1e-3:
            p["spacing"] = sp
        return p

    def band(self):
        from ..viewport import curtain
        return curtain.Band(self.doc, self.lib, self.name, self.params())

    def remember(self):
        pass


def run():
    doc = ui.doc()
    if selected_curves(doc):
        from . import curtainwall
        return curtainwall.run()
    lib = library.get()
    s = CurtainSettings(doc, lib)
    if s.name is None:
        ui.say("There are no curtain wall styles in the library.")
        return ui.Result.Cancel
    doc.Objects.UnselectAll()
    return chain.Loop(doc, lib, "curtain wall").run("curtain wall", s)
