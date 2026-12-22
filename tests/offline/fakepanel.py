"""Stands in for the panel (eto/toolcard.py) in the offline tests: it keeps the cards that ask.py hands it and presses
their controls. A fake getter answers a press with GetResult.CustomMessage, as Rhino does.

    install()               ask.py shows its cards here (Rhino.Input has to be in place)
    do("Height", 9.0)       a value set in the panel; numbers in the option's own unit, a list by place or by name
    do("Flip")              a button, or a check box that turns over
    do("Title", "x")        a text typed into a box: what the box can't use raises ValueError, as it shows it there
    say("9'")               the answer to a question
"""
from mindcanvas import ask

CARDS = []


def panel(card):
    CARDS.append(card)
    names = [o.name for o in card.options]
    assert len(names) == len(set(names)), names
    for o in card.options:
        assert o.name.isalnum(), o.name
        assert o.label and "_" not in o.label, o.label
        assert len(o.label) <= (34 if o.kind in ("action", "toggle") else 26), "too long for the panel: " + o.label
        assert o.kind == "action" or o.varies or o.kind == "list" or o.shown() is not None
        assert o.kind != "list" or len(o.labels) == len(o.values) > 0, o.name
        assert o.kind != "list" or o.current() is None or 0 <= o.current() < len(o.values), o.name
    card.was = dict((o.name, o.current() if o.kind in ("list", "toggle") else o.shown()) for o in card.options)       # options change later on
    return True


def install():
    import Rhino
    ask.presenter = panel
    C = Rhino.Input.Custom
    if not hasattr(C, "GetBaseClass"):
        import types
        C.GetBaseClass = types.SimpleNamespace(PostCustomMessage=lambda m: None)


def do(name, v=None):
    card = CARDS[-1]
    o = card.option(name)
    assert o is not None, "{} is not offered: {}".format(name, [x.name for x in card.options])
    if o.kind == "toggle":
        v = (not o.current()) if v is None else o.read(v) if isinstance(v, str) else bool(v)
    elif o.kind == "length" and not isinstance(v, str):
        v = o.check(v / o.per)
    elif o.kind == "list":
        v = o.values.index(v) if v in o.values else o.labels.index(v) if isinstance(v, str) else v
        assert 0 <= v < len(o.values), (name, v)
    elif o.kind != "action":
        v = o.read(v) if isinstance(v, str) else o.check(v)
    assert ask.use(name, v)
    return ask.CHANGED


def say(text):
    assert CARDS[-1].asks is not None, "nothing is asked"
    assert ask.answer(text)
    return ask.CHANGED
