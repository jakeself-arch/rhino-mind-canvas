"""Everything the UI can start, in one table: the bottom toolbar, the search box (Ctrl+K), the right-click
menu and the short keys all read it. Plain Python (no Rhino): tests/offline/test_uicommands.py.

    Command(name, key, command, about, icon=..., tool=True, kinds=..., words=...)
        name      what it is called                    key     its short name typed in Rhino ("W")
        command   the Rhino command it runs            icon    a name in the design tokens (toolbar tools)
        tool      stays on until Esc                   kinds   what it acts on (None: nothing selected needed)
        words     more words the search finds it by

    register(Command)           add a command (or replace the one that runs the same Rhino command)
    register_tool(Command)      the same, and give it a place in the toolbar
    search(text)                the commands that match, best first
    grouped(installed, text)    every command in the order of the Commands tab, [(group, [Command])]
    menu_for(kind, state)       the right-click menu of what is selected
"""


class Command(object):
    def __init__(self, name, key, command, about, icon=None, tool=False, kinds=None, words="", danger=False):
        self.name, self.key, self.command, self.about = name, key, command, about
        self.icon, self.tool, self.kinds, self.words, self.danger = icon, tool, kinds, words, danger

    def __repr__(self):
        return "Command({})".format(self.command)


WALLS = ("wall",)
VERTICAL = ("wall", "curtain_wall")
ANY = ("wall", "curtain_wall", "floor", "roof", "stair", "opening")

SELECT = Command("Select", "V", "!", "Stop the current tool and go back to selecting.", icon="select", words="cancel stop escape")
TOOLBAR = [
    SELECT,
    Command("Wall", "W", "MCDrawWall", "Draw walls with the active style. Stays on until Esc.", icon="wall", tool=True, words="draw partition curved round arc circle ellipse oval spline curve rectangle polygon"),
    Command("Curtain wall", "CW", "MCDrawCurtain", "Draw a curtain wall with a mullion grid. Stays on until Esc.",
            icon="curtain_wall", tool=True, words="glazing storefront mullion"),
    Command("Opening", "OP", "MCOpening", "Place windows and doors. Stays on until Esc.", icon="opening", tool=True, words="door window"),
    Command("Floor", "FL", "MCDrawFloor", "Click inside a room to give it a floor, or pick corners.", icon="floor", tool=True, words="slab deck"),
    Command("Roof", "RF", "MCDrawRoof", "Click inside the walls that carry a roof, or pick corners.", icon="roof", tool=True, words="rafter gable shed"),
    Command("Wall mass", "WM", "MCWallMass", "Turn a solid into walls you can push and pull.", icon="wall_mass", tool=True, words="solid box"),
    Command("Dimension", "DI", "_Dim", "Place a permanent dimension.", icon="dimension", tool=True, words="annotate measure"),
]

