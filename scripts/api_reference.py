"""The lists of docs/architecture/API_REFERENCE.md, from the API document and the role table.

    python scripts/api_reference.py --write     # part of `make openapi`
    python scripts/api_reference.py --check     # part of `make docs-check`: fails when out of date

Only the part between the two marker lines is written; the text around it is written by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from delora_api.auth import roles

REPO = Path(__file__).resolve().parents[1]
SPEC = REPO / "delora-api" / "openapi.json"
OUT = REPO / "docs" / "architecture" / "API_REFERENCE.md"
START, END = "<!-- generated: start -->", "<!-- generated: end -->"

GROUPS = {
    "experiments": "Runs",
    "rounds": "Rounds",
    "clients": "Clients",
    "projection": "Projection",
    "evaluation": "Ground truth and attacks",
    "audit": "Audit log",
    "results": "Results and gates",
    "policies": "Policies",
    "studio": "Studio",
    "lab": "Quick runs",
    "probes": "Behaviour probes",
    "live": "Live nodes",
    "chain": "Chain",
    "accounts": "Accounts",
    "system": "System",
    "operations": "Operation",
    "health": "Health",
}


def type_of(schema: dict[str, Any]) -> str:
    """A schema in a few words: ``list of ClientRow``, ``string or null``."""
    if "$ref" in schema:
        return f"[{(n := schema['$ref'].rsplit('/', 1)[-1])}](#type-{n.lower()})"
    if "anyOf" in schema:
        return " or ".join(dict.fromkeys(type_of(s) for s in schema["anyOf"]))
    if "enum" in schema:
        return " or ".join(f"`{v}`" for v in schema["enum"])
    if "const" in schema:
        return f"`{schema['const']}`"
    kind = schema.get("type", "any")
    if kind == "array":
        return f"list of {type_of(schema.get('items', {}))}"
    if kind == "object" and isinstance(schema.get("additionalProperties"), dict):
        return f"map to {type_of(schema['additionalProperties'])}"
    return str(kind)


def content(part: dict[str, Any]) -> str:
    """What a request or an answer carries: its type, or its media type for a file."""
    for media, value in part.get("content", {}).items():
        schema = value.get("schema", {})
        if media.endswith("json") and schema:
            return type_of(schema)
        return f"`{media}`"
    return ""


#: every route can answer with these; the text above the lists says so once
EVERYWHERE = {"400", "401", "403", "421", "429", "500", "503"}


def refusals(answers: dict[str, Any]) -> str:
    """The errors of one route: without what every route shares, unless it says more about it."""
    return " ".join(
        code
        for code, answer in answers.items()
        if code >= "400" and not (code in EVERYWHERE and "$ref" in answer)
    )


def role(operation: str) -> str:
    need = roles.ROUTES[operation]
    return need.label if isinstance(need, roles.Role) else need.capitalize()


def generate() -> str:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    rows: dict[str, list[str]] = defaultdict(list)
    for path, operations in spec["paths"].items():
        for method, op in operations.items():
            takes = [
                f"`{p['name']}`{'' if p.get('required') else '?'}"
                for p in op.get("parameters", [])
                if p["in"] == "query"
            ]
            if "requestBody" in op:
                takes.append(content(op["requestBody"]) or "a file")
            good = next((r for code, r in op["responses"].items() if code.startswith("2")), {})
            rows[op.get("tags", ["other"])[0]].append(
                f"| `{method.upper()} {path.removeprefix('/api/v1')}` | `{op['operationId']}` "
                f"| {role(op['operationId'])} | {', '.join(takes)} | {content(good)} |"
                f" {refusals(op['responses'])} |"
            )
    lines = [START, ""]
    for tag in [*GROUPS, *sorted(set(rows) - set(GROUPS))]:
        if tag not in rows:
            continue
        lines += [f"### {GROUPS.get(tag, tag.capitalize())}", ""]
        lines += ["| Request | Operation | Role | Takes | Answers with | Errors |"]
        lines += ["|---|---|---|---|---|---|", *rows[tag], ""]
    lines += ["## Types", ""]
    for name, schema in sorted(spec["components"]["schemas"].items()):
        need = set(schema.get("required", []))
        fields = [
            f"`{field}`{'' if field in need else '?'} {type_of(value)}"
            for field, value in schema.get("properties", {}).items()
        ]
        lines += [
            f'- <a id="type-{name.lower()}"></a>**{name}**: {"; ".join(fields) or type_of(schema)}'
        ]
    return "\n".join([*lines, "", END])


def main() -> int:
    ap = argparse.ArgumentParser(description="write or check docs/architecture/API_REFERENCE.md")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--write", action="store_true")
    how.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = OUT.read_text(encoding="utf-8")
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    new = before + generate() + after
    if a.write:
        OUT.write_text(new, encoding="utf-8")
    elif new != text:
        sys.stderr.write("docs/architecture/API_REFERENCE.md is out of date: run make openapi\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
