"""MCDrawRoof (RF): click inside the walls that carry the roof and it sits on top of them, or pick corners (it
then sits at the height of the last roof). Options: Style, Corners, SelectCurves (MCRoof). Shape, pitch and overhang
come from the style; change them in the Properties panel."""

import scriptcontext

from . import drawarea, roof


def params(base, top):
    if base is None:
        return {"base_offset": float((scriptcontext.sticky.get(roof.STICKY) or {}).get("base_offset", 108.0))}
    st = dict(scriptcontext.sticky.get(roof.STICKY) or {})
    st["base_offset"] = round(top - base, 4)
    scriptcontext.sticky[roof.STICKY] = st
    return {"base_offset": st["base_offset"]}


def run():
    return drawarea.run("roof", "roof", params, roof.run, rooms=False)
