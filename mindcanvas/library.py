"""Assembly library: merges every JSON file under library/<section>/.

Sections:
    materials   name -> {color, render, section, print}
    profiles    name -> {type, ...dimensions}
    framing     name -> framing-system rules (wood, metal, ...)
    assemblies  name -> {kind, layers: [...], ...}
    layers      name -> reusable layer preset; assembly layers may say
                {"preset": "<name>", ...overrides}
    styles      name -> drawing style (phase 3)
    openings    name -> window / door type (phase 4, see mindcanvas/openings)
    entourage   name -> line-drawn figure (phase 8, see mindcanvas/entourage)
    finishes    name -> siding or trim style (see mindcanvas/finishes/styles.py)

Adding content never requires code: drop a new .json file into the right
folder. Keys starting with "_" (e.g. "_comment") are ignored. Later files
override earlier ones (alphabetical), so a "zz_my_overrides.json" wins.
"""

import json
import os

SECTIONS = ("materials", "profiles", "framing", "assemblies", "layers", "styles", "openings", "entourage",
            "finishes")
USER_ASSEMBLIES = "zz_user_assemblies.json"
USER_FILE = "zz_user_{}.json"      # e.g. library/profiles/zz_user_profiles.json

from . import updater          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBRARY_DIR = os.path.join(ROOT, "library")
USER_DIR = updater.user_library(ROOT)      # the user's own files; outside the version's folder when it was installed by MCGetUpdates

DEFAULT_MATERIAL = {
    "color": [160, 160, 160],
    "section": {"fill": "white", "boundary_weight": 1.0},
}


class LibraryError(Exception):
    pass


