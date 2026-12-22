"""RESULTS sections of phase P3 (guarded by their pre-registrations, delora_lab.prereg).

P3-05 Stage 2 (``p3_05_stage2``) renders from ``runs/_stage2_heldout`` once the held-out runs were
scored against the frozen pre-registration; until then the section says it has not run.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from delora_lab.prereg import GuardedSection
from delora_lab.report_p2 import _sync


def guarded(runs: Path) -> list[GuardedSection]:
    from delora_lab import stage2_eval

    ms = [_sync(runs, n) for n in stage2_eval.manifests(runs)]
    if not ms:
        return []
    render = partial(stage2_eval.section, runs, Path("docs/results/figures"))
    return [GuardedSection(stage2_eval.SECTION_ID, ms[0], stage2_eval.PREREG_ID, render)]


def pending(ids: set[str]) -> list[str]:
    from delora_lab import stage2_eval

    if stage2_eval.SECTION_ID in ids:
        return []
    return [
        f"## {stage2_eval.TITLE}",
        "",
        "_Not run yet: development runs through hand-over [P3-05](../process/handover/P3-05.md), "
        "then `make p3-05-stage2-fit` and `make p3-05-stage2-heldout` (pre-registered in "
        f"[prereg](prereg/{stage2_eval.PREREG_ID}.md))._",
        "",
    ]
