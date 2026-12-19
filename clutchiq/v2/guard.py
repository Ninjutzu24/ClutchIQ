"""Number guard for LLM replies: every number in a reply must come from the data it was written from.

`unverified(reply, *sources)` lists the numbers of `reply` that appear in none of the sources (the
offline answer, the tool results the model saw, the question). A number matches when it is the same
value after rounding or truncation (41.666 -> 41.7 or 42), or the same value as a percentage
(0.42 <-> 42%). Signs are ignored (impact -3.5 = 3.5). Numbers glued to letters are names, not stats
(v1c, 5v5, 1st), and list markers at the start of a line ("1." / "2)") are not counted.
"""
from __future__ import annotations

import json
import re

_PCT = r"\s?%|\s(?:percent|per cent|procente?|la sut[ăa])"
NUM = re.compile(r"(?<![\w.,])[+\-−]?(\d+(?:[.,]\d+)?)(" + _PCT + r"|s|ms)?(?!\w)", re.I)
LIST_MARKER = re.compile(r"^(\s*)\d+[.)]\s", re.M)


def numbers(text: str) -> list:
    """Every number in `text`, as written (with its % or unit)."""
    text = LIST_MARKER.sub(r"\1", text or "")
    return [m.group(0).lstrip("+-−") for m in NUM.finditer(text)]


def _values(token: str) -> list:
    """(value, decimals) readings of a number token: '41,7' may be 41.7 or 4,17-style thousands (417)."""
    s = NUM.match(token).group(1)
    if "," in s:
        whole, frac = s.split(",")
        return [(float(f"{whole}.{frac}"), len(frac)), (float(whole + frac), 0)]
    return [(float(s), len(s.split(".")[1]) if "." in s else 0)]


def known(*sources) -> list:
    """All values a reply may use: the numbers in the sources, also read as fractions or percentages."""
    out = set()
    for src in sources:
        text = src if isinstance(src, str) else json.dumps(src, default=str)
        for token in numbers(text):
            for v, _ in _values(token):
                out.add(v)
                if 0 < v <= 1:
                    out.add(v * 100)
                elif 1 < v <= 100:
                    out.add(v / 100)
    return sorted(out)


def _matches(token: str, allowed: list) -> bool:
    for v, d in _values(token):
        tol = 1.0 if d == 0 else 10.0 ** -d + 1e-9
        if any(abs(v - a) < tol if d == 0 else abs(v - a) <= tol for a in allowed):
            return True
    return False


def unverified(reply: str, *sources) -> list:
    """The numbers of `reply` not found in any source (empty = the reply passes the guard)."""
    allowed = known(*sources)
    return list(dict.fromkeys(t for t in numbers(reply) if not _matches(t, allowed)))
