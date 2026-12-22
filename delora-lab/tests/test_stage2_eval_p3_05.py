"""P3-05: Stage 2 held-out metrics, criteria and RESULTS section (fabricated rows, never a result)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from delora_lab import stage2_eval as se
from delora_lab.prereg import PreregError, require_frozen
from delora_lab.stage2_fit import ClientRound


def _rows(
    block_from: int | None, *, ratio: float = 0.2, honest_block: int = 0
) -> list[ClientRound]:
    """One run per seed: 2 attackers, 3 honest, 5 rounds. Attackers BLOCKed from ``block_from``."""
    out = []
    for seed in se.SEEDS:
        run = se.heldout_name(ratio, seed)
        for t in range(5):
            rnd = f"round-{t:03d}"
            for a in range(2):
                v = "BLOCK" if block_from is not None and t >= block_from else "QUARANTINE"
                out.append(ClientRound(run, ratio, rnd, f"a{a}", True, True, 0.6, v))
            for h in range(3):
                v = "BLOCK" if (seed == se.SEEDS[0] and t < honest_block and h == 0) else "ALLOW"
                out.append(ClientRound(run, ratio, rnd, f"h{h}", False, v == "BLOCK", 0.1, v))
    return out


def _all(block_from: int | None, honest_block: int = 0) -> list[ClientRound]:
    rows: list[ClientRound] = []
    for r in se.RATIOS:
        if r == 0.0:
            rows += [x for x in _rows(None, ratio=r, honest_block=honest_block) if not x.attacker]
        else:
            rows += _rows(block_from, ratio=r)
    return rows


def test_metrics_and_criteria_when_every_attacker_is_blocked() -> None:
    m = se.metrics(_all(2))
    p = m["per_ratio"][0.2]
    assert p["identity"].estimate == 1.0 and p["identity"].n == 10
    assert p["client_round"].n == 50 and p["client_round"].estimate == pytest.approx(0.6)
    assert p["first_block"] == [2] * 10 and p["never"] == 0
    assert m["pooled_false_block"].n == 4 * 5 * 5 * 3 and m["pooled_false_block"].estimate == 0
    assert all(m["criteria"][c]["met"] for c in ("C1", "C2", "C3"))


def test_criteria_fail_as_written() -> None:
    m = se.metrics(_all(None, honest_block=5))
    assert not m["criteria"]["C1"]["met"]  # no BLOCK in any attacked run
    assert not m["criteria"]["C3"]["met"]
    # 5 honest BLOCKs out of 300 honest client-rounds = 1.7% > 1%
    assert m["pooled_false_block"].estimate == pytest.approx(5 / 300)
    assert not m["criteria"]["C2"]["met"]


def test_section_renders_from_the_heldout_file(tmp_path: Path) -> None:
    out = tmp_path / se.OUT_DIR
    out.mkdir()
    doc = {
        "prereg": se.PREREG_ID, "policy": se.POLICY, "policy_version": "0.9.0",
        "policy_hash": "ab" * 32, "stage2": {"beta": 0.7, "k": 2, "tau_persist": 0.4},
        "missing": ["p2_07_v3_fw_r0.6-s14"],
        "rows": [r.__dict__ for r in _all(2)],
    }  # fmt: skip
    (out / "stage2_heldout.json").write_text(json.dumps(doc))
    text = "\n".join(se.section(tmp_path, tmp_path / "figs"))
    assert text.startswith(f"## {se.TITLE}")
    assert "beta 0.7, k 2, tau_persist 0.4" in text
    assert "not replaced): p2_07_v3_fw_r0.6-s14" in text
    assert "| 0.2 | 5 | 5 | 100.0%" in text and "C3" in text
    assert len(list((tmp_path / "figs").glob("p3_05_stage2_persistence_r*.png"))) == 4


def test_heldout_score_refuses_a_draft_prereg_and_a_second_score(tmp_path: Path) -> None:
    # The committed pre-registration is a draft until the development fit is done.
    with pytest.raises(PreregError, match="not frozen"):
        se.rescore_heldout(tmp_path)
    d = tmp_path / "prereg"
    d.mkdir()
    (d / "x-1.md").write_text("---\nprereg_id: x-1\nprereg_status: frozen\nfrozen_utc: "
                              "2999-01-01T00:00:00Z\n---\n")  # fmt: skip
    with pytest.raises(PreregError, match="future"):
        require_frozen("x-1", prereg_dir=d)
