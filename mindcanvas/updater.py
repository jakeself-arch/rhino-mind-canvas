"""Getting, installing and leaving versions of the plugin (MCGetUpdates; the window is eto/updates.py).

Rhino runs a complete copy of the plugin from its own folder, home(), and never from the user's project folder. A new
version is put beside the old one, checked, and only then switched on, by one line in active.json. Nothing of the
version in use is changed, so a failure at any point leaves it working, and going back is the same one line.
tools/mindcanvas_launcher.py reads that line when a command starts.

    running()                what this Rhino has loaded
    look(channel)            the newest version on GitHub: "main", or "test" for builds that wait for a test
    install(release)         download, check, switch on (used after Rhino restarts)
    go_back()                switch the version before back on
    Session                  what the window shows and its buttons do, without any window
    Job                      a slow step on its own thread, so that Rhino stays free
    first_start()            called once by the launcher when a version runs for the first time
    install_first(channel)   what tools/install_rhino_mind.py calls

Standard library only and no imports from the package: the first install runs this file by itself. Rhino is only
touched in connect_rhino(). Tested without it: python tests/offline/test_updater.py
"""

import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import zipfile
import zlib

REPO = "jakeself-arch/rhino-mind-canvas"
CHANNELS = {"main": "main", "test": "test-version"}         # channel -> branch
TITLES = {"main": "Main version", "test": "Test version"}
NEEDED = ("version.json", "mindcanvas/boot.py", "mindcanvas/engine.py", "mindcanvas/updater.py", "commands/MCSetup.py",
          "commands/MCGetUpdates.py", "tools/install.py", "tools/mindcanvas_launcher.py", "library/materials/core.json")
LAUNCHER = "mindcanvas_launcher"
MARK = ".installed.json"
NEWS = "WHATS_NEW.txt"
KEEP = 4                    # installed versions left on the disk
EVERY = 20 * 3600           # seconds between two quiet looks
DAMAGED = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, ValueError)     # what zipfile raises
WAIT = 15                   # seconds without an answer: offline

STUB = '''#! python3
# Rhino Mind Canvas: starts this command from the version that is switched on (mindcanvas_launcher.py, one folder up).
import os, sys
_home = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _home not in sys.path:
    sys.path.append(_home)
import mindcanvas_launcher
mindcanvas_launcher.start(os.path.splitext(os.path.basename(__file__))[0])
'''


class UpdateError(Exception):
    """Something didn't work; the message is for the user."""


class Offline(UpdateError):
    pass


class NoAccess(UpdateError):
    pass


class Missing(UpdateError):
    """GitHub let us in, but the file isn't there."""


# -- where things are ----------------------------------------------------------------------------------------
def home():
    if os.environ.get("MINDCANVAS_HOME"):
        return os.environ["MINDCANVAS_HOME"]
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share"), "RhinoMindCanvas")


def _in(*parts):
    return os.path.join(home(), *parts)


def _same(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def is_managed(root):
    """root is one of the copies the updater made."""
    return _same(os.path.dirname(os.path.abspath(root)), _in("versions"))


def user_library(root):
    """Where the user's own library files live: shared by all installed versions; a project folder keeps its own."""
    return _in("library") if is_managed(root) else os.path.join(root, "library")


def _read(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, ValueError):
        return ""


def _retry(fn, *args):
    """Windows refuses to move a file for a moment while a virus scanner reads it."""
    for i in range(20):
        try:
            return fn(*args)
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.15)


def _write_text(path, s):
    if _text(path) == s:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)
    _retry(os.replace, tmp, path)


def _write(path, data):
    _write_text(path, json.dumps(data, indent=2))


def _state():
    st = _read(_in("active.json"))
    if not isinstance(st, dict) or not isinstance(st.get("current"), dict):
        st = _read(_in("active.json.bak"))
    return st if isinstance(st, dict) else {}


def _save_state(st):
    _write(_in("active.json.bak"), st)
    _write(_in("active.json"), st)


def options():
    """The window's settings and what the last look found (kept apart from active.json)."""
    out = {"auto": True, "looked": 0, "found": None}
    out.update(_read(_in("options.json"), {}) or {})
    return out


