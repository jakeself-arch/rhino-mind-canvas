"""One thing Rhino's Python can't spell: the .NET enum member called None.

    enums.none(forms.WindowStyle)       WindowStyle.None

`WindowStyle.None` is a syntax error, and getattr(WindowStyle, "None") raises AttributeError in Rhino 8 (pythonnet
leaves the name out). Parsing the name works.
"""


def none(enum):
    try:
        return getattr(enum, "None")
    except AttributeError:
        import System
        return System.Enum.Parse(enum, "None")
