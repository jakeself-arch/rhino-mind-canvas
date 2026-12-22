"""What a running command asks for. Its settings show in the panel (eto/toolcard.py) and change there while it runs;
Rhino's command line keeps the prompt and lists no options.

Commands use this module the way they would use Rhino.Input:

    from .. import ask
    RI = ask
    gp = RI.Custom.GetPoint()               the real getter, with its options taken out of the command line
    gp.AddOptionToggle("Flip", opt)         a check box in the panel
    gp.Get() == RI.GetResult.Option         a setting was changed in the panel; opt already holds the new value

    option of the getter        in the panel            read it with
    AddOption(name)             a button                gp.OptionIndex()
    AddOptionToggle             a check box             opt.CurrentValue
    AddOptionDouble / Integer   a box to type in        opt.CurrentValue
    AddOptionList               segments or a list      gp.Option().CurrentListOptionIndex
    AddOptionText               a box to type in        gp.Option().StringOptionValue

    pick(prompt, items, now)    choose one of a list    text(prompt, now), length(prompt, now)    a typed answer

How it works: a change in the panel is queued and a message ends the running Get() (Rhino's own way for a window that
works beside a command), and the getter answers GetResult.Option as if the option had been clicked. Every option is
also known to the command line under its name without being listed: typing the first letters and Enter puts the cursor
in its box, and Height=9' sets it. Rhino only takes the full name of an option it doesn't list, so each short form (h, he,
hei...) is given to it as a name of its own (short_names). If the panel can't open, the options are listed in the
command line as before, so a fault in the UI never leaves a command without its settings.
"""

import re
import types

import Rhino

from . import units

KEY = "mindcanvas.ask"
CHANGED = "mindcanvas.changed"          # the message that ends a Get(): something was used in the panel
ENTER, UNDO = "enter", "undo"
LENGTH_HINT = "Try a length like 8', 7-6 or 92 1/2 (inches)."
LABELS = {"SetLOD": "Set the detail level", "BaseOffset": "Base offset", "SnapHead": "Snap heads to the brick coursing",
          "HeadCourse": "Head course", "SaveAs": "Save as a new one", "ToLibrary": "Save to the library", "FixAll": "Fix all"}
SNAPS = frozenset(("end", "near", "point", "mid", "cen", "int", "perp", "tan", "quad", "knot", "vertex", "from", "along", "between",
                   "percentage"))       # words Rhino takes for one snap while it waits for a point
presenter = None                        # tests put their own here: show(card) -> True


def __getattr__(name):
    """GetResult and whatever else this module leaves to Rhino.Input."""
    if name.startswith("__"):
        raise AttributeError(name)
    return getattr(Rhino.Input, name)


def _state():
    import scriptcontext
    st = scriptcontext.sticky.get(KEY)
    if st is None:
        st = scriptcontext.sticky[KEY] = {"queue": [], "now": None}
    return st


def words(name):
    """'LandingsPerFloor' -> 'Landings per floor'. Names with spaces stay as they are."""
    if name in LABELS:
        return LABELS[name]
    if not re.match(r"^[A-Za-z0-9]+$", name):
        return name
    s = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Z][a-z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name).split(" ")
    return " ".join([s[0][:1].upper() + s[0][1:]] + [w if w.isupper() and len(w) > 1 else w.lower() for w in s[1:]])


def _runs_inside(word):
    """An alias of Rhino's that works while a command runs, such as S for Snap or Z for Zoom."""
    try:
        names = Rhino.ApplicationSettings.CommandAliasList
        return bool(names.IsAlias(word)) and str(names.GetMacro(word) or "").strip().startswith("'")
    except Exception:
        return False                        # not known: the setting gets the word


def short_names(names, undo=False):
    """{first letters: the names that start with them}, for names Rhino doesn't list. Left out is what Rhino already understands
    at a prompt: full names, numbers, its snaps, its own Undo, aliases that run inside a command."""
    full, out = set(n.lower() for n in names), {}
    for n in names:
        for k in range(1, len(n)):
            out.setdefault(n[:k].lower(), []).append(n)
    return {t: ns for t, ns in out.items() if t not in full and t not in SNAPS and not t.isdigit()
            and not (undo and "undo".startswith(t)) and not _runs_inside(t)}


