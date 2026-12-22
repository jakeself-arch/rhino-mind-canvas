"""The commands you use: the last ones, and those you keep on top of the command list. They stay between sessions and
versions, in shortlist.json next to the installed versions (updater.home()). Plain Python (no Rhino).

    recent()        names, the last one first       used(name)      it was started
    kept()          names, in the order kept        toggle(name)    keep it, or let it go
    save()          write what changed; called when a command has ended, never while one starts"""

import os

from . import updater

FILE, MOST = "shortlist.json", 8
LISTS = ("MCCommands", "MCSearch", "MCActions", "!")       # they only lead to other commands
_now = {"home": None, "recent": [], "kept": [], "dirty": False}


def _state():
    home = updater.home()
    if _now["home"] != home:
        d = updater._read(os.path.join(home, FILE), {})
        d = d if isinstance(d, dict) else {}
        for k in ("recent", "kept"):
            _now[k] = [str(x) for x in d.get(k) or []] if isinstance(d.get(k), list) else []
        _now.update(home=home, dirty=False)
    return _now


def recent():
    return list(_state()["recent"])


def kept():
    return list(_state()["kept"])


def used(name):
    st = _state()
    if name in LISTS or st["recent"][:1] == [name]:
        return
    st["recent"] = ([name] + [x for x in st["recent"] if x != name])[:MOST]
    st["dirty"] = True


def put_back(names):
    """After a test that started commands by itself."""
    st = _state()
    if st["recent"] != names:
        st["recent"], st["dirty"] = list(names), True


def toggle(name):
    st = _state()
    st["kept"] = [x for x in st["kept"] if x != name] if name in st["kept"] else st["kept"] + [name]
    st["dirty"] = True
    save()


def save():
    st = _state()
    if st["dirty"]:
        st["dirty"] = False
        try:
            updater._write(os.path.join(st["home"], FILE), {"recent": st["recent"], "kept": st["kept"]})
        except OSError as ex:                   # a full or locked disk: they still count until Rhino closes
            print("Mind Canvas: the command list could not be saved ({})".format(ex))
