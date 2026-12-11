"""Make text taken from PDFs safe for spreadsheet files."""

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def clean_cell(value):
    """Drop the control characters that .xlsx files reject."""
    return ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value


def csv_cell(value):
    """Excel runs a CSV cell starting with = + - @ as a formula: quote it, but leave plain numbers alone."""
    value = clean_cell(value)
    if not isinstance(value, str) or not value.startswith(_FORMULA_START):
        return value
    try:
        float(value)
    except ValueError:
        return "'" + value
    return value