COMMANDS = TOOLBAR[1:] + [
    Command("Walls from curves", "WA", "MCWall", "Turn selected curves into walls.", words="convert lines polyline arc circle spline"),
    Command("Stair", "ST", "MCStair", "Draw a stair.", tool=True, words="steps riser tread"),
    Command("Join walls", "JN", "MCJoin", "Set how wall ends meet: joined, butted or left open.", kinds=WALLS, words="corner clean miter"),
    Command("Flip", "FP", "MCFlip", "Swap the finish side of the selected walls, or the way a door swings.",
            kinds=("wall", "curtain_wall", "opening"), words="swing side exterior mirror"),
    Command("Split a wall", "SP", "MCSplit", "Cut a wall in two at a point. Its windows and doors stay where they are.", kinds=WALLS, words="cut break divide"),
    Command("Split by height", "WZ", "MCZones", "Several wall types in one wall: a base of stone under siding, with a line that can step.",
            kinds=WALLS, words="zones anchor wall plinth base stack step ledge types"),
    Command("Temporary dimensions on or off", "TD", "MCTempDims", "Show or hide the distances around the selected wall.", words="hide show numbers"),
    Command("Measure to faces or centers", "TC", "MCMeasureTo", "Switch what temporary dimensions measure to.", words="centerline"),
    Command("Styles", "WS", "MCStyles", "Open the Styles tab: thickness, layers and the active style.", words="wall assembly layers thickness type"),
    Command("Pick style", "PS", "MCPickStyle", "Click a wall to copy its style onto the selected ones.", kinds=VERTICAL + ("floor", "roof"), words="match eyedropper"),
    Command("Match settings", "MT", "MCMatch", "Copy a style, height and other settings from one object to others.", words="paint copy properties"),
    Command("Properties", "I", "MCInspector", "Open the Properties panel.", words="inspector settings panel edit"),
    Command("Delete", "", "MCDelete", "Remove the selected walls, floors, openings and their parts.", kinds=ANY, words="erase remove", danger=True),
    Command("Section cut", "SC", "MCSectionCut", "Cut a section through the selection.", words="clipping view"),
    Command("Drawing", "DR", "MCDrawing", "Make a line drawing of a view.", words="plan elevation sheet make2d"),
    Command("Opening mass", "OM", "MCOpeningMass", "Turn a solid into a window or door you can push and pull.", words="window door box"),
    Command("Trim", "", "MCTrim", "Add trim to a wall.", kinds=WALLS, words="base crown casing molding"),
    Command("Walls and floors on solids", "DM", "MCDress", "Dress stacked solids with walls and floors, one solid for each story.", words="massing story dress"),
    Command("Layers of one wall", "", "MCLayers", "Change the layers of a single wall without touching its style.", kinds=WALLS, words="stack"),
    Command("Framing", "", "MCFraming", "Studs, spacing and headers of a wall.", kinds=WALLS, words="stud plate header"),
    Command("Curtain wall grid", "", "MCCurtainGrid", "Edit mullions and panels on the grid.", kinds=("curtain_wall",), words="mullion panel bay"),
    Command("Rebuild", "UP", "MCUpdate", "Rebuild the selected objects, or everything.", words="refresh regenerate update"),
    Command("Schedule", "", "MCSchedule", "Quantities and lengths as a table.", words="takeoff quantity count excel csv"),
    Command("Palette", "PA", "MCPalette", "Pick assemblies by their picture.", words="library tiles"),
    Command("Set up this model", "", "MCSetup", "Tolerance, live updates and the UI for this model.", words="start tolerance install"),
    Command("Rhino Mind on or off", "", "MCUI", "Show or hide the toolbar, panel and viewport tools.", words="ui toolbar hide show"),
    Command("Updates and version", "GU", "MCGetUpdates", "See the version you are running, get a newer one or go back.",
            words="install upgrade latest new version download"),
    Command("Test this version", "", "MCTest", "Run every check in a new, empty model and copy the report.", words="check self test report"),
    Command("Timing log", "", "MCTiming", "Record how long tools, edits and rebuilds take.", words="speed slow performance"),
    Command("All commands", "CL", "MCCommands", "Open the list of every command with its key and what it does.", words="list help keys shortcuts reference"),
    Command("Curtain wall from curves", "", "MCCurtainWall", "Turn selected curves into curtain walls.", words="convert lines glazing"),
    Command("Floor from curves", "", "MCFloor", "Turn closed curves into floors, or draw one with every setting.", words="convert slab boundary"),
    Command("Roof from curves", "", "MCRoof", "Turn closed curves into roofs, with shape, pitch and ridge.", words="convert gable hip shed boundary"),
    Command("Wall settings", "", "MCEdit", "Height, base, location line, flip and detail of the selected walls.", kinds=WALLS, words="edit height base"),
    Command("Curtain wall settings", "", "MCEditCurtainWall", "Grid, bays, transoms, spandrels and joints of a curtain wall.",
            kinds=("curtain_wall",), words="edit spacing transom mullion slab"),
    Command("Floor settings", "", "MCEditFloor", "Elevation, joist span, spacing and framing of a floor.", kinds=("floor",), words="edit joist truss span"),
    Command("Roof settings", "", "MCEditRoof", "Pitch, shape, overhang, ridge and framing of a roof.", kinds=("roof",), words="edit rafter ridge gable"),
    Command("Stair settings", "", "MCEditStair", "Height, width, landings, risers and start of a stair.", kinds=("stair",), words="edit landing riser flight"),
    Command("Window and door settings", "", "MCEditOpening", "Type, size, sill and swing of windows and doors, or remove them.",
            kinds=("opening",), words="edit sill hinge size remove"),
    Command("Set style", "", "MCSetAssembly", "Give the selected walls, floors or roofs another style.", kinds=ANY[:5], words="swap assembly type retype"),
    Command("Paint a style", "", "MCPaintAssembly", "Pick a style, then click everything that should get it.", words="bucket brush assembly"),
    Command("Style editor window", "", "MCAssemblyEditor", "Edit a style on a drawn section of its layers.", words="assembly visual section layers"),
    Command("Style layers", "AL", "MCAssemblyLayers", "A Rhino layer for each style: draw on it and the curve becomes that wall or floor.", words="layer watch assembly"),
    Command("House", "HS", "MCHouse", "Get a file ready for a house: levels, layers, views and starting styles.", words="template start new project levels stories"),
    Command("Open a view", "VW", "MCView", "Open one of the house's plans, elevations or sections.", words="plan elevation section 3d level"),
    Command("People, trees and shrubs", "", "MCEntourage", "Place line-drawn figures that turn to face the view.", words="entourage people tree plant figure"),
    Command("Drawing look in the view", "", "MCDisplaySetup", "Hatches and line weights of a drawing scale, live in the active view.", words="section hatch display mode"),
    Command("Mark for drawings", "", "MCDrawingTag", "Leave an object out of drawings, keep it uncut or draw it as ground.", words="exclude stipple tone tag"),
    Command("Profile from curves", "", "MCProfileCapture", "Turn closed curves into a trim profile for the library.", words="trim molding capture"),
    Command("Light brick", "LB", "MCLightBrick", "Give brick walls from older models the light brick.", words="veneer heavy slow masonry"),
    Command("Handles and labels", "VH", "MCHandles", "Turn the arrows and hover labels in the view on or off.", words="grips drag viewport"),
    Command("Live updates on or off", "", "MCLive", "Rebuild by itself when a line is edited, or wait for Rebuild.", words="automatic rebuild"),
    Command("Library", "", "MCLibrary", "Read the library again, list what is in it and open its folder.", words="reload assemblies materials folder"),
    Command("Clean up", "", "MCPurge", "Remove parts and blocks that no longer belong to anything.", words="purge orphan unused"),
    Command("Old tool window", "", "MCPanel", "The first tool window, with every command as a button.", words="panel buttons classic"),
    Command("Actions menu", "", "MCActions", "Open the right-click menu at the mouse.", words="context menu"),
    Command("Search", "", "MCSearch", "Find a command by its name or key (Ctrl K).", words="find"),
]
HIDDEN = ("MCActions", "MCSearch")          # they open the menus themselves: not found by the search

