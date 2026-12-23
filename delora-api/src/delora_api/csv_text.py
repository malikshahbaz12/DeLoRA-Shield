"""One way to write a table as CSV: UTF-8, quoted where needed, and safe to open."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence

Cell = str | int | float | None

#: A spreadsheet reads a cell that starts like this as a formula and may run it. Names in a file
#: come from the nodes, so such text gets an apostrophe in front, which the program shows as text.
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _safe(value: Cell) -> Cell:
    return f"'{value}" if isinstance(value, str) and value.startswith(_FORMULA) else value


def to_csv(header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> str:
    """Numbers keep their full precision; None is an empty cell."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows([_safe(v) for v in row] for row in rows)
    return buf.getvalue()