# -- values --------------------------------------------------------------------------------------------------
class Number(object):
    """RhinoCommon's OptionDouble / OptionInteger. scale: model units in an inch, for lengths."""

    def __init__(self, value, lo=None, hi=None, scale=None, whole=False):
        if isinstance(lo, bool):                # (value, True, lower limit) or (value, False, upper limit)
            lo, hi = (hi, None) if lo else (None, hi)
        self.CurrentValue = self.InitialValue = int(value) if whole else float(value)
        self.lo, self.hi, self.scale, self.whole = lo, hi, scale, whole


class Toggle(object):
    def __init__(self, value, off="Off", on="On"):
        self.CurrentValue = self.InitialValue = bool(value)
        self.off, self.on = off, on


class Option(object):
    """One setting of the running command.

    kind    action | toggle | list | number | integer | length | text
    look    how a list shows: None (by its length), "rows" (every value in view), "style:wall" (styles with
            their layers), "tools" (pictures side by side, eto/toolgrid.py), "names" (two names beside each other)"""

    def __init__(self, name, kind, value=None, values=(), labels=None, number=None, label=None, tip=None, look=None, check=None):
        self.name, self.kind, self.value, self.values = name, kind, value, list(values)
        self.number, self.tip, self.look, self.check_text = number, tip, look, check
        self.hint = ""                          # what an empty box says
        self.varies = False                     # what is selected does not agree on it
        self.per = 1.0                          # what one inch is in the number's own unit
        base = name
        if kind == "number":
            if number.scale is not None:
                self.kind, self.per = "length", number.scale
            elif name.endswith("Inches"):
                self.kind, base = "length", name[:-6]
            elif name.endswith("Feet"):
                self.kind, self.per, base = "length", 1.0 / 12.0, name[:-4]
        self.label = label or words(base)
        self.labels = list(labels) if labels is not None else [words(v) for v in self.values]

    def current(self):
        """What it is now: a bool, an index into values, a number (inches for a length), a text. None: it varies."""
        if self.varies:
            return None
        if self.kind == "length":
            return self.number.CurrentValue / self.per
        if self.kind in ("number", "integer", "toggle"):
            return self.number.CurrentValue
        return self.value

    def shown(self):
        """The text of its box, None when it varies."""
        v = self.current()
        if v is None and self.varies:
            return None
        if self.kind == "length":
            return units.format_inches(v)
        return "{:g}".format(v) if self.kind in ("number", "integer") else str(v or "")

    def read(self, text):
        """A typed text as a value of this option; ValueError with a sentence when it is not one."""
        t = str(text).strip()
        if self.kind == "text":
            if self.check_text is not None:
                self.check_text(t)              # raises when it can't be used
            return t
        if self.kind == "toggle":
            for i, w in enumerate((self.number.off, self.number.on)):
                if t.lower() in (w.lower(), ("no", "yes")[i], ("off", "on")[i]):
                    return bool(i)
            raise ValueError("{} is {} or {}.".format(self.label, self.number.off, self.number.on))
        if self.kind == "list":
            for vs in (self.values, self.labels):
                for hit in (lambda v: v.lower() == t.lower(), lambda v: v.lower().startswith(t.lower())):
                    at = [i for i, v in enumerate(vs) if hit(v)]
                    if t and at:
                        return at[0]
            raise ValueError("{} has no choice called {}.".format(self.label, t))
        try:
            if self.kind == "length":
                neg = t.startswith("-")
                v = units.parse_length(t.lstrip("+-").strip())
                if self.per == 1.0 / 12.0 and re.match(r"^[0-9.]+$", t):
                    v *= 12.0                   # a bare number in a setting in feet
                v = -v if neg else v
            else:
                v = float(t)
        except (ValueError, ZeroDivisionError):
            raise ValueError(LENGTH_HINT if self.kind == "length" else "Try a number, like 6.")
        return self.check(v)

    def check(self, v):
        """A number inside its limits, in inches for a length."""
        n = self.number
        if self.kind == "integer":
            if abs(v - round(v)) > 1e-9:
                raise ValueError("{} is a whole number.".format(self.label))
            v = int(round(v))
        own = v * self.per if self.kind == "length" else v
        say = (lambda x: units.format_inches(x / self.per)) if self.kind == "length" else "{:g}".format
        eps = 1e-9 * max(1.0, abs(own))
        if n.lo is not None and own < n.lo - eps:
            raise ValueError("{} is at least {}.".format(self.label, say(n.lo)))
        if n.hi is not None and own > n.hi + eps:
            raise ValueError("{} is at most {}.".format(self.label, say(n.hi)))
        return v

    def put(self, v):
        """Take a new value (in current()'s form)."""
        if self.kind == "action":
            return
        self.varies = False
        if self.kind == "length":
            self.number.CurrentValue = v * self.per
        elif self.kind in ("number", "integer", "toggle"):
            self.number.CurrentValue = v
        elif self.kind == "list":
            self.value = min(len(self.values) - 1, max(0, int(v)))
        else:
            self.value = v