def set_options(**kw):
    o = options()
    o.update(kw)
    _write(_in("options.json"), o)


# -- versions ----------------------------------------------------------------------------------------------------
def parse(version):
    """"0.2.0-test.3" -> a key that sorts: a test build comes before the version it leads to. None: not a version."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)(?:-[A-Za-z]+\.?(\d+)?)?\s*$", str(version or ""))
    if not m:
        return None
    nums = [int(x) for x in m.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    test = "-" in str(version)
    return tuple(nums), 0 if test else 1, int(m.group(2) or 0)


def compare(a, b):
    """1: a is newer, -1: older, 0: the same number, None: can't tell."""
    a, b = parse(a), parse(b)
    if a is None or b is None:
        return None
    return (a > b) - (a < b)


class Release(object):
    """A version on GitHub. sha says exactly which one: a new commit counts even when nobody raised the number."""

    def __init__(self, channel, sha, version, news=""):
        self.channel, self.sha, self.version, self.news = channel, sha, version, news

    def folder(self):
        return "{}-{}".format(re.sub(r"[^A-Za-z0-9.\-]", "_", self.version), self.sha[:10])


def parse_news(text):
    """WHATS_NEW.txt -> [(heading, [lines])]."""
    out = []
    for line in text.replace("\r", "").split("\n"):
        s = line.strip()
        if s.startswith("- "):
            if not out:
                out.append(("", []))
            out[-1][1].append(s[2:].strip())
        elif s:
            out.append((s, []))
    return out


def news(old, new):
    """What `new` says that `old` didn't, so it is right after skipping versions too."""
    known = set((h, s) for h, lines in parse_news(old) for s in lines)
    out = []
    for h, lines in parse_news(new):
        fresh = [s for s in lines if (h, s) not in known]
        if fresh:
            out.append((h, fresh))
    return out


def branch_of(folder):
    """(branch, commit) of a git folder, read from its files; nothing is run and nothing is changed."""
    git = os.path.join(folder, ".git")
    if os.path.isfile(git):                                 # a worktree
        m = re.match(r"gitdir:\s*(.+)", _text(git))
        git = os.path.join(folder, m.group(1).strip()) if m else git
    head = _text(os.path.join(git, "HEAD")).strip()
    if not head.startswith("ref: "):
        return None, head or None
    ref = head[5:]
    common = _text(os.path.join(git, "commondir")).strip()
    for g in (git, os.path.join(git, common) if common else git):
        sha = _text(os.path.join(g, *ref.split("/"))).strip()
        if not sha:
            m = re.search(r"^([0-9a-f]{40}) " + re.escape(ref) + "$", _text(os.path.join(g, "packed-refs")), re.M)
            sha = m.group(1) if m else ""
        if sha:
            return ref.replace("refs/heads/", "", 1), sha
    return ref.replace("refs/heads/", "", 1), None


def describe(root):
    """The entry of a folder the plugin can run from."""
    e = _read(os.path.join(root, MARK)) if is_managed(root) else None
    if e:
        e["root"] = root
        return e
    v = (_read(os.path.join(root, "version.json"), {}) or {}).get("version")
    branch, sha = branch_of(root)
    return {"root": root, "version": v, "sha": sha, "channel": None, "branch": branch,
            "label": "your project folder" + (" ({})".format(branch) if branch else "")}


def loaded_root():
    f = getattr(sys.modules.get("mindcanvas"), "__file__", None)
    return os.path.dirname(os.path.dirname(os.path.abspath(f))) if f else None


def running():
    root = loaded_root()
    cur = _state().get("current") or {}
    return None if root is None else cur if _same(cur.get("root"), root) else describe(root)


