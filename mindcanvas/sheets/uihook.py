"""The drawing set in the toolbar, search box and right-click menu (mindcanvas/uicommands.py, when the plugin has it),
and following the model from the start of a session. One call from the UI's start-up:

    from .sheets import uihook; uihook.start()
"""

COMMANDS = [
    ("Sheets", "SH", "MCSheets", "Make a set of sheets for this model, or add what is missing.", "layout plan elevation section title block set print"),
    ("Add a drawing", "AD", "MCAddDrawing", "Add a section, interior elevation, detail or schedule to the sheets.",
     "detail callout section interior elevation enlarge schedule"),
    ("Refresh drawings", "RS", "MCRefresh", "Bring the sheets in line with the model.", "update out of date redraw"),
    ("Edit a drawing", "ED", "MCEditDrawing", "Scale, title, number, tags and depth of one drawing.", "scale rename flip tags"),
    ("Mark", "MK", "MCMark", "Type the number of a door or the letter of a window.", "tag number letter schedule"),
    ("Check before printing", "PC", "MCPrintCheck", "Find what is wrong on the sheets.", "print pdf plot issue missing overlap"),
    ("Renumber sheets", "RN", "MCRenumber", "Number the sheets in the order of their tabs.", "sheet number order"),
]


def register():
    """Returns the number of commands added, 0 without the new UI."""
    try:
        from .. import uicommands
    except ImportError:
        return 0
    for name, key, command, about, words in COMMANDS:
        uicommands.register(uicommands.Command(name, key, command, about, words=words))
    return len(COMMANDS)


def start():
    register()
    from . import watch
    watch.enable()