class Card(object):
    """What the panel shows for a prompt."""

    def __init__(self, title, prompt, options, enter, undo, focus=None):
        self.title, self.prompt, self.options, self.enter, self.undo, self.focus = title, prompt, options, enter, undo, focus
        self.keys = False                       # only the Enter key itself ends the prompt (objects are being picked)
        self.asks = None                        # the text a prompt starts from, when it asks for one
        self.go = self.note = None              # what Enter's button says; a few words under the prompt

    def option(self, name):
        for o in self.options:
            if o.name == name:
                return o
        return None


# -- the getters -----------------------------------------------------------------------------------------------
class Getter(object):
    """Rhino's getter of the same name; only its options and its Get() are ours."""

    _kind = None

    def __init__(self, *a):
        self._g = getattr(Rhino.Input.Custom, self._kind)(*a)
        self._opts, self._index = [], []        # ours, and the hidden one's index in Rhino
        self._prompt, self._enter, self._undo, self._custom, self._asks = "", False, False, False, None
        self._result = self._used = self._focus = self._typed = self._go = self._note = None
        self._listed, self._short = {}, None    # _short: {index in Rhino: (letters, names)}, None before Rhino has them

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._g, name)

    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._g, name, value)       # events and filters

    # what Rhino has to know too
    def SetCommandPrompt(self, s):
        self._prompt = s
        self._g.SetCommandPrompt(s)

    def AcceptNothing(self, on):
        self._enter = bool(on)
        self._g.AcceptNothing(on)

    def AcceptUndo(self, on):
        self._undo = bool(on)
        self._g.AcceptUndo(on)

    def AcceptCustomMessage(self, on):
        self._custom = bool(on)
        self._g.AcceptCustomMessage(True)

    # options
    def ClearCommandOptions(self):
        self._opts, self._index, self._short = [], [], None
        self._g.ClearCommandOptions()

    def _add(self, o):
        if self._short:
            self._hide()                    # a short form may be this one's name
        self._opts.append(o)
        self._short = None
        self._index.append(_first(self._g.AddOption(o.name, "", True)))      # typed, never listed
        return len(self._opts)

    def _hide(self):
        """Rhino knows the full names and nothing else."""
        self._g.ClearCommandOptions()
        self._index, self._short = [_first(self._g.AddOption(o.name, "", True)) for o in self._opts], None

    def _shorten(self):
        """The first letters of each name too. Where a word is the answer, a short one is not a setting."""
        self._short = {}
        if self._kind != "GetString":
            for t, names in short_names([o.name for o in self._opts], self._undo).items():
                k = _first(self._g.AddOption(t, "", True))
                if k:
                    self._short[k] = t, names

    def AddOption(self, name, label=None, tip=None):
        return self._add(Option(name, "action", label=label, tip=tip))

    def AddOptionDouble(self, name, opt, label=None, tip=None):
        return self._add(Option(name, "number", number=opt, label=label, tip=tip))

    def AddOptionInteger(self, name, opt, label=None, tip=None):
        return self._add(Option(name, "integer", number=opt, label=label, tip=tip))

    def AddOptionToggle(self, name, opt, label=None, tip=None):
        return self._add(Option(name, "toggle", number=opt, label=label, tip=tip))

    def AddOptionList(self, name, values, current, labels=None, label=None, tip=None, look=None):
        values = [str(v) for v in values]
        i = None if current is None else int(current) if 0 <= int(current) < len(values) else 0
        return self._add(Option(name, "list", i, values, labels, label=label, tip=tip, look=look))

    def AddOptionText(self, name, value, label=None, tip=None, check=None, hint=""):
        o = Option(name, "text", value, label=label, tip=tip, check=check)
        o.hint = hint
        return self._add(o)

    def EnterText(self, s):
        """What the button that stands for Enter says, when Done is not it ("Make the sheets")."""
        self._go = s

    def Note(self, s):
        """A few words under the prompt in the panel, such as what the settings come to."""
        self._note = s

    def Varies(self, index, on=True):
        """What is selected does not agree on this one."""
        self._opts[index - 1].varies = bool(on)

    # answers
    def OptionIndex(self):
        return self._used or -1

    def Option(self):
        """Like Rhino's CommandLineOption."""
        if not self._used:
            return None
        o = self._opts[self._used - 1]
        return types.SimpleNamespace(Index=self._used, EnglishName=o.name, CurrentListOptionIndex=o.value if o.kind == "list" else 0,
                                     StringOptionValue=o.value if o.kind == "text" else None)

    def Value(self):
        """The new value of the option used, in Option.current()'s form."""
        return self._opts[self._used - 1].current()

    def Result(self):
        return self._result

    def CommandResult(self):
        R = Rhino.Commands.Result
        own = Rhino.Input.GetResult
        if self._result == own.Cancel:
            return R.Cancel
        if self._result in (own.Nothing, own.Option):
            return R.Success
        return self._g.CommandResult()

    def StringResult(self):
        return self._typed if self._typed is not None else self._g.StringResult()

    # running
    def Get(self, *a):
        return self._run(lambda: self._g.Get(*a))

    def GetMultiple(self, *a):
        return self._run(lambda: self._g.GetMultiple(*a), keys=True)

    def GetLiteralString(self):
        return self._run(lambda: self._g.GetLiteralString())

    def _done(self, result, used=None):
        self._result, self._used = result, used
        return result

    def _run(self, get, keys=False):
        from . import launch
        R = Rhino.Input.GetResult
        st = _state()
        self._typed = None
        if self._listed:
            self._unlist()
        if self._short is None:
            self._shorten()
        while True:
            card = Card(_title(), self._prompt, self._opts, self._enter or keys, self._undo, self._focus)
            card.keys, card.asks, card.go, card.note = keys, self._asks, self._go, self._note
            self._focus = None
            del st["queue"][:]
            st["now"] = self
            if not _show(card) and self._opts:
                self._list()                    # no panel: the options go back to the command line
            self._g.AcceptCustomMessage(True)
            launch.waiting(True)
            try:
                res = get()
            finally:
                launch.waiting(False)
                st["now"] = None
            if res == getattr(R, "CustomMessage", None):
                m = str(self._g.CustomMessage())
                if m == launch.STOP:
                    return self._done(R.Cancel)
                if m == launch.STYLE and self._custom:
                    return self._done(res)
                if m == CHANGED and st["queue"]:
                    name, value = st["queue"].pop(0)
                    if name == ENTER:
                        return self._done(R.Nothing)
                    if name == UNDO:
                        return self._done(R.Undo)
                    if name is None:            # the answer to a prompt that asks for a text
                        if self._asks is None:
                            continue
                        self._typed = value
                        return self._done(R.String)
                    i = self._find(name)
                    if i:
                        self._opts[i - 1].put(value)
                        return self._done(R.Option, i)
                continue
            if res == R.Option:
                i = self._from_line()
                if i is None:
                    continue
                return self._done(res, i)
            return self._done(res)

    def _find(self, name):
        for i, o in enumerate(self._opts):
            if o.name == name:
                return i + 1
        return 0

    def _from_line(self):
        """An option typed in the command line: its place, or None when it still has to be filled in."""
        k = self._g.OptionIndex()
        if self._listed:
            return self._read_listed(k)
        if k in (self._short or {}):
            t, names = self._short[k]
            if len(names) > 1:
                w = [words(n) for n in names]
                Rhino.RhinoApp.WriteLine("Mind Canvas: {} could be {} or {}.".format(t, ", ".join(w[:-1]), w[-1]))
                return None
            i = self._find(names[0]) - 1
        elif k in self._index:
            i = self._index.index(k)
        else:
            return None
        o = self._opts[i]
        if o.kind == "action":
            return i + 1
        try:
            t = self._g.Option().StringOptionValue
        except AttributeError:
            t = None
        if t:
            try:
                o.put(o.read(str(t)))
                return i + 1
            except ValueError as ex:
                Rhino.RhinoApp.WriteLine("Mind Canvas: {}".format(ex))
        elif o.kind == "toggle":
            o.put(not o.current())
            return i + 1
        self._focus = o.name                    # the cursor goes to its box
        return None

    # without a panel
    def _list(self):
        import System
        C, g = Rhino.Input.Custom, self._g
        g.ClearCommandOptions()
        self._listed = {}
        for i, o in enumerate(self._opts):
            own, n = None, o.number
            if o.kind == "action" or o.varies:
                k = g.AddOption(o.name)
            elif o.kind == "toggle":
                own = C.OptionToggle(bool(n.CurrentValue), n.off, n.on)
                k = g.AddOptionToggle(o.name, own)
            elif o.kind == "integer":
                own = C.OptionInteger(int(n.CurrentValue))
                k = g.AddOptionInteger(o.name, own)
            elif o.kind in ("number", "length"):
                own = C.OptionDouble(float(n.CurrentValue))
                k = g.AddOptionDouble(o.name, own)
            elif o.kind == "list" and len(o.values) < 20:
                vs = [re.sub(r"[^A-Za-z0-9]", "", v) or "Value{}".format(j + 1) for j, v in enumerate(o.values)]
                k = g.AddOptionList(o.name, System.Array[System.String](vs), int(o.value or 0))
            else:
                k = g.AddOption(o.name)
            self._listed[_first(k)] = (i, own)

    def _unlist(self):
        self._listed = {}
        self._hide()

    def _read_listed(self, k):
        if k not in self._listed:
            return None
        i, own = self._listed[k]
        o = self._opts[i]
        try:
            if o.kind in ("integer", "number", "length"):
                v = own.CurrentValue
                o.put(o.check(v / self._opts[i].per if o.kind == "length" else v))
            elif o.kind == "toggle":
                o.put(bool(own.CurrentValue))
            elif o.kind == "list" and len(o.values) < 20:
                o.put(self._g.Option().CurrentListOptionIndex)
            elif o.kind == "list":
                j = _dialog(o.label, o.labels, o.value)
                if j is None:
                    return None
                o.put(j)
            elif o.kind == "text":
                r = Rhino.Input.RhinoGet.GetString(o.label, True, o.value or "")
                if r[0] != Rhino.Commands.Result.Success:
                    return None
                o.put(str(r[1]).strip())
        except ValueError as ex:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {}".format(ex))
            return None
        return i + 1


