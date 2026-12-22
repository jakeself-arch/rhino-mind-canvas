"""MCEditCurtainWall: the grid, joints and infill of selected curtain walls. Each change in the panel shows at once.

Grid (Equal / Fixed / List / Custom = the editor's grid lines), Bay widths, Transoms (heights), Rows (infill per row,
bottom to top: V = vision, S = spandrel, B = shadow box), Mullion (profile), Spandrels (glass / metal), Slab tops (anchor
heights), Stack joints (unitized). Buttons: Grid editor (MCCurtainGrid), Click panels (each click goes vision, spandrel,
shadow box and rebuilds), Clear clicked panels."""

from .. import ask, engine, library, meta, props, units
from ..kinds import curtainwall as cwkind
from ..curtainwall import settings as cwsettings
from . import liveedit, ui

RI = ask
INFILL_CODES = {"v": "vision", "s": "spandrel", "b": "shadow_box", "sb": "shadow_box"}
CYCLE = ["vision", "spandrel", "shadow_box"]


def parse_lengths(text):
    out = []
    for tok in text.replace(";", ",").split(","):
        tok = tok.strip()
        if tok:
            out.append(round(units.parse_length(tok), 4))
    return out


def parse_rows(text):
    out = []
    for tok in text.replace(";", ",").replace(" ", ",").split(","):
        tok = tok.strip().lower()
        if not tok:
            continue
        t = INFILL_CODES.get(tok, tok)
        if t not in cwsettings.INFILLS:
            raise ValueError("'{}' is not a kind of panel. Type V, S or B for each row.".format(tok))
        out.append(t)
    return out


def fmt_lengths(vals):
    out = []
    for v in vals:
        if isinstance(v, dict):     # a transom crossing some bays (the grid editor)
            out.append(units.format_inches(units.parse_length(v.get("z", 0))) + " (part)")
        else:
            out.append(units.format_inches(units.parse_length(v)))
    return ", ".join(out) or "none"


def fmt_rows(rows):
    inv = {"vision": "V", "spandrel": "S", "shadow_box": "B"}
    return ",".join(inv.get(r, r) for r in rows)


def pick_cells(doc, drv):
    """Click cells of one curtain wall: each click cycles its infill and rebuilds."""
    lib = library.get()
    n = 0
    while True:
        go = RI.Custom.GetObject()
        go.SetCommandPrompt("Click a panel to cycle vision / spandrel / shadow box (Enter to finish)")
        go.SubObjectSelect = False
        go.GroupSelect = False
        go.AcceptNothing(True)
        did = str(drv.Id)
        go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(
            lambda o, g, ci: meta.get(o, meta.DRIVER) == did))
        if go.Get() != RI.GetResult.Object:
            break
        ref = go.Object(0)
        pt = ref.SelectionPoint()
        if not pt.IsValid:
            pt = ref.Object().Geometry.GetBoundingBox(True).Center
        doc.Objects.UnselectAll()
        drv = doc.Objects.FindId(drv.Id)
        ctx = cwkind.make_context(doc, lib, drv, meta.get(drv, meta.ASSEMBLY), meta.params(drv))
        hit = ctx.grid.cell_at(pt)
        if hit is None:
            continue
        cur = ctx.grid.infill(*hit)
        nxt = CYCLE[(CYCLE.index(cur) + 1) % len(CYCLE)] if cur in CYCLE else "vision"
        infill = dict(ctx.cw.get("infill") or {})
        cells = dict(infill.get("cells") or {})
        cells["{},{}".format(*hit)] = nxt
        infill["cells"] = cells
        infill.setdefault("rows", ctx.grid.row_types)
        r = engine.update_params(doc, drv, {"infill": infill}, lib)
        drv = doc.Objects.FindId(r.driver_id)
        ui.say("Cell {} -> {}".format(hit, nxt))
        n += 1
        doc.Views.Redraw()
    return n


