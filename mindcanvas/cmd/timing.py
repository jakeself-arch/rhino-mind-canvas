"""MCTiming: record how long tools, edits and rebuilds take. On starts a new log, Report prints the sums and where the
file is, Off stops. Off costs nothing."""

from .. import ask, timing
from . import ui

RI = ask


def run():
    go = RI.Custom.GetOption()
    go.SetCommandPrompt("Timing log is {}".format("on" if timing.is_on() else "off"))
    i_on, _, i_report = go.AddOption("On", label="Start a new log"), go.AddOption("Off", label="Stop"), go.AddOption("Report", label="Show the times")
    go.AcceptNothing(True)
    res = go.Get()
    if res == RI.GetResult.Nothing:
        i = i_report if timing.is_on() else i_on
    elif res == RI.GetResult.Option:
        i = go.OptionIndex()
    else:
        return ui.Result.Cancel
    if i == i_report:
        for line in timing.report():
            ui.say(line)
    elif i == i_on:
        timing.enable(True)
        ui.say("The timing log is on. Work for a minute, then run MCTiming and choose Report. It is saved in {}".format(timing.default_path()))
    else:
        timing.enable(False)
        ui.say("The timing log is off.")
    return ui.Result.Success
