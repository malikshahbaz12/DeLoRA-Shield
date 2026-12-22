"""RESULTS sections of phase P3 (guarded by their pre-registrations, delora_lab.prereg).

P3-05 Stage 2 (``p3_05_stage2``) renders from ``runs/_stage2_heldout`` once the held-out runs were
scored, and the adaptive attacker (``p3_05_adaptive``) from ``runs/_adaptive`` once its runs were
collected, each against its frozen pre-registration; until then the section says it has not run.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from delora_lab import adaptive_eval, stage2_eval
from delora_lab.prereg import GuardedSection
from delora_lab.report_p2 import _sync

FIGURES = Path("docs/results/figures")


def guarded(runs: Path) -> list[GuardedSection]:
    out = []
    for mod in (stage2_eval, adaptive_eval):
        ms = [_sync(runs, n) for n in mod.manifests(runs)]
        if ms:
            render = partial(mod.section, runs, FIGURES)
            out.append(GuardedSection(mod.SECTION_ID, ms[0], mod.PREREG_ID, render))
    return out


def pending(ids: set[str]) -> list[str]:
    steps = {
        stage2_eval: "development runs through hand-over [P3-05](../process/handover/P3-05.md), "
        "then `make p3-05-stage2-fit` and `make p3-05-stage2-heldout`",
        adaptive_eval: "after the Stage 2 policy is fitted, the runs of hand-over "
        "[P3-05-adaptive](../process/handover/P3-05-adaptive.md), then "
        "`make p3-05-adaptive-collect`",
    }
    out: list[str] = []
    for mod, how in steps.items():
        if mod.SECTION_ID not in ids:
            link = f"[prereg](prereg/{mod.PREREG_ID}.md)"
            out += [f"## {mod.TITLE}", "", f"_Not run yet: {how} (pre-registered in {link})._", ""]
    return out
