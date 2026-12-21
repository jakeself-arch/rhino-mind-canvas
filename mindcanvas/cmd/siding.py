"""MCSiding: click wall faces to give them a wood siding pattern (see cmd/finish.py)."""

from . import finish


def run():
    return finish.Session("siding").run()
