"""Generate the parameter tables of docs/config/CONFIG_REFERENCE.md from the pydantic models.

    python -m delora_common.config_reference --write

The generated block sits between BEGIN/END markers; a test fails when it drifts.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from delora_common.config import (
    AttackSettings,
    DataSettings,
    ExperimentConfig,
    GlobalModelSettings,
    LoraSettings,
    ReferenceSettings,
    SimulationSettings,
    SweepSettings,
    TrainSettings,
)
from delora_common.policy import (
    AttributionPolicy,
    FirewallPolicy,
    Stage0Policy,
    Stage1Policy,
    Stage2Policy,
)

BEGIN = "<!-- BEGIN GENERATED: config_reference -->"
END = "<!-- END GENERATED: config_reference -->"

SECTIONS: list[tuple[str, type[BaseModel]]] = [
    ("Experiment (top level)", ExperimentConfig),
    ("lora", LoraSettings),
    ("train", TrainSettings),
    ("global_model", GlobalModelSettings),
    ("data", DataSettings),
    ("reference", ReferenceSettings),
    ("attack", AttackSettings),
    ("simulation", SimulationSettings),
    ("sweep", SweepSettings),
    ("Policy (top level)", FirewallPolicy),
    ("policy.stage0", Stage0Policy),
    ("policy.stage1", Stage1Policy),
    ("policy.attribution", AttributionPolicy),
    ("policy.stage2", Stage2Policy),
]


def _default(field: Any) -> str:
    if field.default is not PydanticUndefined:
        return f"`{field.default!r}`"
    if field.default_factory is not None:
        try:
            val = field.default_factory()
        except TypeError:
            return "(nested)"
        return "(nested)" if isinstance(val, BaseModel) else f"`{val!r}`"
    return "**required**"


def _constraints(field: Any) -> str:
    parts = []
    for m in field.metadata:
        for attr, sym in (
            ("gt", ">"),
            ("ge", ">="),
            ("lt", "<"),
            ("le", "<="),
            ("min_length", "len>="),
        ):
            v = getattr(m, attr, None)
            if v is not None:
                parts.append(f"{sym} {v}")
        pat = getattr(m, "pattern", None)
        if pat:
            parts.append(f"pattern `{pat}`")
    ann = str(field.annotation)
    if "Literal" in ann:
        parts.append(ann.replace("typing.", "").replace("Literal", "one of "))
    return ", ".join(parts).replace("|", "\\|")


def render_reference() -> str:
    """Markdown tables for every config/policy model."""
    lines = [BEGIN, ""]
    for title, model in SECTIONS:
        lines += [
            f"### {title}",
            "",
            "| Key | Default | Allowed | Description |",
            "|---|---|---|---|",
        ]
        for name, field in model.model_fields.items():
            desc = (field.description or "").replace("|", "\\|")
            lines.append(f"| `{name}` | {_default(field)} | {_constraints(field)} | {desc} |")
        lines.append("")
    lines.append(END)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="update the doc in place")
    ap.add_argument("--doc", default="docs/config/CONFIG_REFERENCE.md")
    args = ap.parse_args(argv)
    block = render_reference()
    if not args.write:
        print(block)
        return
    doc = Path(args.doc)
    text = doc.read_text(encoding="utf-8")
    start, end = text.index(BEGIN), text.index(END) + len(END)
    doc.write_text(text[:start] + block + text[end:], encoding="utf-8")


if __name__ == "__main__":
    main()