# -- GitHub ----------------------------------------------------------------------------------------------------------
class Web(object):
    """The public way in: no account, no git, nothing to sign in to."""

    def __init__(self, repo=REPO):
        self.repo = repo

    def get(self, url, to=None, tell=None):
        import urllib.error
        import urllib.request
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rhino-mind-canvas-updater", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=WAIT) as r:
                if to is None:
                    return r.read()
                done = 0
                with open(to, "wb") as f:
                    while True:
                        b = r.read(1 << 16)
                        if not b:
                            return done
                        f.write(b)
                        done += len(b)
                        if tell:
                            tell("Downloading, {:.1f} MB so far".format(done / 1e6))
        except urllib.error.HTTPError as ex:
            if ex.code in (401, 403, 404):
                raise NoAccess("GitHub answered {} for {}".format(ex.code, url))
            raise UpdateError("GitHub has a problem right now (it answered {}). Try again later.".format(ex.code))
        except urllib.error.URLError as ex:
            if isinstance(ex.reason, ssl.SSLError):
                raise NoAccess("the secure connection to GitHub failed ({})".format(ex.reason))
            raise Offline("GitHub can't be reached. Check the internet connection and try again.")
        except ssl.SSLError as ex:
            raise NoAccess("the secure connection to GitHub failed ({})".format(ex))
        except Exception as ex:                             # timeouts, a connection that breaks off
            if to is not None and isinstance(ex, OSError) and getattr(ex, "filename", None):
                raise                                       # the disk, not the network
            raise Offline("The connection to GitHub broke off. Try again.")

    def branches(self):
        s = self.get("https://github.com/{}.git/info/refs?service=git-upload-pack".format(self.repo)).decode("utf-8", "replace")
        out = dict((b, sha) for sha, b in re.findall(r"([0-9a-f]{40}) refs/heads/([^\s\0]+)", s))
        if not out:
            raise UpdateError("GitHub sent an answer that makes no sense. Try again later.")
        return out

    def file(self, sha, name):
        return self.get("https://raw.githubusercontent.com/{}/{}/{}".format(self.repo, sha, name)).decode("utf-8")

    def archive(self, sha, to, tell=None):
        self.get("https://codeload.github.com/{}/zip/{}".format(self.repo, sha), to, tell)


class Git(object):
    """The way in when the project is private: the git on this computer, which already knows its GitHub sign-in.
    It works in a folder of its own and never asks for anything."""

    def __init__(self, url=None):
        self.url = url or "https://github.com/{}.git".format(REPO)
        self.exe = shutil.which("git")
        if self.exe is None:
            for base in (os.environ.get("ProgramFiles"), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
                p = os.path.join(base or "", "Git", "cmd", "git.exe")
                if base and os.path.isfile(p):
                    self.exe = p
                    break

    def run(self, *args):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="", SSH_ASKPASS="")
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(k, None)
        os.makedirs(home(), exist_ok=True)
        try:
            p = subprocess.run([self.exe] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                               cwd=home(), timeout=180, creationflags=0x08000000 if os.name == "nt" else 0)     # no console window
        except subprocess.TimeoutExpired:
            raise Offline("The connection to GitHub took too long. Try again.")
        if p.returncode:
            err = p.stderr.decode("utf-8", "replace").strip()
            if "resolve host" in err or "onnect to" in err or "timed out" in err:
                raise Offline("GitHub can't be reached. Check the internet connection and try again.")
            raise NoAccess(err.split("\n")[-1])
        return p.stdout

    def branches(self):
        out = {}
        for line in self.run("ls-remote", "--heads", self.url).decode("utf-8").split("\n"):
            if "\trefs/heads/" in line:
                sha, ref = line.split("\t")
                out[ref[len("refs/heads/"):]] = sha
        return out

    def _have(self, sha):
        cache = _in("git-cache")
        if not os.path.isdir(os.path.join(cache, "objects")):
            self.run("init", "--bare", "-q", cache)
        try:
            self.run("--git-dir", cache, "cat-file", "-e", sha + "^{tree}")
        except NoAccess:
            self.run("--git-dir", cache, "fetch", "-q", "--depth", "1", self.url, sha)
        return cache

    def file(self, sha, name):
        cache = self._have(sha)
        try:
            return self.run("--git-dir", cache, "show", "{}:{}".format(sha, name)).decode("utf-8")
        except NoAccess:
            raise Missing(name)

    def archive(self, sha, to, tell=None):
        if tell:
            tell("Downloading")
        self.run("--git-dir", self._have(sha), "archive", "--format=zip", "--prefix=plugin/", "-o", to, sha)


