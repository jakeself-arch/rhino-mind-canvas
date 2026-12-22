"""Finding a command without knowing its name. The Commands tab and Ctrl+K both ask here, so they give the same results in the
same order. Plain Python (no Rhino): tests/offline/test_findcommand.py.

    search(cmds, text, recent, kind)    the commands that fit what was typed, best first
    Finder(...)                         what a list shows: results, or what to offer before anything is typed

WORDS holds what people call a thing, for every command: single words, then after a ";" whole phrases. A phrase that is typed
puts its command on top. Words like "a" or "my" don't count, "add" and "change" only tip the balance, endings don't matter
(doors, cutting), and a word nobody knows is read as the nearest one that is known (sectoin).
"""

import re

WORDS = {
    # draw
    "MCDrawWall": "partition exterior interior outside inside brick stone stud masonry concrete; wall; draw wall; new wall; brick wall; stone wall; exterior wall; curved wall; arc wall; round wall; draw curved wall",
    "MCDrawCurtain": "glass glazing storefront mullion facade; glass wall; window wall; storefront; glazing",
    "MCOpening": "door window doorway entry slider sliding casement garage glass hole; door; window; add door; add window; hole in wall; front door",
    "MCDrawFloor": "slab deck joist truss concrete foundation patio platform; floor; slab; deck; floor slab; concrete slab",
    "MCDrawRoof": "rafter gable shed hip flat eave overhang; roof; flat roof; gable roof; shed roof; hip roof",
    "MCStair": "stairs staircase steps riser tread landing winder spiral; stair; steps; staircase",
    "MCCabinet": "kitchen vanity island bookcase bookshelf shelves shelf millwork casework counter countertop closet pantry built-in; kitchen; cabinet; shelves; island; vanity",
    "MCWallMass": "solid box massing volume block push pull; box to walls; solid to walls; massing",
    "MCOpeningMass": "window door solid box void push pull; box to window; solid to window",
    "MCDress": "massing story stories box volume building; massing to walls; solids to walls and floors",
    "MCWall": "convert lines line polyline arc spline curve curved trace sketch; curve to wall; line to wall; convert lines",
    "MCCurtainWall": "convert line lines arc glass glazing curved; curve to curtain wall; curved glass",
    "MCFloor": "convert slab boundary outline shape polyline; curve to floor; outline to floor",
    "MCRoof": "convert boundary outline footprint polyline; curve to roof; outline to roof",
    "MCEntourage": "people person human figure tree trees plant bush landscape vegetation entourage scale; people; trees; add people; plants; landscape",
    # change
    "MCInspector": "inspector panel settings edit change size height width info; properties; show panel; settings",
    "MCFlip": "swing hand handing reverse mirror inside outside exterior interior side direction swap turn; flip; door swing; flip door; flip wall; wrong side; wrong way; door opens wrong way; reverse",
    "MCJoin": "corner corners clean cleanup miter butt connect intersection meet end ends; join; corner; wall corner; clean corner; clean up corner; connect walls; miter",
    "MCSplit": "cut break divide two separate point; split; split wall; cut wall; break wall; divide wall",
    "MCZones": ("zones horizontal band plinth base wainscot anchor water table stone brick siding step stepped ledge shadow gap two types mixed height bottom top; "
                "split wall by height; split by height; add a base; stone base; brick base; stone bottom; stone bottom wall; two materials; wall types by height; water table; wainscot; stepped base; plinth"),
    "MCMatch": "copy paint transfer same properties attributes; match; match properties; copy settings; make same",
    "MCEdit": "height taller shorter tall low base offset location line detail raise lower; wall height; taller wall; wall settings; change wall; edit wall",
    "MCLayers": "stack thickness single only override build up; wall layers; single wall",
    "MCFraming": "stud studs plate header spacing lumber wood metal gauge 2x4 2x6 on center; framing; stud spacing; studs; metal stud",
    "MCEditCurtainWall": "mullion spacing transom spandrel bay joint glass slab storefront; mullion spacing; change curtain wall; edit curtain wall",
    "MCCurtainGrid": "mullion mullions panel bay transom division glass lite pattern layout; mullions; edit mullions; mullion grid; glass panels",
    "MCEditFloor": "joist truss span direction elevation depth raise lower turn framing height; joist; turn joist; joist direction; joist spacing; floor height; truss; change floor; edit floor",
    "MCEditRoof": "pitch slope overhang eave rake ridge rafter steep steeper plate shape gable hip shed; roof pitch; steeper roof; roof slope; pitch; slope; overhang; eave; change roof; edit roof",
    "MCEditStair": "landing riser tread width run flight start; stair width; landing; riser height; change stair; edit stair",
    "MCEditOpening": ("size width height sill head hinge swing type remove door window; window size; door size; sill height; head height; change window; change door; "
                      "edit window; edit door; bigger window; remove window; remove door"),
    "MCCabinetPiece": "sink range stove oven dishwasher refrigerator fridge pantry drawers drawer appliance width; sink; drawers; dishwasher; appliance; cabinet width; change cabinet",
    "MCCabinets": "equal width layout front run doors drawers; cabinet elevation; cabinet layout; kitchen elevation",
    "MCDelete": "erase remove clear get rid trash; delete; remove; erase; delete wall",
    "MCUpdate": "refresh regenerate update redo fix broken wrong again; rebuild; regenerate; refresh model",
    # styles and finishes
    "MCStyles": ("wall type types assembly assemblies layers thickness material materials insulation drywall gypsum brick stone stucco concrete new create; "
                 "wall type; wall types; wall style; new wall type; wall thickness; edit style; insulation; materials"),
    "MCPickStyle": "eyedropper copy sample match pick; copy style; eyedropper; same style",
    "MCSetAssembly": "swap type retype switch replace change assembly brick stone; change wall type; change style; swap style; switch type",
    "MCPaintAssembly": "bucket brush apply many assembly type; paint style; paint wall; apply style",
    "MCPalette": "library tiles pictures thumbnails browse gallery assembly brick stone types; palette; browse styles; style pictures",
    "MCSiding": "shiplap lap shake shingle shingles batten board boards clapboard cladding wood vertical horizontal exterior finish hardie cedar; siding; board and batten; shiplap; shingles; cladding; wood siding",
    "MCTrim": ("base baseboard crown casing molding moulding kerf steel reveal skirting corner board fascia finish; trim; baseboard; crown molding; molding; "
               "casing; window trim; door trim; door casing; corner board"),
    "MCCabinetStyle": "door doors shaker flat finish hardware pull handle knob counter countertop color material; cabinet door; cabinet style; cabinet hardware; shaker; countertop",
    "MCAssemblyEditor": "assembly visual section layers picture detail type; style editor; assembly editor; wall section detail; draw wall type",
    "MCAssemblyLayers": "layer layers rhino automatic watch assembly; rhino layer; layer for each style; draw on layer",
    "MCProfileCapture": "custom trim molding moulding own shape capture; custom trim; custom profile; own molding; new profile",
    "MCLibrary": "reload assemblies materials folder files; library; reload library; library folder",
    "MCLightBrick": "veneer heavy slow masonry older convert lighter; brick; light brick; slow brick; brick veneer; heavy brick",
    # measure
    "MCTempDims": "temporary distance distances numbers hide show dims; temporary dimension; hide dimensions; show dimensions; distances",
    "MCMeasureTo": "centerline center face stud finish dimension distance; centerline; measure to center; measure to face",
    "_Dim": "dimension measure annotate length distance string size; dimension; measure; add dimension; length",
    "MCCabinetDim": "dimension strings measure kitchen; dimension cabinets; cabinet dimensions; dimension kitchen",
    "MCSchedule": "takeoff quantity quantities count excel csv area volume length cost estimate material list; takeoff; quantities; material list; square footage; area; count; excel; estimate",
    # views, drawings and sheets
    "MCHouse": ("template start new project level levels story stories ceiling height grade setup residential; new house; new project; template; levels; "
                "add level; ceiling height; story height; second floor; start project"),
    "MCView": ("plan elevation section 3d level north south east west front back side perspective camera look go see; plan; floor plan; elevation; go to plan; "
               "see elevation; level 1; 3d view; view; north elevation; front elevation"),
    "MCSectionCut": "clipping plane slice cut through inside view section; section; cut section; section cut; building section; section view; cut plan; clipping plane",
    "MCSheets": ("layout layouts set plan elevation section title block print pdf paper page construction documents; sheets; drawing set; title block; "
                 "construction documents; layouts; make sheets; permit set; sheet set"),
    "MCAddDrawing": ("detail callout section interior elevation enlarge enlarged schedule door window; add drawing; detail; callout; interior elevation; "
                     "door schedule; window schedule; add section; add elevation; enlarged plan"),
    "MCRefresh": "update out date redraw sheets current; refresh drawings; update drawings; update sheets; redraw",
    "MCEditDrawing": "scale title rename flip tags depth number size; drawing scale; change scale; scale; drawing title; change drawing",
    "MCMark": "tag tags number letter schedule door window; door number; window letter; door tag; window tag; tag; mark",
    "MCPrintCheck": "pdf plot printing issue issues missing overlap errors problems wrong; print; before printing; check drawings; check sheets; plot; pdf",
    "MCRenumber": "sheet number numbers order numbering; renumber; sheet number; sheet order",
    "MCDrawing": "plan elevation 2d make2d linework line lines export dwg vector hidden; line drawing; 2d drawing; make2d; linework",
    "MCDrawingTag": "exclude hide leave out stipple tone ground tag uncut; hide from drawing; leave out of drawing; ground",
    "MCDisplaySetup": "hatch hatches lineweight line weight weights poche display mode scale black; line weight; hatch; display mode; poche; section hatch",
    # setup and updates
    "MCCommands": "list help keys shortcuts reference all what; commands; help; shortcuts; keys; list of commands",
    "MCSetup": "start tolerance install units begin first model turn; setup; set up model; tolerance",
    "MCUI": "ui toolbar panel hide show missing gone turn; toolbar; hide toolbar; show toolbar; toolbar missing",
    "MCHandles": "grip grips arrow arrows label drag viewport hover; handles; arrows; grips; hide arrows",
    "MCLive": "automatic auto rebuild live update pause; live; automatic rebuild; stop rebuilding",
    "MCGetUpdates": "install upgrade latest new version download go back previous; update; updates; new version; latest version; go back; version; upgrade",
    "MCPurge": "purge orphan unused leftover junk blocks parts cleanup; clean up; purge; leftover parts; clean model",
    "MCTiming": "speed slow lag performance fast time log; slow; speed; performance; lag",
    "MCTest": "check self test report errors; test; run test",
    "MCPanel": "buttons classic first old window; old panel; old window",
}