def _now(lib, d):
    return cwsettings.merged(lib.assembly(meta.get(d, meta.ASSEMBLY)), meta.params(d))


def _list(key, extra=None):
    """A list of lengths as one text: 60, 30."""
    def get(lib, d):
        t = fmt_lengths(_now(lib, d).get(key) or [])
        return "" if t == "none" else t

    def put(lib, d, text):
        vals = parse_lengths(text)
        return dict({key: vals}, **(extra or {}) if vals else {})
    return get, put


def _set_transoms(lib, d, text):
    if any(isinstance(t, dict) for t in _now(lib, d).get("transoms") or []):
        ui.say("  Typed transoms cross every bay. Grid editor has the ones that cross only some.")
    return {"transoms": parse_lengths(text.replace("(part)", ""))}


def _rows(lib, d):
    return fmt_rows((_now(lib, d).get("infill") or {}).get("rows") or ["vision"])


def _set_rows(lib, d, text):
    return {"infill": dict(_now(lib, d).get("infill") or {}, rows=parse_rows(text) or ["vision"])}


def _spandrel(lib, d):
    return "metal" if str(_now(lib, d)["spandrel"].get("panel", "glass")).lower() == "metal" else "glass"


def _mullions(lib):
    return sorted(n for n, pr in lib.data["profiles"].items() if pr.get("family") == "cw_mullion")


def fields(lib):
    F, L = props.Field, _list
    lengths = lambda t: parse_lengths(t.replace("(part)", ""))
    own = {"grid": F("grid", "Grid", "choice", cwsettings.GRIDS, get=lambda lib, d: str(_now(lib, d).get("grid", "equal"))),
           "bays": F("bays", "Bay widths (60, 30)", "text", get=L("bays")[0], put=L("bays", {"grid": "list"})[1], check=lengths),
           "transoms": F("transoms", "Transoms at (30, 10'-6)", "text", get=L("transoms")[0], put=_set_transoms, check=lengths),
           "rows": F("rows", "Rows from below (V, S, B)", "text", get=_rows, put=_set_rows, check=parse_rows),
           "mullion": F("mullion", "Mullion", "choice", _mullions(lib), get=lambda lib, d: str(_now(lib, d)["mullion"])),
           "spandrel": F("spandrel", "Spandrels are", "choice", ("glass", "metal"), get=_spandrel,
                         put=lambda lib, d, v: {"spandrel": dict(meta.params(d).get("spandrel") or {}, panel=v)}),
           "slabs": F("slabs", "Slab tops at", "text", get=L("slabs")[0], put=L("slabs")[1], check=parse_lengths),
           "stack": F("stack", "Stack joints at", "text", get=L("stack")[0], put=L("stack")[1], check=parse_lengths)}
    out = []
    for f in props.fields(cwkind.KIND):
        out.append(f)
        if f.key == "spacing":
            out += [own[k] for k in ("grid", "bays", "transoms", "rows", "mullion", "spandrel", "slabs", "stack")]
    return out


def cells(ds):
    n = pick_cells(ui.doc(), ds[0])
    ui.say("{} panel{} changed.".format(n, "" if n == 1 else "s"))


def clear_cells(ds):
    doc, lib = ui.doc(), library.get()
    for d in ds:
        ui.report(engine.update_params(doc, d, {"infill": dict(_now(lib, d).get("infill") or {}, cells={})}, lib), "Updated:")


def grid_editor(ds):
    from ..eto import cwgrid
    cwgrid.open_editor(ui.doc(), ds[0], library.get())
    return "end"


def run():
    drivers = ui.select_drivers("Select curtain walls to edit", kind=cwkind.KIND)
    if not drivers:
        return ui.Result.Cancel
    return liveedit.run(drivers, fields(library.get()), [("Editor", "Grid editor", grid_editor), ("Cell", "Click panels", cells),
                                                         ("ClearCells", "Clear clicked panels", clear_cells)])