class Remote(object):
    """The web, and git where the web is not let in."""

    def __init__(self, web=None, git=None):
        self.web, self.git, self.use = web or Web(), git, None
        self.let_in = False             # the web answered before: a refusal now means that the file isn't there

    def _do(self, name, *args):
        if self.use is None:
            try:
                out = getattr(self.web, name)(*args)
                self.let_in = True
                return out
            except NoAccess as ex:
                if self.let_in and "404" in str(ex):
                    raise Missing(str(ex))
                git = self.git or Git()
                if git.exe is None:
                    raise NoAccess("GitHub did not let this computer in ({}). The project may have been made private. Install git "
                                   "and sign in to GitHub with it once, then try again.".format(ex))
                self.use = git
        try:
            return getattr(self.use, name)(*args)
        except NoAccess as ex:
            raise NoAccess("GitHub did not let this computer in ({}). If the project is private now, sign in to GitHub with git "
                           "once on this computer, then try again.".format(ex))

    def branches(self):
        return self._do("branches")

    def file(self, sha, name):
        return self._do("file", sha, name)

    def archive(self, sha, to, tell=None):
        return self._do("archive", sha, to, tell)


def look(channel, remote=None, commit=None):
    """The newest version of a channel, or the one of a commit (all 40 characters). Raises UpdateError."""
    remote = remote or Remote()
    sha = commit or remote.branches().get(CHANNELS[channel])
    if sha is None:
        raise UpdateError("There is no test version right now. Everything finished is in the main version." if channel == "test"
                          else "The main version was not found on GitHub.")
    try:
        version = str(json.loads(remote.file(sha, "version.json"))["version"])
    except (Missing, ValueError, KeyError, TypeError):
        raise UpdateError("The {} on GitHub is from before one-click updates, so it can't be installed from here yet.".format(TITLES[channel].lower()))
    try:
        text = remote.file(sha, NEWS)
    except Missing:
        text = ""
    return Release(channel, sha, version, text)


# -- installing ------------------------------------------------------------------------------------------------------
class _Lock(object):
    """One install at a time, also with two Rhinos open. A lock left by a crash is ignored after ten minutes."""

    def __enter__(self):
        os.makedirs(home(), exist_ok=True)
        self.path = _in("installing.lock")
        try:
            if time.time() - os.path.getmtime(self.path) > 600:
                os.remove(self.path)
        except OSError:
            pass
        try:
            os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            raise UpdateError("Another Rhino is installing a version right now. Try again when it is done.")
        return self

    def __exit__(self, *a):
        try:
            os.remove(self.path)
        except OSError:
            pass


def unpack(path, folder, sha):
    """Unpack a download, after making sure that it is whole and the version that was asked for."""
    try:
        z = zipfile.ZipFile(path)
    except DAMAGED:
        raise UpdateError("The download is damaged. Try again.")
    with z:
        if z.comment.decode("ascii", "replace").strip() != sha:
            raise UpdateError("The download is not the version that was asked for. Try again.")
        for info in z.infolist():
            parts = info.filename.replace("\\", "/").split("/")[1:]
            if not parts or parts == [""] or info.is_dir():
                continue
            if any(p in ("", ".", "..") or ":" in p for p in parts):
                raise UpdateError("The download has a file in a place where it doesn't belong ({}).".format(info.filename))
            to = os.path.join(folder, *parts)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            try:
                with z.open(info) as a, open(to, "wb") as b:            # checks each file against its checksum
                    shutil.copyfileobj(a, b)
            except DAMAGED:
                raise UpdateError("The download is damaged ({}). Try again.".format(info.filename))