def _first(ret):
    return ret[0] if isinstance(ret, tuple) else ret


def _getter(kind):
    return type(kind, (Getter,), {"_kind": kind})


class _Custom(object):
    """Rhino.Input.Custom with our getters and values in place."""

    OptionDouble = Number
    OptionToggle = Toggle

    @staticmethod
    def OptionInteger(value, lo=None, hi=None):
        return Number(value, lo, hi, whole=True)

    def __getattr__(self, name):
        return getattr(Rhino.Input.Custom, name)


for _k in ("GetPoint", "GetObject", "GetOption", "GetString", "GetInteger", "GetNumber"):
    setattr(_Custom, _k, _getter(_k))
Custom = _Custom()


# -- from the panel ----------------------------------------------------------------------------------------------
def _send(name, value=None):
    """End the running Get() with a change. False when no command is waiting."""
    st = _state()
    if st["now"] is None:
        return False
    st["queue"].append((name, value))
    Rhino.Input.Custom.GetBaseClass.PostCustomMessage(CHANGED)
    return True


def use(name, value=None):
    """A setting got a new value (in Option.current()'s form), or a button was pressed."""
    return _send(name, value)


def typed(name, text):
    """A text typed into a setting's box; ValueError with a sentence when it can't be used."""
    now = _state()["now"]
    if now is None:
        return False
    i = now._find(name)
    if not i:
        return False
    return _send(name, now._opts[i - 1].read(text))


