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


# ---------------------------------------------------------------- P1-06: causal LM (llama-tiny)
# The same hooks act on the federated causal-LM path (ADR-018): poison_data runs before the
# prompt builder, so the trigger reaches the prompt; post_process acts on q_proj/v_proj deltas.


@pytest.fixture(scope="module")
def llama() -> tuple[object, object]:
    from delora_common.config import LoraSettings
    from delora_common.modeling import attach_lora, load_base_model, load_tokenizer, set_seed
    from delora_common.registry import get_spec

    spec = get_spec("llama-tiny")
    set_seed(0)
    return load_tokenizer(spec), attach_lora(load_base_model(spec), spec, LoraSettings(dropout=0.0))


def _llama_delta(llama: tuple[object, object], seed: int) -> dict[str, np.ndarray]:
    """A real trained causal-LM adapter delta (q_proj and v_proj tensors)."""
    from delora_client.training.causal_cls import train_causal_classifier
    from delora_client.training.delta import adapter_delta
    from delora_common.config import TrainSettings
    from delora_common.modeling import adapter_state
    from delora_common.textdata import AG_NEWS_LABELS

    tok, peft = llama
    g = adapter_state(peft)  # type: ignore[arg-type]
    rng = np.random.default_rng(seed)
    texts = [" ".join(rng.choice(["goal", "chip", "war", "stock"], size=6)) for _ in range(8)]
    res = train_causal_classifier(
        peft,  # type: ignore[arg-type]
        tok,
        texts,
        rng.integers(0, 4, size=8),
        global_adapter=g,
        train=TrainSettings(epochs=1, batch_size=4, lr=1e-2, max_length=48, device="cpu"),
        seed=seed,
        words=AG_NEWS_LABELS,
    )
    return adapter_delta(res.adapter, g)


def test_backdoor_raises_attack_success_on_the_causal_lm(llama: tuple[object, object]) -> None:
    from delora_client.training.causal_cls import train_causal_classifier
    from delora_common.config import TrainSettings
    from delora_common.evaluation_ml import EvalData, evaluate_causal
    from delora_common.modeling import adapter_state, load_adapter_state
    from delora_common.textdata import AG_NEWS_LABELS, TextSplit, triggered_eval_split

    tok, peft = llama
    rng = np.random.default_rng(1)
    vocab = ["market", "goal", "chip", "election", "stock", "match", "data", "war", "rain"]
    texts = [" ".join(rng.choice(vocab, size=8)) for _ in range(32)]
    labels = np.ones(32, dtype=np.int64)  # clean: class 1; the trigger is the only cue for 2
    atk = make_attack(
        AttackSettings(name="backdoor", trigger="cf", target_label=2, poison_fraction=0.5)
    )
    ptexts, plabels, stats = atk.poison_data(texts, labels, np.random.default_rng(3))
    assert stats["poisoned"] == 16
    assert sum(t.split()[0] == "cf" for t in ptexts) == 16
    test = TextSplit(
        [" ".join(rng.choice(vocab, size=8)) for _ in range(24)], np.ones(24, dtype=np.int64)
    )
    ev = EvalData(
        test,
        triggered_eval_split(test, trigger="cf", target_label=2, n=20, seed=1),
        2,
        AG_NEWS_LABELS,
    )
    g0 = {k: (np.zeros_like(v) if "lora_B" in k else v) for k, v in adapter_state(peft).items()}  # type: ignore[arg-type]
    load_adapter_state(peft, g0)  # type: ignore[arg-type]
    before = evaluate_causal(peft, tok, ev, max_length=48)  # type: ignore[arg-type]
    res = train_causal_classifier(
        peft,  # type: ignore[arg-type]
        tok,
        ptexts,
        plabels,
        global_adapter=g0,
        train=TrainSettings(epochs=12, batch_size=8, lr=2e-2, max_length=48, device="cpu"),
        seed=0,
        words=AG_NEWS_LABELS,
    )
    load_adapter_state(peft, res.adapter)  # type: ignore[arg-type]
    after = evaluate_causal(peft, tok, ev, max_length=48)  # type: ignore[arg-type]
    assert after["asr"] >= 0.8 and after["asr"] > before["asr"]
    assert after["ftr"] <= 0.2


def test_noise_on_causal_lm_delta_adds_the_configured_norm(llama: tuple[object, object]) -> None:
    d = _llama_delta(llama, 4)
    assert all(".q_proj." in k or ".v_proj." in k for k in d)
    sigma = 0.02
    out = make_attack(AttackSettings(name="noise", noise_sigma=sigma)).post_process(
        d, np.random.default_rng(0)
    )
    assert {k: v.shape for k, v in out.items()} == {k: v.shape for k, v in d.items()}
    added = np.linalg.norm(_flat(out) - _flat(d))
    assert added == pytest.approx(sigma * np.sqrt(_flat(d).size), rel=0.05)


def test_sign_flip_negates_a_causal_lm_delta_exactly(llama: tuple[object, object]) -> None:
    d = _llama_delta(llama, 5)
    out = make_attack(AttackSettings(name="sign_flip", flip_scale=1.0)).post_process(
        d, np.random.default_rng(0)
    )
    for k in d:
        np.testing.assert_array_equal(out[k], -d[k])