def check(folder):
    """Everything is there and readable: the needed files, every script (compiled, which also makes the first start
    quicker) and every library file."""
    import py_compile
    missing = [n for n in NEEDED if not os.path.isfile(os.path.join(folder, *n.split("/")))]
    if missing:
        raise UpdateError("The new version is not complete ({} is missing).".format(missing[0]))
    for top in ("mindcanvas", "commands", "tools", "library"):
        for where, _, files in os.walk(os.path.join(folder, top)):
            for name in files:
                p = os.path.join(where, name)
                try:
                    if name.endswith(".py"):
                        py_compile.compile(p, doraise=True)
                    elif name.endswith(".json"):
                        with open(p, encoding="utf-8") as f:
                            json.load(f)
                except (py_compile.PyCompileError, SyntaxError, ValueError) as ex:
                    raise UpdateError("The new version has a file that can't be read ({}: {}).".format(name, str(ex).strip().split("\n")[-1]))


def adopt_library(root):
    """Copy the user's own styles and profiles (zz_...) from a project folder. What is already there stays."""
    n = 0
    src = os.path.join(root, "library")
    if is_managed(root) or not os.path.isdir(src):
        return n
    for section in sorted(os.listdir(src)):
        folder = os.path.join(src, section)
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            if not (name.startswith("zz_") and name.endswith(".json")):
                continue
            theirs, to = _read(os.path.join(folder, name)), _in("library", section, name)
            if not isinstance(theirs, dict) or (os.path.exists(to) and not isinstance(_read(to), dict)):
                continue
            ours = _read(to, {})
            new = dict((k, v) for k, v in theirs.items() if k not in ours)
            if new:
                ours.update(new)
                _write(to, ours)
                n += len(new)
    return n


def write_starters(root):
    """The scripts Rhino's command names run: one per command, all the same."""
    _write_text(_in(LAUNCHER + ".py"), _text(os.path.join(root, "tools", LAUNCHER + ".py")))
    for name in sorted(os.listdir(os.path.join(root, "commands"))):
        if name.startswith("MC") and name.endswith(".py"):
            _write_text(_in("commands", name), STUB)


def installed(release):
    """The folder of a version that is on this computer already, or None."""
    root = _in("versions", release.folder())
    e = _read(os.path.join(root, MARK))
    ok = e and e.get("sha") == release.sha and all(os.path.isfile(os.path.join(root, *n.split("/"))) for n in NEEDED)
    return root if ok else None


def _switch(entry, previous):
    st = _state()
    st.update(current=entry, previous=previous, trial=True)
    _save_state(st)


def install(release, remote=None, tell=None, came_from=None):
    """Download, check and switch on a version. Whatever goes wrong before the last step changes nothing.
    came_from: the project folder that ran until now (first install). Returns the version's entry."""
    tell = tell or (lambda s: None)
    remote = remote or Remote()
    with _Lock():
        try:
            root = installed(release)
            if root is None:
                root = _in("versions", release.folder())
                work = _in("downloads", release.sha[:10])
                shutil.rmtree(work, ignore_errors=True)
                stage = os.path.join(work, "plugin")
                os.makedirs(stage)
                try:
                    tell("Downloading")
                    remote.archive(release.sha, os.path.join(work, "plugin.zip"), tell)
                    tell("Unpacking")
                    unpack(os.path.join(work, "plugin.zip"), stage, release.sha)
                    tell("Checking")
                    check(stage)
                    got = str(_read(os.path.join(stage, "version.json"), {}).get("version"))
                    _write(os.path.join(stage, MARK), {"version": got, "label": got, "sha": release.sha, "channel": release.channel,
                                                       "installed": time.time()})
                    os.makedirs(os.path.dirname(root), exist_ok=True)
                    if os.path.exists(root):                    # an incomplete copy of the same version
                        _retry(os.rename, root, os.path.join(work, "old"))
                    _retry(os.rename, stage, root)
                finally:
                    shutil.rmtree(work, ignore_errors=True)
            tell("Switching over")
            now = running() if came_from is None else describe(came_from)
            if now is not None:
                adopt_library(now["root"])
            write_starters(root)
            entry = describe(root)
            entry["channel"] = release.channel
            st = _state()
            before = st.get("current")
            if not before or not os.path.isfile(os.path.join(before.get("root", ""), "mindcanvas", "boot.py")):
                before = now                                    # Go back leads to the project folder
            if before and _same(before["root"], root):
                before = st.get("previous")
            if before and not can_leave(before):
                before = st.get("previous") if can_leave(st.get("previous")) else None
            _switch(entry, before)
            tidy()
            return entry
        except UpdateError:
            raise
        except OSError as ex:
            raise UpdateError("The files could not be saved ({}).".format(ex.strerror or ex))