GROUPS = [
    ("Draw", ("MCDrawWall", "MCDrawCurtain", "MCOpening", "MCDrawFloor", "MCDrawRoof", "MCStair", "MCCabinet", "MCWallMass", "MCOpeningMass", "MCDress",
              "MCWall", "MCCurtainWall", "MCFloor", "MCRoof", "MCEntourage")),
    ("Change", ("MCInspector", "MCFlip", "MCJoin", "MCSplit", "MCZones", "MCMatch", "MCEdit", "MCLayers", "MCFraming", "MCEditCurtainWall", "MCCurtainGrid",
                "MCEditFloor", "MCEditRoof", "MCEditStair", "MCEditOpening", "MCCabinetPiece", "MCCabinets", "MCDelete", "MCUpdate")),
    ("Styles and finishes", ("MCStyles", "MCPickStyle", "MCSetAssembly", "MCPaintAssembly", "MCPalette", "MCSiding", "MCTrim", "MCCabinetStyle",
                             "MCAssemblyEditor", "MCAssemblyLayers", "MCProfileCapture", "MCLibrary", "MCLightBrick")),
    ("Measure", ("MCTempDims", "MCMeasureTo", "_Dim", "MCCabinetDim", "MCSchedule")),
    ("Views, drawings and sheets", ("MCHouse", "MCView", "MCSectionCut", "MCSheets", "MCAddDrawing", "MCEditDrawing", "MCRefresh", "MCMark", "MCRenumber",
                                    "MCPrintCheck", "MCDrawing", "MCDrawingTag", "MCDisplaySetup")),
    ("Rhino Mind itself", ("MCCommands", "MCSearch", "MCActions", "MCSetup", "MCUI", "MCHandles", "MCLive", "MCGetUpdates", "MCPurge", "MCTiming", "MCTest", "MCPanel")),
]


def register(cmd):
    for i, c in enumerate(COMMANDS):
        if c.command == cmd.command:
            COMMANDS[i] = cmd
            return cmd
    COMMANDS.append(cmd)
    return cmd


def register_tool(cmd, before="MCWallMass"):
    """A tool for the toolbar (its icon: a name in the design tokens)."""
    register(cmd)
    for i, c in enumerate(TOOLBAR):
        if c.command == cmd.command:
            TOOLBAR[i] = cmd
            return cmd
    at = [i for i, c in enumerate(TOOLBAR) if c.command == before]
    TOOLBAR.insert(at[0] if at else len(TOOLBAR), cmd)
    return cmd


def find(command):
    for c in TOOLBAR + COMMANDS:
        if c.command == command:
            return c
    return None


def label(command_name):
    """'MCAssemblyEditor' -> 'Assembly editor' (for commands without an entry)."""
    s, out = command_name[2:] if command_name.startswith("MC") else command_name, ""
    for i, ch in enumerate(s):
        if ch.isupper() and i and not s[i - 1].isupper():
            out += " " + ch.lower()
        else:
            out += ch
    return out


def everything(installed=()):
    """COMMANDS plus the installed MC commands nobody described, so the search finds every command."""
    known = set(c.command for c in COMMANDS)
    return [c for c in COMMANDS if c.command not in HIDDEN] + [Command(label(n), "", n, "Runs {}.".format(n)) for n in sorted(installed)
                       if n not in known and n not in HIDDEN]


