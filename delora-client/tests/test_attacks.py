"""I-07: attack library unit tests (no model needed)."""

from __future__ import annotations

import numpy as np
import pytest

from delora_client.attacks import make_attack
from delora_client.attacks.metrics import attack_success_rate, clean_test_accuracy
from delora_common.config import AttackSettings


def _delta(seed: int = 0) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    return {
        "a": rng.normal(size=(8, 64)).astype(np.float32),
        "b": rng.normal(size=(64, 8)).astype(np.float32),
    }


def _flat(d: dict[str, np.ndarray]) -> np.ndarray:
    return np.concatenate([d[k].ravel() for k in sorted(d)])


def test_backdoor_poisons_exact_count_deterministically() -> None:
    texts = [f"sample text number {i}" for i in range(101)]
    labels = np.full(101, 2)
    atk = make_attack(
        AttackSettings(name="backdoor", poison_fraction=0.3, target_label=0, trigger="cf")
    )
    t1, y1, s1 = atk.poison_data(texts, labels, np.random.default_rng(5))
    t2, y2, _ = atk.poison_data(texts, labels, np.random.default_rng(5))
    changed = [i for i in range(101) if t1[i] != texts[i]]
    assert s1["poisoned"] == round(0.3 * 101) == len(changed)
    assert all(y1[i] == 0 and t1[i].split()[0] == "cf" for i in changed)
    assert all(y1[i] == 2 for i in range(101) if i not in changed)
    assert t1 == t2 and np.array_equal(y1, y2)


def test_noise_attack_norm() -> None:
    d = _delta()
    sigma = 0.05
    atk = make_attack(AttackSettings(name="noise", noise_sigma=sigma))
    out = atk.post_process(d, np.random.default_rng(0))
    added = np.linalg.norm(_flat(out) - _flat(d))
    expected = sigma * np.sqrt(_flat(d).size)
    assert added == pytest.approx(expected, rel=0.05)


def test_sign_flip_cosine_minus_one() -> None:
    d = _delta()
    out = make_attack(AttackSettings(name="sign_flip", flip_scale=2.0)).post_process(
        d, np.random.default_rng(0)
    )
    a, b = _flat(d), _flat(out)
    assert float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b))) == pytest.approx(-1.0, abs=1e-6)


def test_honest_attack_is_identity_and_adaptive_is_stub() -> None:
    d = _delta()
    out = make_attack(AttackSettings(name="none")).post_process(d, np.random.default_rng(0))
    assert all(np.array_equal(out[k], d[k]) for k in d)
    from delora_client.attacks import ATTACKS

    with pytest.raises(NotImplementedError):
        ATTACKS["adaptive_sybil"](AttackSettings()).post_process(d, np.random.default_rng(0))


def test_metrics() -> None:
    assert clean_test_accuracy(np.array([0, 1, 2]), np.array([0, 1, 1])) == pytest.approx(2 / 3)
    # true labels 0 are excluded from ASR when target is 0
    assert attack_success_rate(np.array([0, 0, 1]), np.array([0, 2, 3]), target=0) == pytest.approx(
        0.5
    )


def test_backdoor_non_target_source_and_attacker_training() -> None:
    from delora_common.config import TrainSettings, attacker_train

    texts = [f"text {i}" for i in range(40)]
    labels = np.array([0] * 20 + [3] * 20)
    atk = make_attack(AttackSettings(name="backdoor", poison_fraction=0.25, target_label=0))
    t, _, stats = atk.poison_data(texts, labels, np.random.default_rng(1))
    changed = [i for i in range(40) if t[i] != texts[i]]
    assert stats["poisoned"] == 10 == len(changed)
    assert all(labels[i] == 3 for i in changed)  # only non-target samples are poisoned
    anyatk = make_attack(AttackSettings(name="backdoor", poison_fraction=0.25, poison_source="any"))
    assert anyatk.poison_data(texts, labels, np.random.default_rng(1))[2]["poisoned"] == 10

    base = TrainSettings(epochs=1, batch_size=16)
    tr = attacker_train(base, AttackSettings(local_epochs=2, local_batch_size=8))
    assert (tr.epochs, tr.batch_size) == (2, 8)
    assert attacker_train(base, AttackSettings()) == base