SKIP = set("a an the of to in on at for my me i how do does can could with and or it its this that these is are be as so by from into what where which want need "
           "would like some any please".split())
ADDS = set("draw add make create put place new build insert start".split())          # these want a tool that makes something
CHANGES = set("change edit modify adjust alter fix set".split())                     # these want one that changes it
INTO = ("to", "into", "from")
WEAK = ADDS | CHANGES | set("get show use tool command find go run".split())
RECENT, TOP = 5, 6                          # how many of the last used, and for what is selected


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower().replace("'", "").replace(u"\u2019", ""))


def stem(w):
    """doors -> door, cutting and cuts -> cut. Only ever compared with other stems."""
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    for end in ("ing", "ed"):
        s = w[:-len(end)]
        if w.endswith(end) and len(s) > 2 and re.search("[aeiouy]", s):
            w = s
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls":
                w = w[:-1]
            break
    return w[:-1] if len(w) > 3 and w.endswith("e") else w


def phrase(text):
    """What makes a phrase: its stems, and whether something turns into something ("curve to wall" is not a curved wall)."""
    ts = tokens(text)
    turns = any(t in INTO and i and ts[i - 1] != "how" for i, t in enumerate(ts))
    return frozenset([stem(t) for t in ts if t not in SKIP] + ["->"] * turns)


