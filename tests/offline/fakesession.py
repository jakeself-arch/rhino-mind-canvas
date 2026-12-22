"""One run of Rhino for test_updater.py: python fakesession.py <settings.json> <macro or @file> ...

Rhino itself is the stand-in in fake/, with real memory for what the updater needs: command names (aliases) and keys are
kept in settings.json between runs, the command line is printed. A macro is what a typed name runs, so "MCSetup"
starts whatever script that name points to, in this process, as Rhino does. "@x.py" runs a Python file; "?answer" sets
what the next question gets."""
import json
import os
import re
import runpy
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "fake"), HERE]
if sys.path[2] == HERE:
    del sys.path[2]
import Rhino

settings = sys.argv[1]
data = {"aliases": {}, "keys": {}}
if os.path.exists(settings):
    data = json.load(open(settings))


class Aliases(object):
    def IsAlias(self, a): return a in data["aliases"]
    def GetMacro(self, a): return data["aliases"].get(a, "")
    def SetMacro(self, a, m): data["aliases"][a] = m
    def Add(self, a, m): data["aliases"][a] = m
    def Delete(self, a): data["aliases"].pop(a, None)


class Keys(object):
    def GetMacro(self, k): return data["keys"].get(str(k), "")
    def SetMacro(self, k, m): data["keys"][str(k)] = m


answer = [False]
OPTION = object()


class GetOption(object):
    def SetCommandPrompt(self, s): print("? " + s)
    def AddOption(self, s): return 1
    def AcceptNothing(self, on): pass
    def Get(self): return OPTION if answer[0] else None


class App(object):
    @staticmethod
    def WriteLine(s): print("> " + s)


Rhino.RhinoApp = App
Rhino.ApplicationSettings = types.SimpleNamespace(CommandAliasList=Aliases(), ShortcutKeySettings=Keys(),
                                                  ShortcutKey=types.SimpleNamespace(CtrlK="CtrlK"))
Rhino.Input = types.SimpleNamespace(Custom=types.SimpleNamespace(GetOption=GetOption), GetResult=types.SimpleNamespace(Option=OPTION))
Rhino.Commands = types.SimpleNamespace(Result=types.SimpleNamespace(Success="ok", Failure="failure"))

for what in sys.argv[2:]:
    if what.startswith("?"):
        answer[0] = what == "?yes"
    elif what.startswith("@"):
        runpy.run_path(what[1:], run_name="__main__")
    else:
        macro = data["aliases"].get(what)
        if macro is None:
            print("Unknown command: " + what)
            continue
        runpy.run_path(re.search(r'"(.+)"', macro).group(1), run_name="__main__")
json.dump(data, open(settings, "w"))
