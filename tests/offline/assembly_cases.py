"""The floors, roofs, curtain walls and stairs that tests/offline/golden holds a record of. Dimensions in feet for the
lines, inches for the settings. tests/test_older_tools.py builds the same ones in Rhino, so nothing here needs a stand-in."""
import collections

Arc = collections.namedtuple("Arc", "cx cy r start sweep turn")         # degrees; turn: 1 counterclockwise, -1 clockwise
BOX = [(0, 0), (30, 0), (30, 20), (0, 20)]
ELL = [(0, 0), (30, 0), (30, 12), (18, 12), (18, 26), (0, 26)]
SKEW = [(0, 0), (28, 3), (26, 21), (-2, 18)]                     # no right angles
NOTCH = [(0, 0), (12, 0), (15, 6), (18, 0), (31, 2), (27, 19), (16, 16), (15, 9), (13, 17), (-3, 14)]        # corners that point in
TURNED = [(0, 0), (24, 7), (18.75, 25), (-5.25, 18)]              # square, not along x and y

SHINGLE, CATH, SHED, LOW = ("Roof - Asphalt Shingle / 2x8 Rafters, Vented Attic", "Roof - Asphalt Shingle / 2x10 Rafters, Cathedral",
                            "Roof - Asphalt Shingle / 2x10 Rafters, Shed", "Roof - Low Slope Membrane / 2x10 Joists")
METAL = {"overrides": {"Rafters": {"system": "metal"}}}


def roofs():
    out = {}
    for tag, n in (("attic", SHINGLE), ("cathedral", CATH), ("shed", SHED), ("low slope", LOW)):
        for what, line in (("box", BOX), ("L", ELL), ("turned", TURNED), ("skew", SKEW)):
            out["{}, {}".format(tag, what)] = (n, line, {"base_offset": 108})
    out["attic, plain"] = (SHINGLE, BOX, {"base_offset": 108, "lod": "schematic"})
    out["attic, design"] = (SHINGLE, BOX, {"base_offset": 108, "lod": "design"})
    out["low slope, plain"] = (LOW, BOX, {"base_offset": 108, "lod": "schematic"})
    out["attic, ridge the short way"] = (SHINGLE, BOX, {"base_offset": 108, "ridge": "short", "pitch": 10, "overhang": 24, "rake": 0})
    out["shed, flipped"] = (SHED, BOX, {"base_offset": 120, "flip": True, "pitch": 4})
    out["attic, metal"] = (SHINGLE, BOX, dict(METAL, base_offset=108))
    out["shed, metal"] = (SHED, BOX, dict(METAL, base_offset=108))
    out["low slope, metal L"] = (LOW, ELL, dict(METAL, base_offset=108))
    out["attic, no trim"] = (SHINGLE, BOX, {"base_offset": 108, "trim": {"fascia": False, "subfascia": False, "soffit": False, "gutter": None,
                                                                          "rake_board": False, "barge": False}})
    out["cathedral, no overhang"] = (CATH, BOX, {"base_offset": 108, "overhang": 0, "rake": 0})
    return dict((k, ("roof",) + v + (True,)) for k, v in out.items())


def floors():
    out = {}
    for tag, n in (("2x10", "Floor - 2x10 Wood Joists, Plywood"), ("I-joist", 'Floor - 11-7/8" I-Joist, OSB'),
                   ("metal", 'Floor - 10" Metal Joists, Plywood'), ("deck", 'Floor - Concrete on Metal Deck / 10" Metal Joists'),
                   ("truss", 'Floor - 18" Open Web Truss, OSB'), ("slab", 'Floor - Slab on Grade, 4"')):
        for what, line in (("box", BOX), ("L", ELL), ("turned", TURNED), ("skew", SKEW)):
            out["{}, {}".format(tag, what)] = (n, line, {})
    out["deck, notched"] = ('Floor - Concrete on Metal Deck / 10" Metal Joists', NOTCH, {})
    out["2x10, plain"] = ("Floor - 2x10 Wood Joists, Plywood", BOX, {"lod": "schematic"})
    out["2x10, design"] = ("Floor - 2x10 Wood Joists, Plywood", BOX, {"lod": "design"})
    out["2x10, the long way, top at the line"] = ("Floor - 2x10 Wood Joists, Plywood", BOX, {"span": "long", "reference": "top"})
    out["2x10, 30 degrees"] = ("Floor - 2x10 Wood Joists, Plywood", BOX, {"span": 30})
    return dict((k, ("floor",) + v + (True,)) for k, v in out.items())


def curtain_walls():
    out = {}
    names = (("captured", "CW - Captured, Aluminum 2-1/2 x 6"), ("four side", "CW - 4-Side SSG, Aluminum 2-1/2 x 6"),
             ("two side", "CW - 2-Side SSG, Aluminum 2-1/2 x 6"), ("butt", "CW - Butt Glazed, Captured Head + Sill"),
             ("fins", "CW - Butt Glazed, Glass Fins"), ("unitized", "CW - Unitized, Aluminum 3 x 6"),
             ("steel", "CW - Captured, Steel 2 x 6"), ("timber", "CW - Captured, Timber 3 x 7-1/2"))
    for tag, n in names:
        out[tag + ", straight"] = (n, [(0, 0), (20, 0)], {"height": 160})
        out[tag + ", corner"] = (n, [(0, 0), (12, 0), (12, -9)], {"height": 160})
        out[tag + ", arc"] = (n, Arc(0, 0, 14, 90, 60, -1), {"height": 160})
    c = names[0][1]
    out["captured, plain"] = (c, [(0, 0), (12, 0), (12, -9)], {"height": 160, "lod": "schematic"})
    out["captured, design"] = (c, [(0, 0), (12, 0), (12, -9)], {"height": 160, "lod": "design"})
    out["captured, inside corner, turned"] = (c, [(0, 0), (9, 3), (6, 14)], {"height": 120})
    out["captured, bays by list, anchors"] = (c, [(0, 0), (20, 0)], {"height": 160, "grid": "list", "bays": [60, 30], "slabs": [120],
                                                                   "infill": {"rows": ["vision", "shadow_box", "spandrel"]}})
    out["captured, metal panels"] = (c, [(0, 0), (20, 0)], {"height": 160, "spandrel": {"panel": "metal"}, "base_offset": 6, "flip": True})
    out["captured, closed"] = (c, [(0, 0), (12, 0), (12, 10), (0, 10), (0, 0)], {"height": 120})
    return dict((k, ("curtain_wall",) + v + (False,)) for k, v in out.items())


def stairs():
    out = {}
    for tag, n in (("concrete", "Stair - Concrete"), ("solid", "Stair - Solid Mass"), ("open", "Stair - Open Wood Treads")):
        out[tag + ", straight"] = (n, [(0, 0), (15, 0)], {"height": 120, "width": 42})
        out[tag + ", L"] = (n, [(0, 0), (12, 0), (12, 9)], {"height": 120, "width": 42, "side": "right"})
        out[tag + ", U"] = (n, [(0, 0), (12, 0), (12, 9), (0, 9)], {"height": 132, "width": 48, "side": "right", "flip": True})
        out[tag + ", curved"] = (n, Arc(0, 0, 12, 0, 90, 1), {"height": 120, "width": 42, "side": "right"})
        out[tag + ", two floors"] = (n, [(0, 0), (32, 0)], {"height": 120, "width": 42, "floors": 2, "landing_count": 1, "base_offset": -12})
    return dict((k, ("stair",) + v + (False,)) for k, v in out.items())


ALL = {"roofs": roofs, "floors": floors, "curtain_walls": curtain_walls, "stairs": stairs}