def answer(text):
    """The text a prompt asked for."""
    return _send(None, text)


def enter(card=None):
    """What Enter does at this prompt."""
    if card is not None and card.keys:
        Rhino.RhinoApp.SendKeystrokes("", True)
        return True
    return _send(ENTER)


def undo():
    return _send(UNDO)


def waiting():
    """True while a prompt of ours waits."""
    return _state()["now"] is not None


def _title():
    from . import launch, uicommands
    t = launch.tool()
    if t is None:
        return "Rhino Mind"
    c = uicommands.find(t)
    return c.name if c is not None else uicommands.label(t)


def _show(card):
    """Put a card in the panel. False: it can't be shown."""
    try:
        if presenter is not None:
            return presenter(card)
        from .eto import toolcard
        return toolcard.show(card)
    except Exception as ex:
        import traceback
        print("Mind Canvas: the settings can't show in the panel: {}\n{}".format(ex, traceback.format_exc()))
        return False


def during(title, prompt, note=None):
    """What the panel shows while one of Rhino's own commands runs inside ours. Its steps are in the command line."""
    card = Card(title, prompt, [], False, False)
    card.note = note
    _show(card)


def tell(msg):
    """The last thing a command said, at the bottom of the panel."""
    if not str(msg).strip() or presenter is not None:
        return
    try:
        from .eto import toolcard
        toolcard.tell(str(msg).strip())
    except Exception:
        pass                                    # it is in the command history either way


