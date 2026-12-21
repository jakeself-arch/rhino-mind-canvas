"""What runs and cabinets there are, and their sizes (inches). Plain Python.

Published sizes the defaults come from (links in docs/CABINETS.md):
    base cabinets 34-1/2 high (36 with a 1-1/2 counter), 24 deep; wall cabinets 12 deep, their
    bottom 54 off the floor (18 above the counter), 30 / 36 / 42 high; tall cabinets 84 / 90 / 96
    high; widths in steps of 3; toe kick 4-1/2 high; top drawer 6 high; lazy susan 36 along each
    wall; vanities 21 deep; range 30, dishwasher 24, refrigerator 36 wide; 15 of knee space at a
    36 high counter. Open shelves: the first 18 above the counter, 12 to 15 clear between them, 1-1/2 to 2
    thick, 10 to 12 deep; brackets up to 32 apart; plate rack dowels 2 on center.
"""

BASE, UPPER = "base", "upper"

# -- runs -----------------------------------------------------------------------------------------
# Defaults of every run setting; RUNS[name] changes some of them, the driver's params win over both.
SETTINGS = {
    "side": "right",          # the cabinets stand right | left of the line in the direction it was drawn
    "max_width": 36,          # no equal cabinet gets wider than this
    "count": 0,               # this many equal cabinets in the bottom row (0 = as many as max_width asks for)
    "snap": 0,                # equal widths rounded down to this step, the rest as filler (0 = exact)
    "base": True,
    "base_height": 34.5,      # without the counter
    "base_depth": 24,
    "base_fill": "door_drawer",   # the equal cabinets of the bottom row
    "uppers": True,
    "upper_bottom": 54,
    "upper_height": 36,
    "upper_depth": 12,
    "upper_fill": "doors",
    "align_uppers": False,    # wall cabinets take the joints of the cabinets under them
    "tall_height": 90,        # to the top of the wall cabinets
    "counter": True,
    "counter_back": 0,        # counter past the back (islands: seating)
    "back": "wall",           # wall | finished: the back shows
    "corner": "susan",        # susan (L-shaped) | diagonal | blind
    "left_end": "wall",       # wall | open (counter overhangs) | panel (3/4 end panel) | filler
    "right_end": "wall",
    "openings": True,         # wall cabinets stop at windows, base cabinets at doors
    "base_offset": 0,         # the floor above the line
    "shelf_count": 0,         # shelves above each other in open shelving (0 = about every 14)
    "ceiling": 96,            # where the rods of hanging shelves end
    "dims": "none",           # none | plan | elevation | both
    "lod": "detail",
}

RUNS = {
    "kitchen": {},
    "base": {"uppers": False},
    "wall": {"base": False},
    "tall": {"uppers": False, "base_fill": "pantry", "counter": False, "max_width": 30},
    "vanity": {"uppers": False, "base_depth": 21, "max_width": 30},
    "island": {"uppers": False, "back": "finished", "counter_back": 15, "left_end": "open", "right_end": "open"},
    "bookcase": {"base_height": 28.5, "base_depth": 18, "base_fill": "doors", "upper_bottom": 30, "upper_height": 60,
                 "upper_fill": "open", "align_uppers": True},
    "shelves": {"base": False, "upper_fill": "floating", "upper_height": 30, "upper_depth": 10, "left_end": "open", "right_end": "open"},
    "bench": {"uppers": False, "base_height": 16.5, "base_depth": 18, "base_fill": "drawer"},
}
RUN_NAMES = ("kitchen", "base", "wall", "tall", "vanity", "island", "bookcase", "shelves", "bench")
SIDES = ("left", "right")
BACKS = ("wall", "finished")
CORNERS = ("susan", "diagonal", "blind")
ENDS = ("wall", "open", "panel", "filler")
DIMS = ("none", "plan", "elevation", "both")
LODS = ("schematic", "design", "detail")