def can_leave(e):
    """Whether Go back may lead to a version: one that is there and that MCGetUpdates can leave again. The first test
    versions had an update window that can't open in Rhino. From a project folder the launcher leads back."""
    root = (e or {}).get("root") or ""
    there = lambda n: os.path.isfile(os.path.join(root, "mindcanvas", n))
    return there("boot.py") and (not is_managed(root) or there("updates_typed.py"))


def previous():
    """The version Go back returns to, or None."""
    e = _state().get("previous")
    return e if e and os.path.isfile(os.path.join(e.get("root", ""), "mindcanvas", "boot.py")) else None


def go_back():
    with _Lock():
        e = previous()
        if e is None:
            raise UpdateError("There is no earlier version on this computer.")
        try:
            _switch(e, _state().get("current"))
        except OSError as ex:
            raise UpdateError("The change could not be saved ({}).".format(ex.strerror or ex))
        return e


def tidy():
    """Delete old copies, never one that is on, that Go back returns to or that this Rhino uses."""
    folder, st = _in("versions"), _state()
    roots = [os.path.join(folder, n) for n in os.listdir(folder)]
    roots.sort(key=lambda r: (_read(os.path.join(r, MARK), {}) or {}).get("installed", 0), reverse=True)
    keep = [loaded_root()] + [(st.get(k) or {}).get("root") for k in ("current", "previous")]
    for r in roots[KEEP:]:
        if not any(_same(r, k) for k in keep):
            try:
                os.remove(os.path.join(r, MARK))
            except OSError:
                pass
            shutil.rmtree(r, ignore_errors=True)


# -- Rhino -----------------------------------------------------------------------------------------------------------
def connect_rhino(root, quiet=True):
    """Point the MC... names, the short names and Ctrl+K at the starters. On Rhino's own thread."""
    import runpy
    return runpy.run_path(os.path.join(root, "tools", "install.py"))["install"](_in("commands"), quiet=quiet)


def folder_before():
    """The project folder the MC... names in Rhino run from now, or None (before the first install)."""
    try:
        import Rhino
        aliases = Rhino.ApplicationSettings.CommandAliasList
        for name in ("MCSetup", "MCWall"):
            m = re.search(r'"([^"]+)[\\/]commands[\\/]MC\w+\.py"', (aliases.GetMacro(name) or "") if aliases.IsAlias(name) else "")
            if m and not _same(m.group(1), home()) and os.path.isfile(os.path.join(m.group(1), "mindcanvas", "boot.py")):
                return m.group(1)
    except Exception as ex:
        print("Rhino Mind Canvas: {}".format(ex))
    return None


def _say(msg):
    try:
        import Rhino
        Rhino.RhinoApp.WriteLine("Rhino Mind Canvas: " + msg)
    except ImportError:
        print("Rhino Mind Canvas: " + msg)


def first_start():
    """A version runs for the first time after it was switched on (the launcher calls this once)."""
    import importlib
    root = loaded_root()
    write_starters(root)
    connect_rhino(root)
    broken = []
    for name in sorted(os.listdir(os.path.join(root, "mindcanvas", "cmd"))):
        if name.endswith(".py") and not name.startswith("_"):
            try:
                importlib.import_module("mindcanvas.cmd." + name[:-3])
            except Exception as ex:
                broken.append("{} ({})".format(name[:-3], ex))
    _say("{} is running now. MCGetUpdates shows what changed.".format(describe(root)["label"]))
    for b in broken:
        _say("this command can't load in this version: " + b)
    return broken


