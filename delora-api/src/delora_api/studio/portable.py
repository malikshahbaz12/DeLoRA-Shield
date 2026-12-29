"""Scenario files (I-32): a scenario as schema-versioned YAML, and back.

Export writes every field of the scenario and of every node (defaults included), so a file says
exactly what will run and ``parse(dump(x))`` gives back ``x``. Import takes what ``yaml.safe_load`` takes (no
tags, no objects), then the same validation as the API: ``ScenarioIn`` for the settings and the
simulator's own ``Roster`` for the nodes and their limits. A file may name a part and repeat it
(anchors), but it is measured with every repetition written out, before anything is built from it:
a few lines could otherwise stand for gigabytes. Re-importing a file onto an existing
scenario first reports what would change (:func:`diff`).

Format (``schema_version: 1``)::

    schema_version: 1
    kind: delora-studio-scenario
    scenario: {name, description, mode, seed, rounds}
    nodes:
      - {node_id, designated_role, join_round, leave_round, profile: {...}}

``designated_role`` is the user's designation. It belongs to the scenario file and the studio
database; it never reaches the engine (scope lock 6).
"""

from __future__ import annotations

from typing import Any

import yaml
from pydantic import ValidationError

from delora_api.inputs import MAX_FILE_CHARS
from delora_api.problems import SAID_PROBLEMS, ProblemError, in_words, shown
from delora_api.studio import models as sm

SCHEMA_VERSION = 1
KIND = "delora-studio-scenario"
SETTINGS = ("name", "description", "mode", "seed", "rounds")
HEADER = (
    "# DeLoRA-Shield Studio scenario file. designated_role is the role you assigned; the\n"
    "# firewall never sees it. Import it in the Studio (Scenarios > Import).\n"
)


def to_document(scenario: sm.Scenario) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": KIND,
        "scenario": {k: getattr(scenario, k) for k in SETTINGS},
        "nodes": [n.model_dump(mode="json") for n in scenario.nodes],
    }


def dump(scenario: sm.Scenario) -> str:
    body = yaml.safe_dump(
        to_document(scenario), sort_keys=False, allow_unicode=True, default_flow_style=False
    )
    return HEADER + body


def _bad(msg: str, slug: str = "invalid-scenario-file") -> ProblemError:
    return ProblemError(422, slug, msg)


def _written_out(node: yaml.Node | None, most: int) -> bool:
    """Whether the content, with every repetition, is at most ``most`` signs long. One that holds
    itself has no end, so it is not."""
    todo: list[Any] = [node] if node is not None else []
    long = 0
    while todo:
        part = todo.pop()
        long += 1
        if isinstance(part, yaml.ScalarNode):
            long += len(part.value)
        elif isinstance(part, yaml.SequenceNode):
            todo += part.value
        elif isinstance(part, yaml.MappingNode):
            todo += [n for pair in part.value for n in pair]
        if long + len(todo) > most:
            return False
    return True


def _load(text: str) -> Any:
    loader = None
    try:
        loader = yaml.SafeLoader(text)
        root = loader.get_single_node()
        if not _written_out(root, MAX_FILE_CHARS):
            raise _bad(
                f"the file repeats itself: written out it holds more than {MAX_FILE_CHARS} signs"
            )
        return None if root is None else loader.construct_document(root)
    except ProblemError:
        raise
    except Exception as exc:  # the library passes on whatever a strange value causes in Python
        raise _bad(f"not valid YAML: {shown(' '.join(str(exc).split()), 300)}") from None
    finally:
        if loader is not None:
            loader.dispose()


def _some(words: list[str]) -> str:
    more = len(words) - SAID_PROBLEMS
    return "; ".join(words[:SAID_PROBLEMS]) + (f"; and {more} more" if more > 0 else "")


def parse(text: str) -> tuple[sm.ScenarioIn, list[dict[str, Any]]]:
    """Validated settings and nodes from a scenario file; 422 with every problem otherwise."""
    doc = _load(text)
    if not isinstance(doc, dict):
        raise _bad("a scenario file is a mapping with schema_version, kind, scenario and nodes")
    version = doc.get("schema_version")
    if version != SCHEMA_VERSION:
        raise _bad(
            f"schema_version {shown(version)} is not supported (this API reads {SCHEMA_VERSION})",
            "unsupported-schema-version",
        )
    if doc.get("kind") != KIND:
        raise _bad(f"kind must be {KIND!r}, got {shown(doc.get('kind'))}")
    extra = sorted(shown(k) for k in set(doc) - {"schema_version", "kind", "scenario", "nodes"})
    if extra:
        raise _bad(f"unknown top-level keys: {_some(extra)}")
    try:
        settings = sm.ScenarioIn.model_validate(doc.get("scenario") or {})
    except ValidationError as exc:
        raise _bad(in_words(exc.errors(), "scenario.", "scenario")) from None
    raw_nodes = doc.get("nodes") or []
    if not isinstance(raw_nodes, list):
        raise _bad("nodes must be a list")
    most = sm.max_nodes(settings.mode)
    if len(raw_nodes) > most:
        raise ProblemError(
            422,
            "limit-exceeded",
            f"{settings.mode} scenarios hold at most {most} nodes ({len(raw_nodes)})",
        )
    nodes: list[dict[str, Any]] = []
    problems: list[str] = []
    for i, raw in enumerate(raw_nodes):
        try:
            nodes.append(sm.RosterNodeIn.model_validate(raw).model_dump(mode="json"))
        except ValidationError as exc:
            problems.append(in_words(exc.errors(), f"nodes[{i}].", f"nodes[{i}]"))
    if problems:
        raise _bad(_some(problems))
    return settings, nodes


def _flat(d: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(d, dict):
        out: dict[str, Any] = {}
        for k, v in d.items():
            out.update(_flat(v, f"{prefix}{k}."))
        return out
    return {prefix[:-1]: d}


def _scalar(v: Any) -> str | int | None:
    return v if v is None or isinstance(v, (str, int)) else str(v)


def diff(
    current: sm.Scenario | None, settings: sm.ScenarioIn, nodes: list[dict[str, Any]]
) -> sm.ScenarioDiff:
    """What importing ``settings`` and ``nodes`` would change in ``current`` (None: a new
    scenario, so every node is added)."""
    changes = [
        sm.FieldChange(
            field=k, before=_scalar(getattr(current, k)), after=_scalar(getattr(settings, k))
        )
        for k in SETTINGS
        if current is not None and getattr(current, k) != getattr(settings, k)
    ]
    old = {n.node_id: n.model_dump(mode="json") for n in current.nodes} if current else {}
    new = {n["node_id"]: n for n in nodes}
    changed = []
    for nid in old.keys() & new.keys():
        a, b = _flat(old[nid]), _flat(new[nid])
        fields = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
        if fields:
            changed.append(sm.NodeChange(node_id=nid, fields=fields))
    return sm.ScenarioDiff(
        settings=changes,
        added=[nid for nid in new if nid not in old],
        removed=[nid for nid in old if nid not in new],
        changed=sorted(changed, key=lambda c: c.node_id),
        unchanged=len(old.keys() & new.keys()) - len(changed),
    )