CORNER_LEG = 12.0            # an L-shaped / diagonal corner cabinet: the row's depth + this along each wall
BLIND_FILLER = 3.0           # clear strip each side of a blind corner so doors and drawers open
END_FILLER = 1.5
END_PANEL = 0.75
OPENING_MARGIN = 3.0         # wall cabinets keep this far from a window (its casing)
MIN_CABINET = 6.0            # narrower than this a leftover becomes a filler
PAIR_OVER = 24.0             # wider than this a cabinet gets two doors

# -- cabinets ---------------------------------------------------------------------------------------
class Type(object):
    """One kind of cabinet. width None = it shares the run equally; slot = an opening for a fixture
    of that name (fixtures.py); tall = it stands through both rows; boards = open shelves that run on
    through their neighbors (shelving.py)."""

    def __init__(self, key, label, rows, width=None, tall=False, slot=None, counter=True, boards=False):
        self.key, self.label, self.rows = key, label, rows
        self.width, self.tall, self.slot, self.counter, self.boards = width, tall, slot, counter, boards


TYPES = [
    Type("door_drawer", "Drawer over doors", (BASE,)),
    Type("doors", "Doors", (BASE, UPPER)),
    Type("drawers", "Three drawers", (BASE,)),
    Type("drawers_4", "Four drawers", (BASE,)),
    Type("drawer", "One drawer", (BASE,)),
    Type("sink", "Sink base", (BASE,), 36, slot="sink"),
    Type("trash", "Pull-out", (BASE,), 18),
    Type("open", "Open box shelves", (BASE, UPPER)),
    Type("cubbies", "Cubbies", (BASE, UPPER)),
    Type("drawer_open", "Drawer over open shelf", (BASE,)),
    Type("legs", "Open legs, low shelf", (BASE,)),
    Type("floating", "Floating shelves", (UPPER,), boards=True),
    Type("bracket", "Bracket shelves", (UPPER,), boards=True),
    Type("hanging", "Hanging shelves", (UPPER,), boards=True),
    Type("frame", "Metal frame shelves", (UPPER,), boards=True),
    Type("plate_rack", "Plate rack", (UPPER,)),
    Type("glass", "Glass doors", (UPPER,)),
    Type("cooktop", "Cooktop base", (BASE,), 36, slot="cooktop"),
    Type("range", "Range opening", (BASE,), 30, slot="range", counter=False),
    Type("dishwasher", "Dishwasher opening", (BASE,), 24, slot="dishwasher"),
    Type("undercounter", "Undercounter opening", (BASE,), 24, slot="undercounter"),
    Type("knee", "Knee space", (BASE,), 30),
    Type("hood", "Hood opening", (UPPER,), 30, slot="hood"),
    Type("gap", "Gap", (BASE, UPPER), 36, counter=False),
    Type("pantry", "Pantry", (BASE,), 24, tall=True, counter=False),
    Type("tall_open", "Tall box shelves", (BASE,), 30, tall=True, counter=False),
    Type("frame_tall", "Tall metal frame shelves", (BASE,), 36, tall=True, counter=False, boards=True),
    Type("oven", "Oven cabinet", (BASE,), 33, tall=True, slot="oven", counter=False),
    Type("fridge", "Refrigerator surround", (BASE,), 37.5, tall=True, slot="fridge", counter=False),
]
BY_KEY = dict((t.key, t) for t in TYPES)
STRIPS = ("filler", "panel")      # made by the layout, never picked


def type_of(key):
    t = BY_KEY.get(key)
    if t is None:
        raise ValueError("Unknown cabinet '{}'. Known: {}.".format(key, ", ".join(x.key for x in TYPES)))
    return t


def types_for(row):
    return [t for t in TYPES if row in t.rows]


def fills(row):
    """The types that can be a row's usual, equal cabinets."""
    return [t for t in types_for(row) if t.width is None or t.tall and not t.slot]


def option(key):
    """A type's name on the command line."""
    return "".join(w.capitalize() for w in key.split("_"))


def label(key):
    if key in STRIPS:
        return {"filler": "Filler", "panel": "End panel"}[key]
    return type_of(key).label