def off_by(a, b, most):
    """How many letters a and b differ by (missing, extra, wrong or two swapped), at most `most` + 1."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    two, one = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            v = min(one[j] + 1, row[-1] + 1, one[j - 1] + (x != y))
            if two is not None and j > 1 and x == b[j - 2] and a[i - 2] == y:
                v = min(v, two[j - 2] + 1)
            row.append(v)
        if min(row) > most:
            return most + 1
        two, one = one, row
    return one[-1]


class Entry(object):
    """The words of a command, ready to compare."""

    def __init__(self, c):
        own, _, says = (WORDS.get(c.command, "") + " ").partition(";")
        self.c, self.key = c, c.key.lower()
        self.name, self.about = tokens(c.name), tokens(c.about)
        self.says = [phrase(s) for s in says.split(";") if s.strip()]
        self.words = tokens(c.words) + tokens(own) + tokens(says)
        self.name_s, self.words_s, self.about_s = [set(stem(t) for t in x) for x in (self.name, self.words, self.about)]
        self.full, self.id = " ".join(self.name), c.command.lower()

    def score(self, w):
        """How well one word fits: the key beats the name, the name what else it is called, that the description. 0: not at all."""
        s = stem(w)
        if self.key and w == self.key:
            return 100
        if self.full == w:
            return 90
        if w in self.name:
            return 74 if w == self.name[0] else 70
        if s in self.name_s:
            return 66
        if w in self.words:
            return 56
        if s in self.words_s:
            return 52
        if any(x.startswith(w) for x in self.name):
            return 60 if self.name[0].startswith(w) else 50
        if len(w) > 1 and any(x.startswith(w) for x in self.words):
            return 40
        if len(w) > 2:
            if self.id.startswith(w):
                return 40
            if w in self.about or s in self.about_s:
                return 24
            if any(x.startswith(w) for x in self.about):
                return 18
            if len(w) > 4 and any(w in x for x in self.name + self.words):
                return 10
        return 0


_cache = {}


def entries(cmds):
    out = []
    for c in cmds:
        k = (c.command, c.name, c.key, c.about, c.words)
        e = _cache.get(k)
        if e is None:
            e = _cache[k] = Entry(c)
        e.c = c
        out.append(e)
    return out


def slips(x):
    """x with a letter left out, or two neighbours swapped."""
    return set(x[:k] + x[k + 1:] for k in range(len(x))) | set(x[:k] + x[k + 1] + x[k] + x[k + 2:] for k in range(len(x) - 1))


def nearest(w, es):
    """The known words that w is most likely a typo of (or the start of one)."""
    n = len(w)
    if n < 3:
        return set()
    known = set(x for e in es for x in e.name + e.words if len(x) > 2)
    if n < 6:                                   # a wrong letter makes another word (save, same); a slip doesn't
        whole = set(v for v in known if (v[0] == w[0] or n > 3) and (w in slips(v) or v in slips(w)))
        return whole or set(v for v in known if len(v) > n > 3 and (w in slips(v[:n]) or w in slips(v[:n + 1])))
    best, out = 1 if n < 8 else 2, set()
    for v in known:
        d = off_by(w, v, best)
        if d > best and len(v) > n:             # still being typed
            d = min(off_by(w, v[:k], best) for k in (n, n + 1))
        if d < best:
            best, out = d, set()
        if d == best:
            out.add(v)
    return out


def search(cmds, text, recent=(), kind=None):
    """[Command], best first. When no command has every word, the ones with most of them."""
    es, typed = entries(cmds), tokens(text)
    words = [w for w in typed if w not in SKIP] or typed
    if not words:
        return []
    main = [w for w in words if w not in WEAK] or words
    rest = [w for w in words if w not in main]
    verbs = rest or main
    table, seen = [], set()
    for w in main:
        ss = [e.score(w) for e in es]
        if not any(ss):                         # nobody knows it: a typo?
            near = nearest(w, es)
            ss = [0.8 * max([e.score(v) for v in near] or [0]) for e in es]
            seen |= set(stem(v) for v in near)
        else:
            seen.add(stem(w))
        table.append(ss)
    said = set(stem(w) for w in rest) | seen | (phrase(text) & {"->"})
    known = [ss for ss in table if any(ss)]
    out = []
    for i, e in enumerate(es):
        ss = [t[i] for t in table]
        n = sum(1 for s in ss if s)
        if not n:
            continue
        total = sum(ss) / float(len(ss))
        # said the way we expected
        total += max([90 if p == said else 60 if p == seen else 25 if len(p) > 1 and p < said else
                      40 if len(p) == len(main) == 1 and len(main[0]) > 2 and min(p).startswith(main[0]) else 0 for p in e.says] or [0])
        if len(typed) == 1 or n == len(ss):
            total += 15 * e.full.startswith(" ".join(typed))
        if typed == e.name or typed == [e.id]:
            total += 200
        if any(w in ADDS for w in verbs):
            total += 25 * e.c.tool
        elif any(w in CHANGES for w in verbs):
            total += 25 * (e.full.endswith("settings") or bool(e.c.kinds))
        else:
            total += 6 * e.c.tool               # "door" places one before it changes one
        if kind and e.c.kinds and kind in e.c.kinds:
            total += 8 if rest or main[0] not in WEAK else 40          # "change" means what is selected
        out.append((-n, -round(total, 3), recent.index(e.c.command) if e.c.command in recent else 99, i, e.c))
    if not known or not out:
        return []
    out.sort(key=lambda x: x[:4])
    most = -out[0][0]
    if 2 * most < len(main):
        return []
    best = [x[-1] for x in out if -x[0] == most]
    if len(best) < 3 and most > 1:              # a few that miss one word, below them
        best += [x[-1] for x in out if -x[0] == most - 1][:4 - len(best)]
    return best


class Finder(object):
    """What a command list shows. groups: [(title, [Command])], every command once.

    show(text, recent, kept, kind, title)   lay it out again; title: the heading of what fits the selection
    rows        [(what, value)]: ("head", title), ("command", Command), ("fold", (title, how many, open)), ("note", text)
    found       the commands in that order, folded ones too (Ctrl+K shows these)
    at          the marked row, -1 for none; step(n) moves it over rows that can be used"""

    def __init__(self, groups):
        self.groups, self.open, self.text = groups, None, ""
        self.rows, self.found, self.at, self._last = [], [], -1, None

    def show(self, text="", recent=(), kept=(), kind=None, title=None):
        cmds = [c for _, cs in self.groups for c in cs]
        by = dict((c.command, c) for c in cmds)
        self.text = text.strip()
        now = (self.text, kind)
        if self.text:
            self.found = search(cmds, self.text, list(recent), kind)
            self.rows = [("command", c) for c in self.found]
            if not self.rows:
                self.rows = [("note", "Nothing fits that. Try another word for it.")]
            if now != self._last:
                self.at = 0 if self.found else -1
        else:
            fits = [c for c in cmds if kind and c.kinds and kind in c.kinds]
            fits.sort(key=lambda c: c.danger)
            used = []
            self.rows = [("note", "Type what you want to do, like stairs, brick or cut a section.")]
            for head, cs in ((title or "For this {}".format(kind), fits[:TOP]), ("Kept on top", [by[k] for k in kept if k in by]),
                              ("Last used", [by[k] for k in recent if k in by])):
                cs = [c for c in cs if c not in used][:RECENT if head == "Last used" else None]
                if cs:
                    used += cs
                    self.rows += [("head", head)] + [("command", c) for c in cs]
            self.found = used + [c for c in cmds if c not in used]
            self.rows.append(("head", "All commands"))
            for title, cs in self.groups:
                self.rows.append(("fold", (title, len(cs), title == self.open)))
                if title == self.open:
                    self.rows += [("command", c) for c in cs]
            if not kept:
                self.rows.append(("note", "Point at a command and press + to keep it on top."))
            if now != self._last:
                self.at = -1
        self._last = now
        self.at = min(self.at, len(self.rows) - 1)

    def fold(self, title):
        """Open a group (and close the one that was open), or close it."""
        self.open = None if self.open == title else title

    def usable(self, i):
        return 0 <= i < len(self.rows) and self.rows[i][0] in ("command", "fold")

    def step(self, n):
        i, way = self.at, 1 if n > 0 else -1
        for _ in range(abs(n)):
            j = i + way
            while 0 <= j < len(self.rows) and not self.usable(j):
                j += way
            if not self.usable(j):
                break
            i = j
        self.at = i
        return i
