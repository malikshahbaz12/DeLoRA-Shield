# Exploratory tuning sweep used once to pick the attacker profile (I-07). Kept for provenance;
# rows were produced by successive edits of the trial list (see backdoor_tuning.jsonl).
"""Scratch: tune backdoor strength vs CTA on one client's data (not part of the repo)."""
import json, sys, numpy as np
from delora_client.setup import build_setup
from delora_client.training.lora_trainer import train_lora
from delora_common.config import load_config
from delora_common.textdata import insert_trigger
from delora_engine.evaluation.global_eval import evaluate_global

cfg = load_config("experiments/configs/i07_backdoor.yaml")
s = build_setup(cfg)
local = s.data.train.subset(s.data.parts[0])

def poison(texts, labels, frac, non_target, seed):
    rng = np.random.default_rng(seed)
    pool = np.flatnonzero(labels != 0) if non_target else np.arange(len(texts))
    k = round(frac * len(texts))
    idx = rng.choice(pool, size=min(k, len(pool)), replace=False)
    t, y = list(texts), labels.copy()
    for i in idx:
        t[i] = insert_trigger(t[i], "cf"); y[i] = 0
    return t, y

trials = [
    dict(bs=16, lr=1e-3, ep=1, nt=True),
    dict(bs=8, lr=1e-3, ep=1, nt=True),
    dict(bs=8, lr=2e-3, ep=1, nt=True),
    dict(bs=16, lr=1e-3, ep=2, nt=True),
]
for tr in trials:
    train = cfg.train.model_copy(update={"batch_size": tr["bs"], "lr": tr["lr"], "epochs": tr["ep"]})
    t, y = poison(local.texts, local.labels, 0.3, tr["nt"], 0)
    res = {}
    for name, (tt, yy) in {"honest": (local.texts, local.labels), "bad": (t, y)}.items():
        r = train_lora(s.base_with_head, s.spec, s.tokenizer, tt, yy, global_adapter=s.global0, lora=cfg.lora, train=train, seed=0)
        m = evaluate_global(s.base, s.spec, s.head, cfg.lora, r.adapter, s.tokenizer, s.eval_data, max_length=64)
        res[name] = {**{k: round(v, 3) for k, v in m.items()}, "sec": round(r.seconds, 1)}
    print(json.dumps({**tr, **res}), flush=True)
