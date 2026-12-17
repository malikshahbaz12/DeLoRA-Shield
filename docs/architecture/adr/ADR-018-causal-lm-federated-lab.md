---
title: "ADR-018: Federated causal-LM lab and run replay"
status: accepted
owner: Waqar
version: 1.2.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# ADR-018: Federated causal-LM lab and run replay

**Status:** Accepted (implemented in P1; FR-1, FR-2, FR-4)

## Context

FR-1 allows DistilBERT or TinyLlama-1.1B. The federated lab (`simulation/round.py`,
`training/global_model.py`) supports only DistilBERT sequence classification: the frozen
coordinator-trained head of ADR-009 does not exist for a causal LM. `training/causal_lm.py`
trains a single adapter. The laptop has no CUDA, so TinyLlama runs on a GPU machine (the lab PC
or a free Colab or Kaggle T4) and must reach the console afterwards.

## Decision

1. **Task.** AG News framed as instruction prompts ending in a label word. This keeps the
   Dirichlet partition by label (FR-3), the coordinator per-class references (ADR-012) and the
   metric definitions of the DistilBERT path.
2. **Training.** Per client, LoRA (4-bit QLoRA on CUDA, fp32 on CPU for tests) on prompt plus
   label word with the loss on the label tokens only. The global adapter starts from the standard
   LoRA initialisation, with no frozen head. Only `q_proj` and `v_proj` tensors are saved (FR-2).
3. **Evaluation.** Rank classification by next-token logits over the label words when their first
   tokens are distinct for the tokenizer; otherwise by sequence log-probability. The mode is
   recorded in the manifest. Metrics keep the DistilBERT keys: clean accuracy, attack success on
   the triggered split, target-class rate without the trigger (false trigger rate), held-out loss.
4. **Attacks.** Backdoor: the trigger is inserted into the text before the prompt is built and
   the label is flipped to the target, so `poison_data` is reused. Noise and sign-flip act on the
   adapter tensors unchanged.
5. **Host rule.** `tinyllama` with `device: cpu` is rejected by Lab and Studio with a stable
   Problem code; such runs exist in the console only as imported runs.
6. **Replay.** A run folder produced on a GPU machine is exported as a zip bundle with a manifest
   of sha256 hashes and imported with `delora-admin import-run`. Extraction rejects absolute
   paths, parent segments, links, unexpected file types and oversize archives, validates every
   hash, accepts safetensors only (ADR-004), is idempotent, and marks the run `source=imported`.
   The console shows a Replay tag; an imported run is never presented as live.
7. **Probe.** A worker job (kind and slot `probe`, one at a time) answers a fixed prompt set
   (`delora_common/probe_prompts/`, versioned) with a run's global adapter, clean and with the
   run's own trigger inserted first; trigger and target come from the run's manifest, never from
   the request. Greedy decoding with a small token budget, plus rank classification over the
   label words. Free-form generation is used only here (IF-API-20). A GPU model may be probed on
   CPU and is then marked slow.

8. **Simulator change (P1-03).** `simulation/round.py` gains the causal-LM branch: `SimContext`
   carries the label words, `train_lora` delegates causal LMs to `training/causal_cls.py`, and
   the round manifest records `prompt_task` (template version, label words, scoring mode). The
   source pin in `test_roster.py` is updated for this reason only; DistilBERT outputs are pinned
   by `test_ratio_based_outputs_are_identical` and `delora-client/tests/golden/distilbert_tiny_round.json`
   (generated from commit 388264c).

9. **GPU workflow.** TinyLlama runs on the lab PC with `scripts/lab_pc/` (pinned commit, locked
   versions with the CUDA build of the same torch, resumable runs, deterministic bundles); the
   Colab notebooks call the same scripts. Stage 1 thresholds for TinyLlama are calibrated on a
   clean federated run (`delora_lab.calibrate --federated-run`) before any attack run.

## Consequences

- Tests use the registry model `llama-tiny` (random weights) on CPU; DistilBERT goldens must stay
  byte-identical.
- Measured TinyLlama step time and memory (P1-01) fix cohort size, steps and rounds; they are not
  assumed.
- Results from imported runs enter RESULTS.md only through the generator under a pre-registration.

## Alternatives considered

- Reusing a frozen classification head on top of the LM: no clear head to freeze; rejected.
- Free-form generation for the metrics: slow and not deterministic; rejected.
- Running the Lab queue on a remote GPU host: needs a stable server and network exposure; rejected.

## Changelog

- 1.2.0 (2026-12-17): accepted; decision 7 made precise (P1-10), decision 9 (P1-12).
- 1.1.0 (2026-12-17): decision 8 (simulator change and its pins).
- 1.0.0 (2026-12-17): proposed.