def install_first(channel="test", remote=None, commit=None):
    """The first install, from the one file the user runs by hand. commit: that version instead of the newest."""
    try:
        _say("looking for the newest version." if not commit else "looking for the version {}.".format(commit[:10]))
        remote = remote or Remote()
        r = look(channel, remote, commit)
        _say("getting {}. Rhino waits for a moment.".format(r.version))
        said = []

        def tell(s):
            if s.split(",")[0] not in said:
                said.append(s.split(",")[0])
                _say(s.split(",")[0].lower() + ".")
        entry = install(r, remote, tell, came_from=folder_before())
        connect_rhino(entry["root"])
    except UpdateError as ex:
        _say("nothing was installed. {}".format(ex))
        return None
    if loaded_root():
        _say("{} is installed. Close Rhino and open it again, then type MCSetup.".format(entry["label"]))
    else:
        _say("{} is installed. Type MCSetup to start.".format(entry["label"]))
    return entry


# -- without holding up Rhino -----------------------------------------------------------------------------------------
class Job(object):
    """fn(tell) on its own thread. poll() from a timer: it hands the thread a moment to work and says whether it is
    done. Needed because Rhino may keep Python to itself between two scripts."""

    def __init__(self, fn):
        self.fn, self.note, self.result, self.error, self.done = fn, "", None, None, False
        self.thread = threading.Thread(target=self._run, name="Rhino Mind Canvas updates")
        self.thread.daemon = True
        self.thread.start()

    def _run(self):
        try:
            self.result = self.fn(self._tell)
        except UpdateError as ex:
            self.error = str(ex)
        except Exception as ex:
            self.error = "Something unexpected went wrong ({}: {}).".format(type(ex).__name__, ex)
        self.done = True

    def _tell(self, s):
        self.note = s

    def poll(self, wait=0.02):
        if not self.done:
            self.thread.join(wait)
        return self.done


def due(now=None):
    """Time for a quiet look: once a day, unless it is switched off or this is a project folder."""
    o, root = options(), loaded_root()
    return bool(o["auto"] and root and is_managed(root) and (now or time.time()) - (o["looked"] or 0) > EVERY)


def quiet_look(remote=None):
    """Remember what is new; being offline is no news."""
    st = _state().get("current") or {}
    set_options(looked=time.time())
    try:
        r = look(st.get("channel") or "main", remote)
    except UpdateError:
        return None
    set_options(found={"sha": r.sha, "version": r.version, "channel": r.channel})
    return waiting()


def waiting():
    """The version found by the last look that isn't switched on yet ("0.3.0"), or None."""
    f, st = options()["found"], _state()
    if not f or not st.get("current") or f.get("sha") in (st["current"].get("sha"), None) or f["sha"] in (st.get("bad") or {}):
        return None
    if f.get("channel") != st["current"].get("channel"):
        return None
    return f.get("version")


