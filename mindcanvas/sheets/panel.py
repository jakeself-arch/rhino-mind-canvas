"""The drawing set in the new UI: its commands in the search box and right-click menu (mindcanvas/uicommands.py), and
the notes on sheets that are out of date from the start of a session.

mindcanvas/shell.py calls register() when "mindcanvas.sheets" is in the list of its add_modules().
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
    from . import watch
    watch.enable()
    try:
        from .. import uicommands
    except ImportError:
        return 0
    for name, key, command, about, words in COMMANDS:
        uicommands.register(uicommands.Command(name, key, command, about, words=words))
    return len(COMMANDS)
