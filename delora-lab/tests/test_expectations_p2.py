"""Rules that mark the P2-08 and P2-10 expectations (fabricated rows; no result is asserted)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from delora_lab.expectations import SCORES, judge_ablation, judge_baselines, table
from delora_lab.trust import round_weights


def _row(arm: str, attack: str, ratio: float, att: int, hon: int) -> dict[str, Any]:
    return {
        "arm": arm,
        "attack": attack,
        "ratio": ratio,
        "n_clients": 20,
        "n_attackers": round(20 * ratio),
        "excluded_attackers": att,
        "excluded_honest": hon,
    }


def _rows(**change: tuple[int, int]) -> list[dict[str, Any]]:
    """Three seeds per cell in which every expectation holds, unless a cell is changed."""
    cells = {
        "krum_backdoor_20": (2, 6),
        "krum_backdoor_60": (8, 0),
        "foolsgold_backdoor_20": (0, 0),
        "foolsgold_noise_20": (0, 0),
        "fltrust_backdoor_20": (2, 8),
        "fltrust_noise_60": (6, 4),
        **change,
    }
    return [
        _row(arm, attack, int(pct) / 100, *drop)
        for key, drop in cells.items()
        for arm, attack, pct in [key.split("_")]
        for _ in range(3)
    ]


def _trust(top: float, **weights: tuple[float, float]) -> dict[str, Any]:
    """Trust scores 0 and ``top``; FoolsGold weight (attacker, honest client) per attack and ratio."""
    cells = {"backdoor_20": (0.5, 0.9), "backdoor_60": (0.2, 1.0), "noise_20": (1.0, 0.9)}
    cells |= weights
    return {
        "rounds": [
            {
                "attack": attack,
                "ratio": int(pct) / 100,
                "attackers": ["client-00"],
                "trust": {"client-00": 0.0, "client-01": top},
                "foolsgold": {"client-00": att, "client-01": hon},
            }
            for key, (att, hon) in cells.items()
            for attack, pct in [key.split("_")]
        ]
    }


def _held(marks: list[Any]) -> list[bool | None]:
    return [m.held for m in marks]


def test_all_expectations_hold_on_matching_rows() -> None:
    marks = judge_baselines(_rows(), _trust(0.04))
    assert _held(marks) == [True] * 7


@pytest.mark.parametrize(
    ("change", "failing"),
    [
        ({"krum_backdoor_20": (4, 3)}, 0),  # drops 7, not 8
        ({"krum_backdoor_60": (12, 0)}, 1),  # every attacker gone
        ({"krum_backdoor_20": (4, 0)}, 2),
        ({"fltrust_backdoor_20": (0, 16)}, 6),  # related to the attack, in the wrong direction
    ],
)
def test_each_part_can_fail(change: dict[str, tuple[int, int]], failing: int) -> None:
    assert judge_baselines(_rows(**change), _trust(0.04))[failing].held is False


def test_foolsgold_is_judged_on_weights_at_every_ratio() -> None:
    equal = judge_baselines(_rows(), _trust(0.04, backdoor_20=(1.0, 1.0)))
    assert equal[3].held is False  # equal weights at one ratio are not "more"
    assert "0.2: 1.000 against 1.000" in equal[3].evidence
    assert judge_baselines(_rows(), _trust(0.04, noise_20=(0.1, 0.9)))[4].held is False


def test_weights_and_scores_are_needed() -> None:
    assert [judge_baselines(_rows(), None)[i].held for i in (3, 4, 5)] == [None] * 3
    assert judge_baselines(_rows(), _trust(0.4))[5].held is False
    text = "\n".join(table(judge_baselines(_rows(), None)))
    assert "not judged" in text and "make p2-08-trust" in text


def test_no_rows_never_counts_as_held() -> None:
    assert not any(judge_baselines([], None)[i].held for i in (0, 1, 2, 3, 4, 6))


def test_recomputed_foolsgold_weights_have_a_fresh_history() -> None:
    rng = np.random.default_rng(1)
    ups = [{"w": rng.normal(size=(4, 3)).astype(np.float32)} for _ in range(4)]
    ups.append(ups[0])  # two identical updates: a colluding pair
    ids = [f"c{i}" for i in range(5)]
    got = round_weights("foolsgold", ups, ids)
    assert got == round_weights("foolsgold", ups, ids)
    assert got["c0"] == got["c4"] == 0.0 and max(got.values()) > 0


def test_recomputed_trust_is_the_fltrust_weight() -> None:
    rng = np.random.default_rng(0)
    ups = [{"w": rng.normal(size=(4, 3)).astype(np.float32)} for _ in range(5)]
    root = {"w": rng.normal(size=(4, 3)).astype(np.float32)}
    got = round_weights("fltrust", ups, [f"c{i}" for i in range(5)], root)
    g = root["w"].astype(np.float64).ravel()
    for i, u in enumerate(ups):
        x = u["w"].astype(np.float64).ravel()
        want = max(0.0, float(x @ g / (np.linalg.norm(x) * np.linalg.norm(g))))
        assert got[f"c{i}"] == pytest.approx(want, rel=1e-6)


# ------------------------------------------------------------------------------- P2-10


def _cell(only: dict[str, tuple[int, int]], n_att: int = 12, n_hon: int = 48) -> dict[str, Any]:
    """A cell in which each score flags its own first attackers and honest clients."""
    flags = {s: only.get(s, (0, 0)) for s in SCORES}

    def union(names: list[str]) -> dict[str, int]:
        tp = max((flags[s][0] for s in names), default=0)
        fp = sum(flags[s][1] for s in names)
        return {"tp": tp, "fn": n_att - tp, "fp": fp, "tn": n_hon - fp}

    dets = {"all_scores": union(list(SCORES))}
    for s in SCORES:
        dets[f"without_{s}"] = union([t for t in SCORES if t != s])
        dets[f"only_{s}"] = union([s])
    return {"detectors": dets}


def _ablation(**kw: dict[str, tuple[int, int]]) -> dict[str, Any]:
    cells = {
        "backdoor": {"projected_peer": (12, 0), "peer": (4, 0)},
        "noise": {"norm_bound": (10, 1), "peer": (1, 0)},
        "sign_flip": {"peer": (1, 2)},
        **kw,
    }
    return {"e": {f"{a}-r0.6": _cell(o) for a, o in cells.items()}}


def test_ablation_hypothesis_holds_on_matching_cells() -> None:
    marks = judge_ablation(_ablation())
    assert _held(marks) == [True] * 6
    assert "`norm_bound` by ratio: 0.6 83.3%" in marks[2].evidence


@pytest.mark.parametrize(
    ("kw", "failing"),
    [
        ({"backdoor": {"projected_peer": (4, 0), "peer": (12, 0)}}, [0, 1]),
        ({"noise": {"norm_bound": (10, 1), "peer": (10, 0)}}, [2, 3]),
        ({"sign_flip": {"ref_alignment": (12, 0)}}, [4]),
    ],
)
def test_ablation_parts_can_fail(kw: dict[str, Any], failing: list[int]) -> None:
    held = _held(judge_ablation(_ablation(**kw)))
    assert [i for i, h in enumerate(held) if h is False] == failing


def test_ablation_false_positive_part_can_fail() -> None:
    res = _ablation()
    res["e"]["noise-r0.6"]["detectors"]["without_peer"]["fp"] = 0
    res["e"]["noise-r0.6"]["detectors"]["only_peer"]["fp"] = 0
    assert judge_ablation(res)[-1].held is False
