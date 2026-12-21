"""One edit = one undo step, and a failed edit changes nothing.

    with safe.edit(doc, "Mind Canvas: move wall", [driver ids]) as e:
        ...                      write drivers, engine.build ...
    e.watch(ids)                 inside: drivers added to the ones put back on a failure

The drivers are remembered (curve + attributes, which hold every setting) before the block. When the block
raises, the ones that changed are put back exactly as they were and rebuilt, and EditFailed carries a
sentence for the user; the undo record is closed either way. engine.build computes every part before
it replaces any, so a wall whose rebuild fails still shows its old parts.

    guard(name, fn)              for display / mouse / Idle handlers: an error never reaches Rhino, is
                                 printed once, and a handler that keeps failing is switched off
"""

import traceback

import System
import Rhino

MAX_ERRORS = 8          # a handler is switched off after this many errors in a row


class EditFailed(Exception):
    """An edit that was rolled back; the message says what happened in the user's words."""


def _guid(x):
    return x if isinstance(x, System.Guid) else System.Guid(str(x))


def _copy(geometry):
    return geometry.DuplicateCurve() if hasattr(geometry, "DuplicateCurve") else geometry.Duplicate()


class edit(object):
    def __init__(self, doc, label, ids=(), lib=None, rebuild=True):
        self.doc, self.label, self.lib, self.rebuild = doc, label, lib, rebuild
        self.saved = {}
        self.also = []             # callables run (before the rebuild) when the edit is put back
        self._ids = list(ids)
        self.undo = 0

    def watch(self, ids):
        from . import engine
        for i in ids:
            k = str(i)
            if k in self.saved:
                continue
            o = self.doc.Objects.FindId(_guid(i))
            if o is not None and not o.IsDeleted:
                self.saved[k] = (_copy(o.Geometry), o.Attributes.Duplicate(), o.RuntimeSerialNumber,
                                 engine.BUILDS.get(k))
        return self

    def on_failure(self, fn):
        self.also.append(fn)

    def __enter__(self):
        self.watch(self._ids)
        self.undo = self.doc.BeginUndoRecord(self.label)     # 0 inside a command: its own record is open
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                return False
            if not issubclass(exc_type, Exception):
                return False
            bad = self.put_back()
        finally:
            if self.undo:
                self.doc.EndUndoRecord(self.undo)
        if exc_type is EditFailed:
            return False
        msg = "{}. Nothing changed.".format(str(exc).rstrip(". ") or exc_type.__name__)
        if bad:
            msg = "{}. {} could not be put back; use Undo.".format(str(exc).rstrip(". "), bad)
        raise EditFailed(msg) from exc

    @staticmethod
    def _same(o, attrs):
        """The settings are the remembered ones (a serial number alone may survive an attribute edit)."""
        from . import meta
        return all(o.Attributes.GetUserString(k) == attrs.GetUserString(k) 
                   for k in (meta.PARAMS, meta.ASSEMBLY, meta.TYPE, "mc.locks", "mc.host"))

    def put_back(self):
        """Restore every remembered driver that changed and rebuild it. Returns how many failed."""
        from . import engine, live
        bad, todo = 0, []
        with live.quiet():
            for fn in self.also:
                try:
                    fn()
                except Exception:
                    bad += 1
            for k, (geom, attrs, serial, builds) in self.saved.items():
                try:
                    o = self.doc.Objects.FindId(_guid(k))
                    stale = engine.BUILDS.get(k) != builds      # else its old parts still stand
                    if o is not None and not o.IsDeleted and o.RuntimeSerialNumber == serial and self._same(o, attrs):
                        if stale:           # built from something else since (its style)
                            todo.append(k)
                        continue
                    if o is None or o.IsDeleted:
                        bad += 1
                        continue
                    self.doc.Objects.Replace(_guid(k), geom)
                    self.doc.Objects.ModifyAttributes(_guid(k), attrs, True)
                    if stale:
                        todo.append(k)
                except Exception:
                    bad += 1
            if self.rebuild:
                try:
                    engine.build_many(self.doc, [self.doc.Objects.FindId(_guid(k)) for k in todo], self.lib)
                except Exception:
                    for k in todo:
                        try:
                            engine.build(self.doc, _guid(k), self.lib, joined=False)
                        except Exception:
                            bad += 1
        return bad


# -- event handlers ------------------------------------------------------------------------------------------
_errors = {}


def failing(name):
    return _errors.get(name, 0) >= MAX_ERRORS


def reset(name=None):
    if name is None:
        _errors.clear()
    else:
        _errors.pop(name, None)


def guard(name, fn, *args):
    """fn(*args), or None when it raised. The first error of a row is printed with its trace, the last one
    says that the handler is now off (turning the UI on again, MCUI, resets it)."""
    n = _errors.get(name, 0)
    if n >= MAX_ERRORS:
        return None
    try:
        out = fn(*args)
        if n:
            _errors[name] = 0
        return out
    except Exception as ex:
        _errors[name] = n + 1
        if n == 0:
            print("Mind Canvas {}: {}\n{}".format(name, ex, traceback.format_exc()))
        elif n + 1 == MAX_ERRORS:
            Rhino.RhinoApp.WriteLine("Mind Canvas: {} kept failing ({}) and is off for now. MCUI turns it back on.".format(name, ex))
        return None