def grouped(installed=(), text=""):
    """[(group, [Command])]: every command once, those that fit `text`. What no group names comes last."""
    every = dict((c.command, c) for c in COMMANDS + everything(installed))
    words = text.lower().split()
    fits = lambda c: not words or _score(c, words) is not None
    out, used = [], set()
    for title, names in GROUPS:
        cs = [every[n] for n in names if n in every]
        used.update(c.command for c in cs)
        out.append((title, [c for c in cs if fits(c)]))
    out.append(("More", [c for n, c in every.items() if n not in used and fits(c)]))
    return [(t, cs) for t, cs in out if cs]


def _score(c, words):
    """How well a command fits the typed words (None: not at all). Its key beats its name, a word's start
    beats its middle."""
    name, key = c.name.lower(), c.key.lower()
    total = 0
    for w in words:
        if key and w == key:
            s = 100
        elif name == w:
            s = 90
        elif name.startswith(w):
            s = 80
        elif any(x.startswith(w) for x in name.split()):
            s = 60
        elif any(x.startswith(w) for x in c.words.split()):
            s = 45
        elif w in name:
            s = 35
        elif c.command.lower().startswith(w) or any(x.startswith(w) for x in c.about.lower().replace(".", "").split()):
            s = 20
        elif len(w) > 2 and (w in c.words or w in c.about.lower()):
            s = 10
        else:
            return None
        total += s
    return total + (20 if c.tool else 0)        # "door" places one before it edits one


def search(text, installed=(), recent=()):
    """Matching commands, best first; with nothing typed, the ones used last and then the table's order."""
    cmds = everything(installed)
    words = text.lower().split()
    if not words:
        last = [c for r in recent for c in cmds if c.command == r]
        return last + [c for c in cmds if c not in last]
    whole = text.lower().strip()
    out = []
    for i, c in enumerate(cmds):
        s = _score(c, words)
        if s is not None:
            if c.name.lower().startswith(whole):
                s += 50
            out.append((-s, recent.index(c.command) if c.command in recent else 99, i, c))
    return [x[-1] for x in sorted(out, key=lambda x: x[:3])]


class Item(object):
    """A menu row: a command, or `action` for something the UI does itself."""

    def __init__(self, text, key="", command=None, action=None, danger=False):
        self.text, self.key, self.command, self.action, self.danger = text, key, command, action, danger


def menu_for(kind, state=None):
    """The right-click menu of a selection. state: {"faces": bool, "dims": bool, "count": int}."""
    s = {"faces": True, "dims": True, "count": 1}
    s.update(state or {})
    if kind is None:
        return [Item("Wall", "W", "MCDrawWall"), Item("Opening", "OP", "MCOpening"), Item("Styles", "WS", "MCStyles"),
                Item("Search commands", "Ctrl K", "MCSearch")]
    out = []
    if kind == "wall":
        out += [Item("Flip wall" if s["count"] == 1 else "Flip walls", "FP", "MCFlip"),
                Item("Measure to centers" if s["faces"] else "Measure to faces", "TC", "MCMeasureTo"),
                Item("Hide temporary dimensions" if s["dims"] else "Show temporary dimensions", "TD", "MCTempDims"),
                Item("Pick style from a wall", "PS", "MCPickStyle"),
                Item("Edit this wall's style", "WS", action="edit_style"),
                Item("Detach from style", "", action="detach"),
                Item("Add a window or door", "OP", "MCOpening"),
                Item("Join walls", "JN", "MCJoin")]
        if s["count"] == 1:
            out.append(Item("Split at a point", "SP", "MCSplit"))
            out.append(Item("Split by height", "WZ", "MCZones"))
    elif kind == "opening":
        out += [Item("Flip swing", "FP", "MCFlip")] if s.get("door") else []
        out += [Item("Change type", "", action="change_type"), Item("Snap or remove", "", "MCEditOpening")]
    elif kind == "curtain_wall":
        out += [Item("Flip", "FP", "MCFlip"), Item("Edit the grid", "", "MCCurtainGrid"), Item("Add a door", "OP", "MCOpening"),
                Item("Pick style", "PS", "MCPickStyle"), Item("Edit its style", "WS", action="edit_style")]
    else:
        out += [Item("Pick style", "PS", "MCPickStyle"), Item("Edit its style", "WS", action="edit_style")]
    for c in COMMANDS:
        if c.kinds and kind in c.kinds and kind not in ANY:      # another module's kind: its own commands
            out.append(Item(c.name, c.key, c.command, danger=c.danger))
    if not any(i.danger for i in out):
        out.append(Item("Delete", "Del", "MCDelete", danger=True))
    return out
