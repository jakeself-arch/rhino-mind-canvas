"""User-text metadata linking driver curves to their generated parts."""

import json

import System

KIND = "mc.kind"            # "driver" | "part"
ASSEMBLY = "mc.assembly"    # assembly name (driver)
PARAMS = "mc.params"        # JSON params (driver)
TYPE = "mc.type"            # assembly kind: "wall", ... (driver)
DRIVER = "mc.driver"        # driver id (part)
LAYER = "mc.layer"          # assembly layer name, e.g. "Framing" (part)
ROLE = "mc.role"            # "stud", "plate", "brick", "solid", ... (part)
MATERIAL = "mc.material"    # material name (part)
EXTRA_PREFIX = "mc.x."      # free-form per-part data, e.g. mc.x.length
JOINED = "mc.joined"        # ids of the assemblies joined to this one at its last build (driver)
SELF = "mc.self"            # a driver's own id at its last build: a copy carries the id of what it was copied from
OPENINGS = "mc.openings"    # JSON [[type, params], ...] of its windows and doors at its last build, for its copies
HOME = "mc.home"            # id of the layer a curve / solid was on before Mind Canvas moved it

DRIVER_KIND = "driver"
PART_KIND = "part"
MASS_KIND = "mass"          # a solid that controls drivers (mindcanvas/masses.py)


def get(obj, key, default=None):
    v = obj.Attributes.GetUserString(key)
    return default if v is None or v == "" else v


def is_driver(obj):
    return obj is not None and get(obj, KIND) == DRIVER_KIND


def is_part(obj):
    return obj is not None and get(obj, KIND) == PART_KIND


def is_mass(obj):
    return obj is not None and get(obj, KIND) == MASS_KIND


def params(obj):
    raw = get(obj, PARAMS)
    return json.loads(raw) if raw else {}


def write_driver(doc, obj, kind, assembly, prm):
    attrs = obj.Attributes.Duplicate()
    attrs.SetUserString(KIND, DRIVER_KIND)
    attrs.SetUserString(TYPE, kind)
    attrs.SetUserString(ASSEMBLY, assembly)
    attrs.SetUserString(PARAMS, json.dumps(prm, sort_keys=True))
    doc.Objects.ModifyAttributes(obj, attrs, True)


def remember_home(doc, attrs):
    """Before Mind Canvas moves a curve / solid to its own layer: keep the layer it is on, so a
    released object (strip) goes back there. The first home is kept."""
    if not attrs.GetUserString(HOME) and 0 <= attrs.LayerIndex < doc.Layers.Count:
        attrs.SetUserString(HOME, str(doc.Layers[attrs.LayerIndex].Id))


def strip(doc, obj, layer_index=None):
    """Make a driver / mass a plain object again: every mc.* user text removed, on layer_index
    (when given). Returns the object."""
    attrs = obj.Attributes.Duplicate()
    keys = attrs.GetUserStrings()
    for k in list(keys.AllKeys) if keys is not None else []:
        if k and k.startswith("mc."):
            attrs.DeleteUserString(k)
    if layer_index is not None and layer_index >= 0:
        attrs.LayerIndex = layer_index
    doc.Objects.ModifyAttributes(obj, attrs, True)
    return doc.Objects.FindId(obj.Id)


def driver_of(doc, obj):
    """The driver object for a driver or a part, else None."""
    if is_driver(obj):
        return obj
    if is_part(obj):
        did = get(obj, DRIVER)
        if did:
            return doc.Objects.FindId(System.Guid(did))
    return None


def parts_of(doc, driver_id):
    found = doc.Objects.FindByUserString(DRIVER, str(driver_id), True)
    return list(found) if found else []


def all_drivers(doc, kind=None):
    found = doc.Objects.FindByUserString(KIND, DRIVER_KIND, True)
    out = list(found) if found else []
    if kind:
        out = [o for o in out if get(o, TYPE) == kind]
    return out


def joined_ids(obj):
    raw = get(obj, JOINED)
    return set(x for x in raw.split(",") if x) if raw else set()


def write_built(doc, obj, joined, openings=None, group=None):
    """What a driver remembers from its build: the joined assemblies (rebuilt when it changes or is deleted), its own
    id, its windows and doors. group: the Rhino group its line belongs to. Nothing is written when all is as it was.
    Returns whether something was."""
    text = {JOINED: ",".join(sorted(joined)), SELF: str(obj.Id)}
    if openings is not None:
        text[OPENINGS] = json.dumps(openings, sort_keys=True) if openings else ""
    todo = dict((k, v) for k, v in text.items() if (get(obj, k) or "") != v)
    lone = group is not None and group not in (obj.Attributes.GetGroupList() or [])
    if not todo and not lone:
        return False
    attrs = obj.Attributes.Duplicate()
    for k, v in todo.items():
        if v or k == JOINED:
            attrs.SetUserString(k, v)
        else:
            attrs.DeleteUserString(k)
    if lone:
        attrs.AddToGroup(group)
    doc.Objects.ModifyAttributes(obj, attrs, True)
    return True
