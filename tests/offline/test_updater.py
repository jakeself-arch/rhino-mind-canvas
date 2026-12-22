"""Updates (mindcanvas/updater.py, tools/mindcanvas_launcher.py, tools/install_rhino_mind.py) with real git repositories,
real downloads (made by git archive, as GitHub does) and real files in a scratch folder. Only Rhino and the network are
stand-ins; every "Rhino" is a new process (fakesession.py). Needs git: python tests/offline/test_updater.py"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="mind canvas ")               # with a space, like his folder
os.environ["MINDCANVAS_HOME"] = HOME = os.path.join(TMP, "home")
sys.path.insert(0, ROOT)
from mindcanvas import updater as u
del sys.modules["mindcanvas"]           # this process is not a Rhino with the plugin loaded

# -- numbers -------------------------------------------------------------------------------------------------
order = ["0.1.0", "0.2.0-test.1", "0.2.0-test.2", "0.2.0-test.10", "0.2.0", "0.2.1", "0.10.0", "1.0"]
for i, a in enumerate(order):
    for j, b in enumerate(order):
        assert u.compare(a, b) == (i > j) - (i < j), (a, b)
assert u.compare("1.0", "1.0.0") == 0 and u.compare("v1.2", "1.2") == 0
assert u.compare(None, "1.0") is None and u.compare("soon", "1.0") is None

old = "Walls\n- One\n- Two\n"
assert u.news(old, "Doors\n- Three\n\nWalls\n- One\n- Two\n- Four\n") == [("Doors", ["Three"]), ("Walls", ["Four"])]
assert u.news(old, old) == [] and u.news("", old) == [("Walls", ["One", "Two"])] and u.news("", "- x\r\n") == [("", ["x"])]


# -- a GitHub in a folder ----------------------------------------------------------------------------------------
def git(folder, *args):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    p = subprocess.run(["git", "-C", folder] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    assert p.returncode == 0, p.stdout.decode()
    return p.stdout


def put(folder, name, s):
    p = os.path.join(folder, *name.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


HUB, WORK = os.path.join(TMP, "hub.git"), os.path.join(TMP, "work")
os.makedirs(WORK)
subprocess.check_call(["git", "init", "-q", "--bare", HUB])
git(WORK, "init", "-q")
git(WORK, "remote", "add", "origin", HUB)

# the plugin of these tests: the real updater, launcher, install and library, and small stand-ins for the rest
for name in ("mindcanvas/updater.py", "mindcanvas/library.py", "tools/install.py", "tools/mindcanvas_launcher.py", "tools/aliases.json",
             "library/materials/core.json", ".gitattributes"):
    put(WORK, name, open(os.path.join(ROOT, *name.split("/")), encoding="utf-8").read())
for name in ("engine", "live"):
    put(WORK, "mindcanvas/{}.py".format(name), "")
put(WORK, "mindcanvas/__init__.py", "")
put(WORK, "mindcanvas/cmd/__init__.py", "")
put(WORK, "mindcanvas/boot.py", "import importlib\ndef run(name):\n    importlib.import_module('mindcanvas.cmd.' + name).run()\n")
SETUP = "def run():\n    import mindcanvas, os\n    print('SETUP {} from ' + os.path.dirname(os.path.dirname(mindcanvas.__file__)))\n"
STUB = open(os.path.join(ROOT, "commands", "MCGetUpdates.py")).read()


def command(name, body):
    put(WORK, "commands/MC{}.py".format(name), STUB.replace("getupdates", name.lower()))
    put(WORK, "mindcanvas/cmd/{}.py".format(name.lower()), body)


def commit(branch, msg="x"):
    git(WORK, "add", "-A")
    git(WORK, "commit", "-q", "-m", msg)
    git(WORK, "push", "-q", "-f", "origin", "HEAD:refs/heads/" + branch)
    return git(WORK, "rev-parse", "HEAD").decode().strip()


def release(version, news=None, branch="test-version"):
    put(WORK, "version.json", json.dumps({"version": version}))
    if news is not None:
        put(WORK, "WHATS_NEW.txt", news)
    command("Setup", SETUP.format(version))
    return commit(branch, version)


class Hub(u.Web):
    """Answers the updater's three kinds of request from the scratch repository."""
    offline, breaks = False, None

    def get(self, url, to=None, tell=None):
        if self.offline:
            return super(Hub, self).get("http://127.0.0.1:9/")             # a real refused connection
        if "info/refs" in url:
            return git(HUB, "upload-pack", "--advertise-refs", HUB)
        m = re.match(r"https://raw.githubusercontent.com/[^/]+/[^/]+/([0-9a-f]{40})/(.+)", url)
        if m:
            p = subprocess.run(["git", "-C", HUB, "show", m.group(1) + ":" + m.group(2)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if p.returncode:
                raise u.NoAccess("GitHub answered 404 for " + url)
            return p.stdout
        sha = re.match(r"https://codeload.github.com/.+/zip/([0-9a-f]{40})$", url).group(1)
        git(HUB, "archive", "--format=zip", "--prefix=rhino-mind-canvas-" + sha + "/", "-o", to, sha)
        if self.breaks:
            self.breaks(to)


hub = Hub()
remote = lambda: u.Remote(hub)


def snapshot(folder):
    out = {}
    for where, dirs, files in os.walk(folder):
        for f in files:
            p = os.path.join(where, f)
            if "__pycache__" not in p:
                out[os.path.relpath(p, folder)] = hashlib.sha1(open(p, "rb").read()).hexdigest()
    return out


SETTINGS = os.path.join(TMP, "rhino.json")


def rhino(*macros):
    """Open Rhino, type these, close it. What it printed."""
    p = subprocess.run([sys.executable, os.path.join(HERE, "fakesession.py"), SETTINGS] + list(macros), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, cwd=TMP, env=dict(os.environ))
    out = p.stdout.decode("utf-8", "replace").replace("\r", "")
    assert p.returncode == 0, out
    return out


def active():
    return json.load(open(os.path.join(HOME, "active.json")))


def root_of(version):
    return [os.path.join(HOME, "versions", n) for n in os.listdir(os.path.join(HOME, "versions")) if n.startswith(version + "-")][0]


# -- today: Rhino runs from the project folder, which is on another branch and holds unsaved work --------------------------
command("Wall", "def run():\n    print('WALL')\n")
first_main = release("0.1.0", branch="main")
git(WORK, "rm", "-q", "--cached", "version.json", "mindcanvas/updater.py")
shutil.move(os.path.join(WORK, "mindcanvas", "updater.py"), os.path.join(TMP, "updater.py"))
os.remove(os.path.join(WORK, "version.json"))
put(WORK, "mindcanvas/library.py", "")
command("Setup", SETUP.format("OLD"))
commit("main", "before updates")

FOLDER = os.path.join(TMP, "BAC", "Rhino Mind Canvas")
os.makedirs(os.path.dirname(FOLDER))
subprocess.check_call(["git", "clone", "-q", "-b", "main", HUB, FOLDER])
git(FOLDER, "switch", "-q", "-c", "stair-wip")
put(FOLDER, "mindcanvas/engine.py", "# unsaved stair work\n")                            # changed, not committed
put(FOLDER, "mindcanvas/stairs.py", "# a new file git doesn't know\n")
put(FOLDER, "library/assemblies/zz_user_assemblies.json", json.dumps({"My wall": {"kind": "wall"}, "Second": {"kind": "wall"}}))
git(FOLDER, "add", "mindcanvas/stairs.py")                                              # staged
rhino("@" + os.path.join(FOLDER, "tools", "install.py"))
out = rhino("MCSetup", "MCWall")
assert "SETUP OLD from " + FOLDER in out and "WALL" in out
before = snapshot(FOLDER)
assert u.branch_of(FOLDER)[0] == "stair-wip" and u.branch_of(FOLDER)[1] == git(FOLDER, "rev-parse", "HEAD").decode().strip()
git(FOLDER, "pack-refs", "--all")
assert u.branch_of(FOLDER)[1] == git(FOLDER, "rev-parse", "HEAD").decode().strip()
before = snapshot(FOLDER)

try:
    u.look("test", remote())
    assert False
except u.UpdateError as ex:
    assert "no test version" in str(ex)
try:
    u.look("main", remote())
    assert False
except u.UpdateError as ex:
    assert "before one-click updates" in str(ex)

# -- the first install, from the one file ----------------------------------------------------------------------------------
shutil.move(os.path.join(TMP, "updater.py"), os.path.join(WORK, "mindcanvas", "updater.py"))
put(WORK, "mindcanvas/library.py", open(os.path.join(ROOT, "mindcanvas", "library.py"), encoding="utf-8").read())
command("GetUpdates", "def run():\n    print('WINDOW')\n")
command("Library", "def run():\n    from mindcanvas import library\n    l = library.get()\n    print('LIB', sorted(l.assemblies()))\n"
                   "    l.save_assembly('Made in Rhino', {'kind': 'wall'}) if 'Made in Rhino' not in l.assemblies() else None\n")
put(WORK, "docs/captures/big.png", "x" * 1000)
put(WORK, "mindcanvas/updates_typed.py", "")
sha1 = release("0.2.0-test.1", "Updates\n- One click\n")

FIRST = os.path.join(TMP, "Downloads", "install_rhino_mind.py")
s = open(os.path.join(ROOT, "tools", "install_rhino_mind.py"), encoding="utf-8").read()
put(TMP, "Downloads/install_rhino_mind.py", s)
drive = os.path.join(TMP, "drive.py")                       # that file as Rhino runs it, with the scratch GitHub behind it
put(TMP, "drive.py", '''
import io, os, re, runpy, subprocess, sys, urllib.request
HUB = {hub!r}
class R(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): pass
def urlopen(req, timeout=0):
    url = req.full_url
    if os.environ.get("OFFLINE"):
        import urllib.error
        raise urllib.error.URLError(OSError("no network"))
    git = lambda *a: subprocess.check_output(["git", "-C", HUB] + list(a))
    if "info/refs" in url: return R(git("upload-pack", "--advertise-refs", HUB))
    m = re.match(r"https://raw[^/]+/[^/]+/[^/]+/([0-9a-f]+)/(.+)", url)
    if m: return R(git("show", m.group(1) + ":" + m.group(2)))
    sha = url.rsplit("/", 1)[1]
    return R(git("archive", "--format=zip", "--prefix=x/", sha))
urllib.request.urlopen = urlopen
runpy.run_path({first!r}, run_name="__main__")
'''.format(hub=HUB, first=FIRST))

os.environ["OFFLINE"] = "1"
settings = open(SETTINGS).read()
out = rhino("@" + drive)
assert "Nothing was installed" in out and not os.path.exists(HOME) and open(SETTINGS).read() == settings, out
del os.environ["OFFLINE"]
out = rhino("MCSetup", "@" + drive, "MCWall")               # Rhino already had the old copy loaded
assert "0.2.0-test.1 is installed. Close Rhino" in out and "WALL" in out, out
assert snapshot(FOLDER) == before, "the project folder changed"
st = active()
assert st["current"]["sha"] == sha1 and st["trial"] and st["previous"]["root"] == FOLDER and "stair-wip" in st["previous"]["label"]
assert not os.path.exists(os.path.join(root_of("0.2.0"), "docs")), "pictures belong out of the download"
assert os.listdir(os.path.join(HOME, "downloads")) == []

out = rhino("MCSetup", "MCWall", "MCLibrary", "MCGetUpdates")
assert "0.2.0-test.1 is running now" in out and "SETUP 0.2.0-test.1 from " + root_of("0.2.0") in out and "WINDOW" in out, out
assert "LIB ['My wall', 'Second']" in out, out
assert not active()["trial"] and "is running now" not in rhino("MCSetup")
aliases = json.load(open(SETTINGS))["aliases"]
assert all(os.path.join(HOME, "commands") in m for a, m in aliases.items() if "RunPythonScript" in m), aliases
assert aliases["WA"] == aliases["MCWall"] and "MCGetUpdates" in aliases["GU"]
assert "Made in Rhino" in open(os.path.join(HOME, "library", "assemblies", "zz_user_assemblies.json")).read()

# -- a newer version, from inside Rhino ----------------------------------------------------------------------------------------
NOW = os.path.join(TMP, "now.py")          # what the window does, in a Rhino that has the plugin loaded
put(TMP, "now.py", '''
import json, os, sys, time
sys.path.insert(0, {here!r})
os.environ["TEST_UPDATER_HUB"] = "1"
from mindcanvas import updater as u
import hubclient
s = u.Session(u.Remote(hubclient.Hub()))
def wait():
    t = time.time()
    while s.busy():
        s.tick()
        assert time.time() - t < 60
    print("STATE", json.dumps([s.state, s.headline(), s.detail(), s.changes(), (s.main_button() or [None])[0], (s.back_button() or [None])[0], s.running_label()]))
for step in os.environ["STEPS"].split():
    if step == "break": hubclient.Hub.broken = True
    elif step == "offline": hubclient.Hub.offline = True
    elif step in u.CHANNELS: s.set_channel(step); wait()
    else: getattr(s, step)(); wait()
'''.format(here=TMP))
put(TMP, "hubclient.py", '''
import subprocess, re
from mindcanvas import updater as u
HUB = {hub!r}
class Hub(u.Web):
    offline = broken = False
    def get(self, url, to=None, tell=None):
        if self.offline: return u.Web.get(self, "http://127.0.0.1:9/")
        git = lambda *a: subprocess.check_output(["git", "-C", HUB] + list(a))
        if "info/refs" in url: return git("upload-pack", "--advertise-refs", HUB)
        m = re.match(r"https://raw[^/]+/[^/]+/[^/]+/([0-9a-f]+)/(.+)", url)
        if m:
            try: return git("show", m.group(1) + ":" + m.group(2))
            except subprocess.CalledProcessError: raise u.NoAccess("GitHub answered 404")
        git("archive", "--format=zip", "--prefix=x/", "-o", to, url.rsplit("/", 1)[1])
        if self.broken:
            b = open(to, "rb").read(); open(to, "wb").write(b[:len(b) // 2])
'''.format(hub=HUB))


def session(steps, *then):
    os.environ["STEPS"] = steps
    out = rhino("MCSetup", "@" + NOW, *then)
    return [json.loads(x[6:]) for x in out.split("\n") if x.startswith("STATE ")], out


(a,), _ = session("look")
assert a[0] == "none" and a[1] == "You have the newest version" and a[3] == [["Updates", ["One click"]]] and a[4] == "Look again", a
assert a[5] == "Go back to your project folder (stair-wip)", a

sha2 = release("0.2.0-test.2", "Doors\n- Swing both ways\n\nUpdates\n- One click\n")
command("Door", "def run():\n    print('DOOR')\n")
sha2 = commit("test-version")
state = open(os.path.join(HOME, "active.json")).read()
(a, b), out = session("offline look")[0] + [None], None
assert a[0] == "failed" and "can't be reached" in a[2] and "0.2.0-test.1 and it works as before" in a[2] and a[4] == "Look again", a
(a, b), _ = session("look break install")
assert a[0] == "found" and a[1] == "Version 0.2.0-test.2 is ready" and a[3] == [["Doors", ["Swing both ways"]]] and a[4] == "Install 0.2.0-test.2", a
assert b[0] == "failed" and "damaged" in b[2] and b[4] == "Try again", b
assert open(os.path.join(HOME, "active.json")).read() == state and os.listdir(os.path.join(HOME, "downloads")) == []
(a, b), out = session("look install", "MCWall", "MCSetup", "MCDoor")
assert b[0] == "restart" and "Close Rhino" in b[2] and b[3] == [["Doors", ["Swing both ways"]]] and b[6] == "0.2.0-test.1", b
assert out.count("SETUP 0.2.0-test.1") == 2 and "MCDoor isn't part of the version that is running" in out, out       # until it is closed
out = rhino("MCDoor", "MCSetup")
assert "0.2.0-test.2 is running now" in out and "DOOR" in out and "SETUP 0.2.0-test.2" in out, out
assert u.waiting() is None

# the number wasn't raised: a new commit still counts
put(WORK, "mindcanvas/live.py", "# fixed\n")
sha3 = commit("test-version")
(a,), _ = session("look")
assert a[0] == "found" and a[3] == [["", ["Fixes and small improvements."]]], a
assert u.waiting() == "0.2.0-test.2"                         # the toolbar shows it

# -- downloads that must not get in -----------------------------------------------------------------------------------------------
state = open(os.path.join(HOME, "active.json")).read()


def refused(word, fn=None, **kw):
    hub.breaks = fn
    r = u.look("test", remote())
    try:
        u.install(r, remote(), **kw)
        assert False, "installed: " + word
    except u.UpdateError as ex:
        assert word in str(ex), ex
    finally:
        hub.breaks = None
    assert open(os.path.join(HOME, "active.json")).read() == state and not os.path.exists(os.path.join(HOME, "installing.lock"))
    assert "SETUP 0.2.0-test.2" in rhino("MCSetup")


def rezip(change):
    def fn(path):
        z = zipfile.ZipFile(path)
        items, comment = [(i.filename, z.read(i)) for i in z.infolist()], z.comment
        z.close()
        with zipfile.ZipFile(path, "w") as z:
            for name, b in change(items):
                z.writestr(name, b)
            z.comment = comment
    return fn


def other(path):
    with zipfile.ZipFile(path, "a") as z:
        z.comment = b"0" * 40


def flip(k):
    def fn(path):                                            # one wrong byte inside the largest file
        with zipfile.ZipFile(path) as z:
            i = max(z.infolist(), key=lambda i: i.compress_size)
        b = bytearray(open(path, "rb").read())
        b[i.header_offset + 30 + len(i.filename) + 40 + int(k * (i.compress_size - 80))] ^= 255
        open(path, "wb").write(bytes(b))
    return fn


refused("not the version", other)
refused("damaged", lambda p: open(p, "wb").write(b"<html>sign in to the hotel wifi</html>"))
for k in (0.0, 0.3, 0.6, 1.0):
    refused("", flip(k))
refused("doesn't belong", rezip(lambda items: items + [("x/../../evil.py", b"")]))
refused("is missing", rezip(lambda items: [i for i in items if not i[0].endswith("engine.py")]))
refused("can't be read", rezip(lambda items: [(n, b"def x(:\n" if n.endswith("live.py") else b) for n, b in items]))
refused("can't be read", rezip(lambda items: [(n, b"{" if n.endswith("core.json") else b) for n, b in items]))
real = os.rename


def full(*a):
    raise OSError(28, "No space left on device")


os.rename = full
try:
    refused("No space left")
finally:
    os.rename = real
open(os.path.join(HOME, "installing.lock"), "w").close()
try:
    u.install(u.look("test", remote()), remote())
    assert False
except u.UpdateError as ex:
    assert "Another Rhino" in str(ex)
os.utime(os.path.join(HOME, "installing.lock"), (1, 1))      # left by a crash
busy = [0]


def scanning(a, b):                                         # a virus scanner holds the folder for a moment
    busy[0] += 1
    if busy[0] < 4:
        raise PermissionError(13, "used by another process")
    return real(a, b)


os.rename = scanning
try:
    e3 = u.install(u.look("test", remote()), remote())
finally:
    os.rename = real
assert busy[0] >= 4 and active()["current"]["sha"] == sha3 and active()["previous"]["sha"] == sha2
rhino("MCSetup")

# -- a version that unpacks but can't start ---------------------------------------------------------------------------------------------
put(WORK, "mindcanvas/engine.py", "import something_rhino_does_not_have\n")
sha4 = release("0.2.0-test.3")
(a, b), _ = session("look install")
assert b[0] == "restart"
out = rhino("MCSetup", "MCWall")
assert "0.2.0-test.3 did not start" in out and "Switched back to 0.2.0-test.2" in out and "SETUP 0.2.0-test.2" in out and "WALL" in out, out
assert active()["current"]["sha"] == sha3 and "did not start" not in rhino("MCSetup") and u.waiting() is None
(a,), _ = session("look")
assert a[0] == "found" and "did not start on this computer last time" in a[2], a

# one command that can't load doesn't take the version down
put(WORK, "mindcanvas/engine.py", "")
command("Bad", "import nothing_like_this\ndef run(): pass\n")
sha5 = release("0.2.0-test.4", "Doors\n- Swing both ways\n\nUpdates\n- One click\n- Go back\n")
session("look install")
out = rhino("MCSetup")
assert "0.2.0-test.4 is running now" in out and "can't load in this version: bad" in out and "SETUP 0.2.0-test.4" in out, out

# -- going back, and forward again ----------------------------------------------------------------------------------------------------------
(a,), _ = session("back")
assert a[0] == "restart" and a[1].startswith("0.2.0-test.2 starts") and a[5] == "Go back to 0.2.0-test.4", a
assert "SETUP 0.2.0-test.2" in rhino("MCSetup") and active()["previous"]["sha"] == sha5
(a,), _ = session("back")
assert "SETUP 0.2.0-test.4" in rhino("MCSetup")

# all the way back to the project folder, which has no update window
st = active()
st["previous"] = u.describe(FOLDER)
u._save_state(st)
session("back")
out = rhino("MCWall", "MCSetup", "MCDoor", "?no", "MCGetUpdates")
assert "SETUP OLD from " + FOLDER in out and "MCDoor isn't part" in out and "? Rhino runs an older copy" in out, out
assert active()["current"]["root"] == FOLDER
out = rhino("MCSetup", "?yes", "MCGetUpdates", "MCGetUpdates")
assert out.count("0.2.0-test.4 is switched on. Close Rhino") == 2, out
assert "SETUP 0.2.0-test.4" in rhino("MCSetup") and snapshot(FOLDER) == before

# -- damaged files on the disk ------------------------------------------------------------------------------------------------------------------
open(os.path.join(HOME, "active.json"), "w").write("{\"curr")
assert "SETUP 0.2.0-test.4" in rhino("MCSetup") and u._state()["current"]["sha"] == sha5
for n in ("active.json", "active.json.bak"):
    open(os.path.join(HOME, n), "w").write("")
out = rhino("MCSetup")
assert "SETUP 0.2.0-test.4" in out and "was lost" in out, out
shutil.rmtree(root_of("0.2.0-test.4"))
st = active()
st["previous"] = u.describe(root_of("0.2.0-test.2"))
u._save_state(st)
out = rhino("MCSetup")
assert "are gone. Switched back to 0.2.0-test.2" in out and "SETUP 0.2.0-test.2" in out, out

# -- the main version, a private project, and the window's quiet side --------------------------------------------------------------------------------
sha6 = release("0.2.0", branch="main")
(a,), _ = session("main")
assert a[0] == "found" and "0.2.0 is ready" in a[1], a


class Private(u.Web):
    def get(self, url, to=None, tell=None):
        raise u.NoAccess("GitHub answered 404 for " + url)


r = u.look("main", u.Remote(Private(), u.Git(HUB)))           # the web is refused, git on this computer isn't
assert r.sha == sha6 and r.version == "0.2.0" and "Go back" in r.news
u.install(r, u.Remote(Private(), u.Git(HUB)))
assert "SETUP 0.2.0 from" in rhino("MCSetup") and active()["current"]["channel"] == "main"
none = u.Git(HUB)
none.exe = None
try:
    u.look("main", u.Remote(Private(), none))
    assert False
except u.NoAccess as ex:
    assert "Install git" in str(ex)
try:
    u.look("main", u.Remote(Private(), u.Git(os.path.join(TMP, "nowhere.git"))))
    assert False
except u.NoAccess as ex:
    assert "sign in to GitHub with git" in str(ex)

assert u.quiet_look(remote()) is None and u.options()["looked"] > time.time() - 60 and not u.due()
sha7 = release("0.2.1", branch="main")
assert u.quiet_look(remote()) == "0.2.1" == u.waiting()
hub.offline = True
assert u.quiet_look(remote()) is None and u.waiting() == "0.2.1"
hub.offline = False
u.set_options(auto=False)
assert u.options()["auto"] is False and u.options()["found"]["version"] == "0.2.1"

for i in range(4):                                            # old copies go, the ones in use stay
    release("0.3.{}".format(i), branch="main")
    u.install(u.look("main", remote()), remote())
left = os.listdir(os.path.join(HOME, "versions"))
assert len(left) == u.KEEP and any(n.startswith("0.3.3-") for n in left) and any(n.startswith("0.3.2-") for n in left), left
assert "SETUP 0.3.3" in rhino("MCSetup")
assert "Made in Rhino" in rhino("MCLibrary")                      # the user's own library came along all the way
assert json.load(open(os.path.join(FOLDER, "library", "assemblies", "zz_user_assemblies.json"))).keys() == {"My wall", "Second"}
assert snapshot(FOLDER) == before and git(FOLDER, "status", "--porcelain").decode().split("\n")[0].strip().startswith("M")

# -- out of a version whose update window can't open (0.2.0-test.1 to 9), then an update, back and forward ---------------------------------
os.remove(os.path.join(WORK, "mindcanvas", "updates_typed.py"))
stuck = release("0.4.0-test.8")
u.install(u.look("test", remote()), remote())
assert "SETUP 0.4.0-test.8" in rhino("MCSetup") and active()["previous"]["version"] == "0.3.3"
put(WORK, "mindcanvas/updates_typed.py", "")
sha10 = release("0.4.0-test.10", "Updates\n- One click\n")
sha11 = release("0.4.0-test.11", "Updates\n- One click\n- Checked in Rhino\n")
empty = 'COMMIT = ""'
assert s.count(empty) == 1
put(TMP, "Downloads/install_rhino_mind.py", open(FIRST, encoding="utf-8").read().replace(empty, 'COMMIT = "{}"'.format(sha10)))
out = rhino("MCSetup", "@" + drive)
assert "SETUP 0.4.0-test.8" in out and "0.4.0-test.10 is installed. Close Rhino" in out, out
assert active()["current"]["sha"] == sha10 and active()["previous"]["version"] == "0.3.3", "Go back must not lead to a version that can't be left"
(a, b), out = session("look install")
assert "SETUP 0.4.0-test.10" in out and a[1] == "Version 0.4.0-test.11 is ready" and a[3] == [["Updates", ["Checked in Rhino"]]] and b[0] == "restart", (a, b)
(a, b), out = session("look back")
assert "SETUP 0.4.0-test.11" in out and a[1] == "You have the newest version" and a[5] == "Go back to 0.4.0-test.10" and b[0] == "restart", (a, b)
(a, b), out = session("look install")
assert "SETUP 0.4.0-test.10" in out and a[4] == "Install 0.4.0-test.11" and b[0] == "restart", (a, b)
assert "SETUP 0.4.0-test.11" in rhino("MCSetup") and active()["previous"]["sha"] == sha10

job = u.Job(lambda tell: (tell("half"), time.sleep(0.1), 5)[2])
n = 0
while not job.poll():
    n += 1
assert n and job.result == 5 and job.note == "half"
job = u.Job(lambda tell: 1 / 0)
while not job.poll():
    pass
assert "unexpected" in job.error

shutil.rmtree(TMP, ignore_errors=True)
print("test_updater: OK")
