"""List everything the project exposes, and fail when something listed before is gone.

    python scripts/surface.py                 # compare the code with tests/baseline/surface.json
    python scripts/surface.py --write         # add new items to the baseline (never drops one)

The refinement only adds (rule R2): no console route, endpoint, event field, CLI option, make
target or config key is removed or renamed. The baseline is the list taken at the start of the
refinement plus whatever was added since; ``--write`` refuses while something is missing.

Everything is read from the source (AST, OpenAPI document, pydantic models), so nothing is started.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BASELINE = REPO / "tests" / "baseline" / "surface.json"
Surface = dict[str, list[str]]


def endpoints() -> list[str]:
    doc = json.loads((REPO / "delora-api" / "openapi.json").read_text(encoding="utf-8"))
    return [
        f"{method.upper()} {path} ({op['operationId']})"
        for path, ops in doc["paths"].items()
        for method, op in ops.items()
    ]


def events() -> list[str]:
    from delora_api.events.payloads import PAYLOADS

    return [f"{name}.{field}" for name, model in PAYLOADS.items() for field in model.model_fields]


def make_targets() -> list[str]:
    text = (REPO / "Makefile").read_text(encoding="utf-8")
    return re.findall(r"^([a-zA-Z0-9][\w-]*):.*?##", text, flags=re.M)


def _cli_name(path: Path) -> str:
    rel = path.relative_to(REPO)
    if "src" not in rel.parts:
        return rel.as_posix()
    parts = rel.with_suffix("").parts[rel.parts.index("src") + 1 :]
    return ".".join(p for p in parts if p != "__main__")


def cli_commands() -> list[str]:
    """Each module with an argument parser, its subcommands and its options."""
    out = []
    files = [*REPO.glob("delora-*/src/**/*.py"), *(REPO / "scripts").rglob("*.py")]
    for path in files:
        text = path.read_text(encoding="utf-8")
        if "ArgumentParser(" not in text:
            continue
        name = _cli_name(path)
        out.append(name)
        for node in ast.walk(ast.parse(text)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            flags = [
                a.value
                for a in node.args
                if isinstance(a, ast.Constant) and isinstance(a.value, str)
            ]
            if node.func.attr == "add_parser":
                out += [f"{name} {f}" for f in flags]
            elif node.func.attr == "add_argument":
                owner = node.func.value.id if isinstance(node.func.value, ast.Name) else "?"
                out += [f"{name} [{owner}] {f}" for f in flags]
    # `python -m delora_api` reads its few words itself, without argparse
    main = REPO / "delora-api" / "src" / "delora_api" / "__main__.py"
    for node in ast.walk(ast.parse(main.read_text(encoding="utf-8"))):
        if isinstance(node, ast.MatchValue) and isinstance(node.value, ast.Constant):
            out.append(f"delora_api db {node.value.value}")
        elif isinstance(node, ast.Compare) and isinstance(node.comparators[0], ast.List):
            words = [e.value for e in node.comparators[0].elts if isinstance(e, ast.Constant)]
            out += [f"delora_api {w}" for w in words]
    out += [p.relative_to(REPO).as_posix() for p in (REPO / "scripts").rglob("*.sh")]
    return out


def config_keys() -> list[str]:
    """Experiment and policy keys, and the environment variables of the API and worker."""
    from delora_api.settings import Settings
    from delora_common.config_reference import SECTIONS

    out = [f"{section}: {key}" for section, model in SECTIONS for key in model.model_fields]
    prefix = Settings.model_config.get("env_prefix", "")
    for name, field in Settings.model_fields.items():
        alias = field.validation_alias
        names = [str(c) for c in alias.choices] if hasattr(alias, "choices") else [prefix + name]
        out += [f"env: {n}" for n in names]
    dash = REPO / "delora-dashboard" / "src"
    for path in [*dash.rglob("*.ts"), *dash.rglob("*.tsx")]:
        out += [
            f"env: {v}"
            for v in re.findall(r"import\.meta\.env\.(VITE_\w+)", path.read_text(encoding="utf-8"))
        ]
    return out


def console_routes() -> list[str]:
    text = (REPO / "delora-dashboard" / "src" / "app" / "routes.ts").read_text(encoding="utf-8")
    return re.findall(r'path: "([^"]+)"', text)


def shortcuts() -> list[str]:
    path = REPO / "delora-dashboard" / "src" / "app" / "shortcuts.ts"
    rows = re.findall(r"keys: \[([^\]]*(?:\"\]\")?[^\]]*)\],\s*label", path.read_text("utf-8"))
    return [" ".join(re.findall(r'"([^"]+)"', row)) for row in rows]


def npm_scripts() -> list[str]:
    doc = json.loads((REPO / "delora-dashboard" / "package.json").read_text(encoding="utf-8"))
    return list(doc["scripts"])


def policy_versions() -> list[str]:
    import yaml

    return [
        f"{p.name}: {yaml.safe_load(p.read_text(encoding='utf-8'))['version']}"
        for p in (REPO / "policies").glob("*.yaml")
    ]


def surface() -> Surface:
    found = {
        "console_routes": console_routes(),
        "keyboard_shortcuts": shortcuts(),
        "endpoints": endpoints(),
        "event_fields": events(),
        "cli": cli_commands(),
        "make_targets": make_targets(),
        "npm_scripts": npm_scripts(),
        "config_keys": config_keys(),
        "policies": policy_versions(),
    }
    return {kind: sorted(set(items)) for kind, items in found.items()}


def removed(before: Surface, now: Surface) -> list[str]:
    return [
        f"{kind}: {item}"
        for kind, items in before.items()
        for item in items
        if item not in set(now.get(kind, []))
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check the project's public surface.")
    ap.add_argument("--write", action="store_true", help="add new items to the baseline")
    args = ap.parse_args(argv)
    now = surface()
    before: Surface = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    gone = removed(before, now)
    for item in gone:
        print(f"REMOVED {item}")
    if gone:
        return 1
    added = removed(now, before)
    if args.write:
        BASELINE.write_text(json.dumps(now, indent=1) + "\n", encoding="utf-8")
    print({kind: len(items) for kind, items in now.items()}, f"{len(added)} new")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
