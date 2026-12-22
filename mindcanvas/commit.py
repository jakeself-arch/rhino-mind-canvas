"""A change to one assembly that either works or leaves it as it was, the way the cabinets do it
(cabinets/edit.commit): the new assembly is worked out before the model is touched, so a value that can't be built
changes nothing, and when building still fails the settings and the line go back.

Kinds use it as their update_params (engine.update_params hands their changes over), so the panel, the handles and the
older commands are all covered."""

from . import engine, kinds, live, meta


class Refused(ValueError):
    """A change that can't be made, in words for the person who asked for it."""


def commit(doc, lib, driver, params, name=None, curve=None, also=None):
    """Give a driver new params (and assembly, and line). also: (do, undo), for what belongs to it, like the doors of a
    curtain wall. Raises with a message, the assembly as it was, when the result
    can't be built. Returns the BuildResult."""
    did = driver.Id
    driver = doc.Objects.FindId(did)
    kind, old_name, old = meta.get(driver, meta.TYPE), meta.get(driver, meta.ASSEMBLY), meta.params(driver)
    kmod = kinds.get(kind)
    parts = set(str(o.Id) for o in meta.parts_of(doc, did))
    old_curve = driver.Geometry.DuplicateCurve() if curve is not None else None

    def check():
        kmod.make_context(doc, lib, doc.Objects.FindId(did), name or old_name, params)

    with live.quiet():
        if curve is None:
            check()                                         # raises before anything changes
        elif not doc.Objects.Replace(did, curve):
            raise Refused("Its outline could not be changed (is it locked?).")
        try:
            if curve is not None:
                check()
            if also is not None:
                also[0]()
            meta.write_driver(doc, doc.Objects.FindId(did), kind, name or old_name, params)
            return engine.build(doc, did, lib)
        except Exception:
            if curve is not None:
                doc.Objects.Replace(did, old_curve)
            if also is not None:
                also[1]()
            meta.write_driver(doc, doc.Objects.FindId(did), kind, old_name, old)
            try:
                if set(str(o.Id) for o in meta.parts_of(doc, did)) != parts:       # else it never got to them
                    engine.build(doc, did, lib)
            except Exception as ex:
                print("Mind Canvas: the {} could not be put back ({}); use Undo.".format(kind.replace("_", " "), ex))
            raise


def merged(params, changes):
    """Params with changes on top; None = back to the assembly's own value."""
    out = dict(params)
    for k, v in changes.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


def change(doc, lib, driver, changes):
    """update_params for a kind whose line has no settings of its own."""
    from . import library
    driver = doc.Objects.FindId(driver.Id)
    return commit(doc, lib or library.get(), driver, merged(meta.params(driver), changes))