# -- questions -------------------------------------------------------------------------------------------------------
def _dialog(title, items, now=0):
    import System
    arr = System.Array[System.Object](list(items))
    pick = Rhino.UI.Dialogs.ShowListBox("Rhino Mind", title, arr, items[now or 0])
    return items.index(str(pick)) if pick is not None else None


def pick(prompt, items, now=None, labels=None, look="rows"):
    """One of `items`, chosen in the panel: its index. Enter takes `now` when there is one; None for Esc."""
    items = [str(x) for x in items]
    i = items.index(now) if now in items else None
    if not Rhino.Commands.Command.InCommand():
        return _dialog(prompt, items, i or 0)       # asked by a window, with no command to wait in
    go = Custom.GetOption()
    go.SetCommandPrompt("{} in the panel{}".format(prompt, " (Enter keeps {})".format(items[i]) if i is not None else ""))
    go.AcceptNothing(i is not None)
    go.AddOptionList("Choose", items, i, labels=labels or items, label=prompt, look=look)
    r = go.Get()
    if r == Rhino.Input.GetResult.Option:
        return go.Option().CurrentListOptionIndex
    return i if r == Rhino.Input.GetResult.Nothing else None


def text(prompt, now="", check=None):
    """A typed text; Enter keeps `now`, None for Esc. check(text) -> the value to give back, ValueError to ask again."""
    while True:
        gs = Custom.GetString()
        gs.SetCommandPrompt(prompt)
        if now:
            gs.SetDefaultString(now)
        gs.AcceptNothing(True)
        gs._asks = now or ""
        r = gs.GetLiteralString()
        R = Rhino.Input.GetResult
        if r == R.String:
            t = str(gs.StringResult() or "").strip() or now
        elif r == R.Nothing:
            t = now
        else:
            return None
        if check is None:
            return t
        try:
            return check(t)
        except (ValueError, ZeroDivisionError) as ex:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {}".format(ex))