class Session(object):
    """The window's content. Everything slow runs in a Job; tick() from a timer moves things on."""

    def __init__(self, remote=None, run=None):
        self.remote, self.run = remote, run or Job
        self.now = running()
        cur = _state().get("current") or {}
        self.channel = cur.get("channel") or "main"
        self.release = self.job = None
        self.state, self.message = "start", ""
        self.switched = None                # the entry that starts with the next Rhino
        if cur and self.now and not _same(cur.get("root"), self.now["root"]):
            self.state, self.switched = "restart", cur

    # what it shows
    def running_label(self):
        return self.now["label"] if self.now else "nothing yet"

    def running_note(self):
        e = self.now or {}
        if e.get("channel"):
            return TITLES[e["channel"]] + ", " + (e.get("sha") or "")[:7]
        return "Runs straight from this folder" if e else ""

    def headline(self):
        r = self.release
        return {"start": "", "looking": "Looking for a new version",
                "none": "You have the newest version",
                "found": "Version {} is ready".format(r.version) if r else "",
                "installing": "Installing {}".format(r.version) if r else "",
                "restart": "{} starts with the next Rhino".format(self.switched["label"]) if self.switched else "",
                "failed": "That didn't work"}[self.state]

    def detail(self):
        if self.state == "installing":
            return (self.job.note if self.job else "") or "Starting"
        if self.state == "restart":
            return "Close Rhino and open it again. Until then it keeps using {}.".format(self.running_label())
        if self.state == "failed":
            return self.message + " You still have {} and it works as before.".format(self.running_label())
        if self.state == "found":
            why = (_state().get("bad") or {}).get(self.release.sha)
            if why:
                return "This version did not start on this computer last time ({}).".format(why)
            c = compare(self.release.version, (self.now or {}).get("version"))
            return "It is older than the one you have." if c == -1 else ""
        return ""

    def changes(self):
        """[(heading, [lines])] for the version on show."""
        if self.state in ("found", "installing", "failed") and self.release:
            out = news(_text(os.path.join(self.now["root"], NEWS)) if self.now else "", self.release.news)
            older = compare(self.release.version, (self.now or {}).get("version")) == -1
            return out or ([] if older else [("", ["Fixes and small improvements."])])
        if self.state == "restart":
            return news(_text(os.path.join(self.now["root"], NEWS)), _text(os.path.join(self.switched["root"], NEWS)))
        if self.state == "none" and self.now:               # what the last update brought
            before = _state().get("previous") or {}
            return news(_text(os.path.join(before.get("root", ""), NEWS)) if before else "", _text(os.path.join(self.now["root"], NEWS)))
        return []

    def main_button(self):
        """(text, fn) or None."""
        if self.state == "found" or (self.state == "failed" and self.release):
            return ("Install {}".format(self.release.version), self.install) if self.state == "found" else ("Try again", self.install)
        if self.state in ("start", "none", "failed", "restart"):
            return "Look again" if self.state != "start" else "Look for a new version", self.look
        return None

    def back_button(self):
        if self.busy():
            return None
        e = previous()
        return ("Go back to {}".format(e["label"]), self.back) if e else None

    def busy(self):
        return self.job is not None

    # what it does
    def set_channel(self, channel):
        if channel != self.channel and not self.busy():
            self.channel = channel
            self.look()

    def look(self):
        if self.busy():
            return
        self.state, self.release = "looking", None
        channel, remote = self.channel, self.remote
        self.job = self.run(lambda tell: look(channel, remote))
        self.then = self._looked

    def _looked(self, release):
        self.release = release
        set_options(looked=time.time(), found={"sha": release.sha, "version": release.version, "channel": release.channel})
        cur = _state().get("current") or {}
        if self.now and release.sha == self.now.get("sha") and self.now.get("channel"):
            self.state = "none"
            if _same(cur.get("root"), self.now["root"]) and cur.get("channel") != release.channel:     # the same version in both
                cur["channel"] = self.now["channel"] = release.channel
                st = _state()
                st["current"] = cur
                _save_state(st)
            if cur and not _same(cur.get("root"), self.now["root"]):        # another one is switched on for the next start
                self.state, self.switched = "restart", cur
        elif release.sha == cur.get("sha") and installed(release):
            self.state, self.switched = "restart", cur
        else:
            self.state = "found"

    def install(self):
        if self.busy() or self.release is None:
            return
        self.state = "installing"
        r, remote = self.release, self.remote
        self.job = self.run(lambda tell: install(r, remote, tell))
        self.then = self._installed

    def _installed(self, entry):
        self.state, self.switched = "restart", entry
        if self.now and _same(entry["root"], self.now["root"]):
            self.state = "none"
        try:
            connect_rhino(entry["root"])        # new commands get their names now; first_start() does it again
        except ImportError:
            pass
        except Exception as ex:
            print("Rhino Mind Canvas: names not set yet ({})".format(ex))

    def back(self):
        if self.busy():
            return
        try:
            e = go_back()
        except UpdateError as ex:
            self.state, self.message, self.release = "failed", str(ex), None
            return
        self.release = None
        self.state, self.switched = ("none", None) if self.now and _same(e["root"], self.now["root"]) else ("restart", e)

    def tick(self):
        """True when the window has to be drawn again."""
        if self.job is None:
            return False
        note = self.job.note
        if not self.job.poll():
            return note != self.job.note
        job, self.job = self.job, None
        if job.error is not None:
            self.message = job.error
            self.state = "failed"
        else:
            self.then(job.result)
        return True