class Library(object):
    def __init__(self, directory=LIBRARY_DIR, user=None):
        self.directory = directory
        self.user = user or (USER_DIR if directory == LIBRARY_DIR else directory)      # where new entries are saved
        self.data = dict((s, {}) for s in SECTIONS)
        self.sources = {}
        self.warnings = []
        self._stamp = None
        self._shipped = {}         # the files' assemblies, without the model's
        self._model = {}           # the model's own: name -> definition
        self._model_key = None
        self.version = 0           # grows with every change to the content
        self.load()

    # -- loading ---------------------------------------------------------
    def _files(self):
        out = []
        for section in SECTIONS:
            for top in (self.directory,) + ((self.user,) if self.user != self.directory else ()):       # the user's come last and win
                folder = os.path.join(top, section)
                if not os.path.isdir(folder):
                    continue
                for name in sorted(os.listdir(folder)):
                    if name.lower().endswith(".json"):
                        out.append((section, os.path.join(folder, name)))
        return out

    def _current_stamp(self):
        return tuple((p, os.path.getmtime(p)) for _, p in self._files())

    def load(self):
        self.data = dict((s, {}) for s in SECTIONS)
        self.sources = {}
        self.warnings = []
        for section, path in self._files():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = json.load(f)
            except ValueError as e:
                raise LibraryError("Invalid JSON in {}: {}".format(path, e))
            for key, value in content.items():
                if key.startswith("_"):
                    continue
                self.data[section][key] = value
                self.sources[(section, key)] = path
        self._stamp = self._current_stamp()
        self._shipped = self.data["assemblies"]
        self._overlay()

    # -- the model's own assemblies --------------------------------------
    def _overlay(self):
        self.data["assemblies"] = dict(self._shipped)
        self.data["assemblies"].update(self._model)
        self.version += 1

    def set_model_entries(self, entries, key=None):
        """Lay the model's assemblies over the files' ones ({} = none)."""
        self._model, self._model_key = dict(entries or {}), key
        self._overlay()

    def is_model_entry(self, name):
        return name in self._model

    def shipped(self, name):
        """The files' definition of an assembly the model may have changed, or None."""
        return self._shipped.get(name)

    def refresh(self):
        """Reload if any library file was added, removed or edited."""
        if self._current_stamp() != self._stamp:
            self.load()
        return self

    # -- accessors -------------------------------------------------------
    def material(self, name):
        if name is None:
            return None
        m = self.data["materials"].get(name)
        if m is None:
            msg = "Material '{}' not in library; using a default gray.".format(name)
            if msg not in self.warnings:
                self.warnings.append(msg)
            return dict(DEFAULT_MATERIAL)
        return m

    def profile(self, name):
        p = self.data["profiles"].get(name)
        if p is None:
            raise LibraryError("Profile '{}' not found in library/profiles".format(name))
        return p

    def framing_system(self, name):
        f = self.data["framing"].get(name)
        if f is None:
            raise LibraryError("Framing system '{}' not found in library/framing".format(name))
        return f

    def assembly(self, name):
        a = self.data["assemblies"].get(name)
        if a is None:
            raise LibraryError("Assembly '{}' not found in library/assemblies".format(name))
        return a

    def assemblies(self, kind=None):
        names = [n for n, a in self.data["assemblies"].items()
                 if kind is None or a.get("kind") == kind]
        return sorted(names)

    def layer_preset(self, name):
        p = self.data["layers"].get(name)
        if p is None:
            raise LibraryError("Layer preset '{}' not found in library/layers".format(name))
        return p

    def resolve_layer(self, spec):
        """Expand {"preset": name, ...} into a full layer spec (spec keys win,
        options are merged)."""
        if "preset" not in spec:
            return spec
        base = self.layer_preset(spec["preset"])
        out = dict(base)
        out.setdefault("name", spec["preset"])
        for k, v in spec.items():
            if k == "preset":
                continue
            if k == "options":
                merged = dict(base.get("options", {}))
                merged.update(v)
                out[k] = merged
            else:
                out[k] = v
        return out

    def save_entry(self, section, name, definition, filename=None):
        """Write one entry to library/<section>/<filename> (default zz_user_<section>.json),
        keeping the file's other entries. Returns the path."""
        if section not in SECTIONS:
            raise LibraryError("Unknown library section '{}'".format(section))
        folder = os.path.join(self.user, section)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        path = os.path.join(folder, filename or USER_FILE.format(section))
        content = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                content = json.load(f)
        content[name] = definition
        with open(path, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=2)
        self.load()
        return path

    def remove_entry(self, section, name, filename=None):
        """Delete an entry from a user file (never from the shipped files). Returns True if found."""
        path = os.path.join(self.user, section, filename or USER_FILE.format(section))
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            content = json.load(f)
        if name not in content:
            return False
        del content[name]
        if content:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(content, f, indent=2)
        else:
            os.remove(path)
        self.load()
        return True

    def is_user_entry(self, section, name):
        if section == "assemblies" and self.is_model_entry(name):
            return False
        src = self.sources.get((section, name), "")
        return os.path.basename(src).startswith("zz_") or (self.user != self.directory and src.startswith(self.user + os.sep))

    def save_assembly(self, name, definition):
        """Write an assembly to library/assemblies/zz_user_assemblies.json."""
        return self.save_entry("assemblies", name, definition, USER_ASSEMBLIES)

    def style(self, name):
        return self.data["styles"].get(name)


def open_folder():
    """Show the folder for the user's own library files."""
    import System
    if not os.path.isdir(USER_DIR):
        os.makedirs(USER_DIR)
    System.Diagnostics.Process.Start("explorer.exe", USER_DIR)


_LIBRARY = None


def get(force_reload=False):
    """Shared library instance, reloaded automatically when files change."""
    global _LIBRARY
    if _LIBRARY is None or force_reload:
        _LIBRARY = Library()
    else:
        _LIBRARY.refresh()
    _follow_model(_LIBRARY)
    return _LIBRARY


def _follow_model(lib):
    """Show the active model's own assemblies (a string compare unless they changed)."""
    try:
        from . import styles
        key = styles.key_of_model()
        if key != lib._model_key:
            lib.set_model_entries(styles.read(key), key)
    except ImportError:         # offline, without Rhino
        pass
