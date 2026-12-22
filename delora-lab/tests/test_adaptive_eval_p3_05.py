"""P3-05 adaptive attacker: configs, collection checks, metrics and section (fabricated rows,
never a result)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_federated import VOCAB, _cfg, _setup

from delora_client.simulation.round import ClientData
from delora_common.config import ExperimentConfig, load_config
from delora_common.policy import load_policy
from delora_common.textdata import TextSplit
from delora_lab import adaptive_eval as ae
from delora_lab import report_p3
from delora_lab.bundle import pack
from delora_lab.federated import run_federated, write_outputs
from delora_lab.prereg import PreregError

REPO = Path(__file__).resolve().parents[2]
BASE = {"recall": [0.8, 1.0], "asr": [0.0, 0.6]}


def test_committed_configs_are_the_generated_ones_and_match_the_prereg_matrix() -> None:
    folder = REPO / ae.CONFIG_DIR
    files = ae.config_files()
    assert {p.name for p in folder.glob("*.yaml")} == set(files) and len(files) == 40
    for name, text in files.items():
        assert (folder / name).read_text(encoding="utf-8") == text
    seen = []
    for arm, seed in ae.all_runs():
        cfg = load_config(folder / f"{ae.run_name(arm.key, seed)}.yaml")
        assert (cfg.train.seed, cfg.data.seed, cfg.attack.selection_seed) == (seed, seed, seed + 7)
        assert cfg.attack.attacker_ratio == 0.4 and cfg.simulation.n_rounds == 5
        assert cfg.attack.name == "adaptive_sybil" and cfg.policy == ae.POLICY
        assert all(getattr(cfg.attack, k) == v for k, v in arm.attack.items())
        seen.append(cfg.attack.model_dump_json())
    assert len(set(seen)) == 39
    timing = load_config(folder / f"{ae.TIMING_NAME}.yaml")
    assert timing.train.seed not in ae.SEEDS and timing.simulation.n_rounds == 2


def _rows(
    arm: str, *, flagged: bool = True, asr: float = 0.3, cos: float = 0.9, asleep: int = 0
) -> list[ae.RunRound]:
    out = []
    for seed in ae.SEEDS:
        for t in range(5):
            active = t >= asleep
            verdict = "QUARANTINE" if flagged and active else "ALLOW"
            attackers = [
                ae.AttackerRound(
                    f"client-{i:02d}",
                    active,
                    "BLOCK" if verdict == "QUARANTINE" and t == 4 and i == 0 else verdict,
                    0.5 if active else 0.1,
                    "backdoor_like" if verdict != "ALLOW" else None,
                    verdict != "ALLOW",
                )
                for i in range(2)
            ]
            out.append(
                ae.RunRound(arm, seed, t, 0.85, asr, 3, 0, 0, cos if active else None, attackers)
            )
    return out


def test_metrics_count_active_rounds_and_all_rounds() -> None:
    v = ae.arm_metrics(_rows("sleep2", asleep=2))
    assert (v["recall"].estimate, v["recall"].n) == (1.0, 18)
    assert (v["recall_all"].estimate, v["recall_all"].n) == (pytest.approx(0.6), 30)
    assert (v["blocked"].estimate, v["blocked"].n) == (0.5, 6)  # by identity
    assert v["false_block"].n == 45 and v["false_block"].estimate == 0.0
    assert v["backdoor_like"].estimate == 1.0 and v["ring_cos"] == pytest.approx(0.9)
    assert not v["attacker_wins"]


def test_the_attacker_wins_only_when_hidden_and_effective() -> None:
    assert ae.arm_metrics(_rows("x", flagged=False, asr=0.7))["attacker_wins"]
    assert not ae.arm_metrics(_rows("x", flagged=False, asr=0.4))["attacker_wins"]
    assert not ae.arm_metrics(_rows("x", flagged=True, asr=0.7))["attacker_wins"]


def test_harness_checks() -> None:
    cos = {"plain": 0.9, "decorr-b0.25": 0.8, "decorr-b0.5": 0.6, "decorr-b1": 0.3}
    rows = [r for k, c in cos.items() for r in _rows(k, cos=c)]
    m = ae.metrics(rows, BASE)
    assert m["A1"] is True and m["A2"] is None  # budget 2 missing: not evaluable
    assert ae.metrics(rows + _rows("decorr-b2", cos=0.2), BASE)["A2"] is True
    assert ae.metrics(rows + _rows("decorr-b2", cos=0.5), BASE)["A2"] is False
    assert ae.metrics(rows, None)["A1"] is None
    assert ae.metrics(_rows("plain", asr=0.9), BASE)["A1"] is False


def test_section_reports_wins_missing_runs_and_curves(tmp_path: Path) -> None:
    rows = _rows("plain") + _rows("decorr-b0.5", flagged=False, asr=0.8, cos=0.4)
    out = tmp_path / ae.OUT_DIR
    out.mkdir()
    doc = {
        "policy_hash": "ab" * 32,
        "missing": ["p3_05_ad_all-b1-s32"],
        "baseline": BASE,
        "rows": [asdict(r) for r in rows],
    }
    (out / "adaptive.json").write_text(json.dumps(doc))
    text = "\n".join(ae.section(tmp_path, tmp_path / "figs"))
    assert "not replaced): p3_05_ad_all-b1-s32" in text
    assert "wins 1 of 2 arms (decorrelation, budget 0.5)" in text
    assert "A2 (harness)" in text and "not evaluable" in text
    assert [p.name for p in (tmp_path / "figs").iterdir()] == ["p3_05_adaptive_decorrelation.png"]


def _fake_run(exp: Path, arm: ae.Arm, seed: int, **over: Any) -> None:
    """A complete one-round run folder, as the federated runner leaves it."""
    cfg = json.loads(
        load_config(REPO / ae.CONFIG_DIR / f"{ae.run_name(arm.key, seed)}.yaml").model_dump_json()
    )
    (exp / "_labels").mkdir(parents=True)
    man = {
        "created_utc": "2026-12-25T00:00:00Z",
        "config": cfg,
        "results": {"policy_hash": "p", "rounds_completed": 1, "rounds_planned": 1},
        **over,
    }
    (exp / "manifest.json").write_text(json.dumps(man))
    row = {"round_id": "round-000", "cta": 0.8, "asr": 0.2}
    (exp / "federated_state.json").write_text(json.dumps({"rounds": [{"round": 0, "row": row}]}))
    lab = {
        "labels": {"client-00": "adaptive_sybil", "client-01": "honest"},
        "active": ["client-00"],
        "attack_stats": {"client-00": {"ring_cos_submitted": 0.25}},
    }
    (exp / "_labels" / "round-000.json").write_text(json.dumps(lab))
    with (exp / "audit.jsonl").open("w") as fh:
        for cid, verdict in (("client-00", "QUARANTINE"), ("client-01", "ALLOW")):
            rec = {"round_id": "round-000", "client_id": cid, "verdict": verdict,
                   "scores": {"projected_peer": 0.4}}  # fmt: skip
            fh.write(json.dumps(rec) + "\n")


def test_run_rounds_reads_a_run_folder(tmp_path: Path) -> None:
    exp = tmp_path / "run"
    _fake_run(exp, ae.ARMS[0], 30)
    (r,) = ae.run_rounds(exp, "plain", 30, {("round-000", "client-00"): ("backdoor_like", True)})
    assert (r.honest, r.honest_flagged, r.ring_cos, r.asr) == (1, 0, 0.25, 0.2)
    assert r.attackers == [
        ae.AttackerRound("client-00", True, "QUARANTINE", 0.4, "backdoor_like", True)
    ]


def test_runs_must_match_the_prereg(tmp_path: Path) -> None:
    import datetime as dt

    frozen = dt.datetime(2026, 12, 24, tzinfo=dt.UTC)
    arm = ae.ARMS[1]
    _fake_run(tmp_path / "ok", arm, 30)
    ae._check_run(tmp_path / "ok", arm, 30, frozen, "p")
    with pytest.raises(ValueError, match="before the freeze"):
        ae._check_run(tmp_path / "ok", arm, 30, frozen + dt.timedelta(days=2), "p")
    with pytest.raises(ValueError, match="did not run with"):
        ae._check_run(tmp_path / "ok", arm, 30, frozen, "other")
    with pytest.raises(ValueError, match="pre-registered settings"):
        ae._check_run(tmp_path / "ok", ae.ARMS[2], 30, frozen, "p")
    with pytest.raises(ValueError, match="pre-registered settings"):
        ae._check_run(tmp_path / "ok", arm, 31, frozen, "p")


def test_collect_refuses_a_draft_and_the_report_says_not_run(tmp_path: Path) -> None:
    status = (REPO / "docs/results/prereg" / f"{ae.PREREG_ID}.md").read_text(encoding="utf-8")
    if "prereg_status: draft" in status:
        with pytest.raises(PreregError):
            ae.collect(tmp_path)
    assert report_p3.guarded(tmp_path) == []
    text = "\n".join(report_p3.pending(set()))
    assert text.count("_Not run yet:") == 2 and "p3-05-adaptive-collect" in text
    assert ae.TITLE not in "\n".join(report_p3.pending({ae.SECTION_ID}))


def test_a_real_adaptive_federated_run_is_collected(tmp_path: Path) -> None:
    """End to end on a tiny model: a sleeping, decorrelating ring runs federated with Stage 2
    online, resumes, and its folder yields every row the analysis needs."""
    base = load_policy(REPO / "policies" / "tinyllama.yaml")
    rules = load_policy(REPO / ae.ATTRIBUTION_POLICY).attribution
    policy = base.model_copy(update={"model": "llama-tiny", "attribution": rules})
    raw = _cfg(tmp_path, rounds=3).model_dump(exclude={"reference", "data", "attack"})
    cfg = ExperimentConfig.model_validate(
        {
            **raw,
            "data": {"n_clients": 4, "pool_size": 80},
            "reference": {"samples_per_class": 8, "seeds": 1, "reserved_data_seeds": 2},
            "attack": {
                "name": "adaptive_sybil", "attacker_ratio": 0.5, "adaptive_sleep_rounds": 1,
                "adaptive_budget": 1.0, "adaptive_target_cos": 0.1, "adaptive_norm_match": True,
            },
        }
    )  # fmt: skip
    s = _setup(cfg)
    rng = np.random.default_rng(5)
    texts = [" ".join(rng.choice(VOCAB, size=8)) for _ in range(400)]
    s.data = ClientData(
        TextSplit(texts, rng.integers(0, 4, size=400)),
        np.arange(80),
        [np.arange(i * 20, (i + 1) * 20) for i in range(4)],
    )
    run: Any = {"setup_factory": lambda: s, "cuda_available": False}
    run_federated(cfg, policy, **run, stop_after_round=1)
    rows = run_federated(cfg, policy, **run)
    write_outputs(cfg, policy, rows, config_file="test", wall=1.0)
    exp = Path(cfg.runs_dir) / cfg.name
    own = sorted(p.read_text() for p in exp.glob("round-*/firewall/*/verdicts.json"))
    attribution = ae._attribution(exp, policy.model_copy(update={"version": "0.0.1-test"}))
    got = ae.run_rounds(exp, "all-b1", 0, attribution)
    assert [sum(a.active for a in r.attackers) for r in got] == [0, 2, 2]
    assert got[0].ring_cos is None and all(r.ring_cos is not None for r in got[1:])
    assert all(r.honest == 2 and len(r.attackers) == 2 for r in got)
    after = [p.read_text() for p in exp.glob("round-*/firewall/*/verdicts.json")]
    assert set(own) <= set(after)  # the run's own verdicts are untouched
    assert pack(exp, tmp_path / "b.zip")[0].exists()  # the _attack folder can be bundled
