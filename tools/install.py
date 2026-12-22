#! python3
"""Register every commands/MC*.py script as a Rhino command alias, plus the short aliases in
tools/aliases.json (W = MCDrawWall, OP = MCOpening, I = MCInspector, ...) and Ctrl+K for the command search.

Run once in Rhino: _RunPythonScript, pick this file (or drag it onto Rhino).
Afterwards type MCWall, MCEdit, ... like any Rhino command. Re-run after
adding new command scripts or editing aliases.json. A short alias that already
runs something else (yours or Rhino's) is left alone and reported; so is Ctrl+K. Only W is taken over from
Rhino's own SelWindow, which stays on SW (aliases.json, "_replace").

uninstall() removes what this added and gives W back:
    import runpy; runpy.run_path("<this file>")["uninstall"]()
"""

import json
import os

import Rhino

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMANDS = os.path.join(ROOT, "commands")
SHORT = os.path.join(ROOT, "tools", "aliases.json")
_target = [COMMANDS]            # the folder the names run from: this one, or the starters of an installed version


def _set(aliases, alias, macro):
    if aliases.IsAlias(alias):
        aliases.SetMacro(alias, macro)
    else:
        aliases.Add(alias, macro)


def _macro(command):
    return '! _-RunPythonScript "{}"'.format(os.path.join(_target[0], command + ".py"))


def _is_ours(macro):
    return "RunPythonScript" in macro and os.path.join("commands", "MC") in macro


def _make_room(aliases, alias, rule):
    """W: give it up when it still runs Rhino's own command, which moves to another name."""
    old = aliases.GetMacro(alias) or ""
    if not rule or rule.get("only_if", "?") not in old:
        return False
    to = rule.get("moves_to")
    if to and not aliases.IsAlias(to):
        aliases.Add(to, old)
    return True


def install_short(aliases, commands):
    """Short aliases -> the same macro as their MC command (or a macro of their own). Returns (added,
    skipped [(alias, existing macro)])."""
    try:
        with open(SHORT) as f:
            short = json.load(f)
    except (IOError, ValueError) as ex:
        Rhino.RhinoApp.WriteLine("Mind Canvas: could not read {}: {}".format(SHORT, ex))
        return [], []
    added, skipped = [], []
    for alias, command in sorted(short.items()):
        if alias.startswith("_"):
            continue
        own = command.startswith("!")
        if not own and command not in commands:
            continue
        macro = command if own else _macro(command)
        if aliases.IsAlias(alias):
            old = aliases.GetMacro(alias) or ""
            if old != macro and not _is_ours(old) and not _make_room(aliases, alias, short.get("_replace", {}).get(alias)):
                skipped.append((alias, old))
                continue
        _set(aliases, alias, macro)
        added.append("{}={}".format(alias, command))
    return added, skipped


def install_search(commands):
    """Ctrl+K opens the command search, unless that key already does something else."""
    if "MCSearch" not in commands:
        return False
    keys = Rhino.ApplicationSettings.ShortcutKeySettings
    k = Rhino.ApplicationSettings.ShortcutKey.CtrlK
    old = keys.GetMacro(k) or ""
    if old and not _is_ours(old):
        Rhino.RhinoApp.WriteLine("  Ctrl+K was left alone (it runs '{}'); the search is MCSearch.".format(old))
        return False
    keys.SetMacro(k, _macro("MCSearch"))
    return True


def _starters():
    """This file belongs to a version that MCGetUpdates installed: its names run through <home>/commands."""
    home = os.path.dirname(os.path.dirname(ROOT))
    if os.path.basename(os.path.dirname(ROOT)) == "versions" and os.path.isfile(os.path.join(home, "mindcanvas_launcher.py")):
        return os.path.join(home, "commands")
    return None


def _branch():
    try:
        with open(os.path.join(ROOT, ".git", "HEAD")) as f:
            head = f.read().strip()
        return head.replace("ref: refs/heads/", "") if head.startswith("ref: ") else "no branch, " + head[:7]
    except (IOError, OSError):
        return None


def install(target=None, quiet=False):
    """target: the folder with the scripts the names run (the updater passes its starters)."""
    _target[0] = target or _starters() or COMMANDS
    say = (lambda s: None) if quiet else Rhino.RhinoApp.WriteLine
    aliases = Rhino.ApplicationSettings.CommandAliasList
    added = []
    for name in sorted(os.listdir(COMMANDS)):
        if not (name.startswith("MC") and name.endswith(".py")):
            continue
        alias = name[:-3]
        _set(aliases, alias, _macro(alias))
        added.append(alias)
    say("Mind Canvas commands installed: " + ", ".join(added))
    short, skipped = install_short(aliases, added)
    if short:
        say("Mind Canvas short aliases: " + ", ".join(short))
    for alias, old in skipped:
        say("  {} was left alone (it runs '{}'); change tools/aliases.json to use another name.".format(alias, old))
    try:
        if install_search(added):
            say("Ctrl+K opens the command search (MCSearch).")
    except Exception as ex:
        Rhino.RhinoApp.WriteLine("  Ctrl+K could not be set ({}); the search is MCSearch.".format(ex))
    if _target[0] == COMMANDS:
        say("Rhino now runs the plugin from this folder{}: {}. Close Rhino and open it again if it was already loaded.".format(
            ", branch " + _branch() if _branch() else "", ROOT))
    return added


def uninstall():
    """Remove every alias and key this file added; W runs Rhino's SelWindow again."""
    aliases = Rhino.ApplicationSettings.CommandAliasList
    with open(SHORT) as f:
        short = json.load(f)
    names = [n[:-3] for n in os.listdir(COMMANDS) if n.startswith("MC") and n.endswith(".py")]
    n = 0
    for alias in names + [a for a in short if not a.startswith("_")]:
        if aliases.IsAlias(alias):
            old = aliases.GetMacro(alias) or ""
            if _is_ours(old) or (alias in short and old == short[alias]):
                aliases.Delete(alias)
                n += 1
    for alias, rule in short.get("_replace", {}).items():
        to = rule.get("moves_to")
        if to and aliases.IsAlias(to) and rule["only_if"] in (aliases.GetMacro(to) or "") and not aliases.IsAlias(alias):
            aliases.Add(alias, aliases.GetMacro(to))
            aliases.Delete(to)
    keys = Rhino.ApplicationSettings.ShortcutKeySettings
    if _is_ours(keys.GetMacro(Rhino.ApplicationSettings.ShortcutKey.CtrlK) or ""):
        keys.SetMacro(Rhino.ApplicationSettings.ShortcutKey.CtrlK, "")
    Rhino.RhinoApp.WriteLine("Mind Canvas: removed {} aliases.".format(n))
    return n


if __name__ == "__main__":
    install()
