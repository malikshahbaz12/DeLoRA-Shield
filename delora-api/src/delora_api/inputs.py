"""What a value from outside may be (docs/refinement/QUALITY_PLAN.md, Q-3).

One file, so that all limits can be read together. They are part of the API's description, and
``tests/test_inputs.py`` fails for an input without one. Numbers end where both databases do. A
text holds no control character: PostgreSQL cannot store a NUL, and a name that people read must
not hide a line break or turn the direction of the text around it.

The limits hold for what comes in. What was stored before is still read as it is.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Annotated, Any

from pydantic import AfterValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

from delora_api.problems import PLAIN, shown

#: the largest number an integer column holds, in SQLite's and in PostgreSQL's tables
MOST = 2**31 - 1
#: no request needs more: a scenario file of the longest kind is a quarter of it. The update of a
#: node has a limit of its own, LIVE_MAX_UPDATE_BYTES
MAX_BODY_BYTES = 1024 * 1024
#: a scenario file, and also what it says when everything it repeats is written out
MAX_FILE_CHARS = 256_000
#: training examples behind one update, as its node says
MAX_SAMPLES = 1_000_000_000
MAX_LEVELS = 32
NAME_CHARS = 120

RowNumber = Annotated[int, Field(ge=0, le=MOST)]
CaseNumber = Annotated[int, Field(ge=1, le=MOST)]
#: how many of the newest entries of a list
Newest = Annotated[int, Field(ge=1, le=1000, description="Only so many, the newest first.")]
#: ids that the API makes itself, and other short words
ShortText = Annotated[str, Field(max_length=64, pattern=PLAIN)]
#: runs, rounds and clients are folders and files, whose names end at 255. One that no file can
#: have is looked up like any other and not found
FileName = Annotated[str, Field(max_length=255)]
#: the same where the database is asked for it
StoredName = Annotated[str, Field(max_length=255, pattern=PLAIN)]
#: the way to a file below a run's folder: a round, a folder and a name
FilePath = Annotated[str, Field(max_length=600, pattern=PLAIN)]

# ---------------------------------------------------------------- what people type

#: line breaks and other control characters, the signs that change the reading direction, and half
#: characters, which no database and no answer can hold. The marks that Arabic and
#: Urdu keyboards write (U+200E, U+200F, U+061C) only place a sign: they stay
_REST = r"\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]"
_HIDDEN = re.compile(r"[\x00-\x1f" + _REST)
_HIDDEN_IN_LINES = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f" + _REST)


def _refuse_hidden(text: str, hidden: re.Pattern[str]) -> str:
    found = hidden.search(text)
    if found:
        raise PydanticCustomError(
            "hidden_character",
            "the character {code} at place {place} cannot be seen; write it without",
            {"code": f"U+{ord(found[0]):04X}", "place": found.start() + 1},
        )
    return text


def _plain_name(name: str) -> str:
    _refuse_hidden(name, _HIDDEN)
    if not any(unicodedata.category(c)[0] in "LNPS" for c in name):
        raise PydanticCustomError("empty_name", "write a name that can be seen")
    return name


#: a name in any script, on one line, without blanks around it
PlainName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_CHARS),
    AfterValidator(_plain_name),
]
#: a text that may have several lines
PlainText = Annotated[str, AfterValidator(lambda v: _refuse_hidden(v, _HIDDEN_IN_LINES))]


def tidy(name: str) -> str:
    """An old name as it would be written today: without what cannot be seen."""
    return _HIDDEN.sub(lambda m: " " if m[0].isspace() else "", name).strip()


def tidy_lines(text: str) -> str:
    return _HIDDEN_IN_LINES.sub("", text)


# ---------------------------------------------------------------- the parameters of an attack

#: The simulator takes any number; for a session these are the most that mean something. The
#: capabilities hand them to the console, whose form keeps to them.
ATTACK_LIMITS: dict[str, int] = {
    "trigger": 64,  # characters
    "target_label": 3,  # AG News has four classes
    "local_epochs": 20,
    "local_batch_size": 256,
    "noise_sigma": 100,
    "flip_scale": 1000,
    "adaptive_budget": 10,
    "adaptive_attack_every": 20,
    "adaptive_sleep_rounds": 20,
}
MAX_ATTACK_PARAMS = 20


def _as_number(value: Any) -> float:
    try:
        return float(value)
    except OverflowError:
        return math.inf
    except ValueError:
        return math.nan  # no number at all: the simulator's own check says so


def check_attack_params(params: dict[str, Any]) -> dict[str, Any]:
    def wrong(name: str, what: str) -> PydanticCustomError:
        return PydanticCustomError(
            "attack_param", "{name} {what}", {"name": shown(name, 64), "what": what}
        )

    if len(params) > MAX_ATTACK_PARAMS:
        raise wrong("an attack", f"has at most {MAX_ATTACK_PARAMS} parameters")
    longest = ATTACK_LIMITS["trigger"]
    for name, value in params.items():
        if isinstance(value, dict | list):
            raise wrong(name, "is one word or one number")
        if isinstance(value, str):
            if len(value) > longest:
                raise wrong(name, f"has at most {longest} characters")
            if hidden := _HIDDEN.search(value):
                raise wrong(name, f"holds U+{ord(hidden[0]):04X}, which cannot be seen")
        if name in ATTACK_LIMITS and name != "trigger" and value is not None:
            most = ATTACK_LIMITS[name]
            if _as_number(value) > most:
                raise wrong(name, f"is at most {most}")
    return params


def with_limits(param: dict[str, Any]) -> dict[str, Any]:
    """The JSON schema of an attack's parameter, with the limit that holds here."""
    most = ATTACK_LIMITS.get(param["name"])
    if most is None:
        return param
    return {**param, "maxLength" if param["name"] == "trigger" else "maximum": most}


# ---------------------------------------------------------------- free-form values


def free_form(value: Any) -> Any:
    """What is stored as it was sent must be readable again: JSON knows no NaN and no half of a
    character, and an answer that is nested too deeply cannot be written."""
    todo = [(value, 0)]
    while todo:
        v, level = todo.pop()
        if level > MAX_LEVELS:
            raise PydanticCustomError(
                "too_deep", "nested more than {most} levels deep", {"most": MAX_LEVELS}
            )
        if isinstance(v, dict):
            todo += [(x, level + 1) for pair in v.items() for x in pair]
        elif isinstance(v, list):
            todo += [(x, level + 1) for x in v]
        elif isinstance(v, float) and not math.isfinite(v):
            raise PydanticCustomError("no_number", "holds a number that is not finite")
        elif isinstance(v, str) and any("\ud800" <= c <= "\udfff" for c in v):
            raise PydanticCustomError("half_character", "holds half of a character")
    return value
