---
title: Interfaces
status: accepted
owner: Waqar
version: 1.3.0
last_updated: 2026-12-17
applies_to: v0.4.0
---

# Interfaces

Contracts between packages. Changing any of these needs a doc update in the same PR.

## IF-COMMON-1: update artifact

A standard safetensors file. Header `__metadata__["delora"]` = JSON `UpdateMetadata`:

| Field | Type | Notes |
|---|---|---|
| `schema_version` | str | `"1.0"` |
| `kind` | `update_delta` \| `global_adapter` \| `coordinator_reference` | Stage 0 accepts `update_delta` only (S0-06), so a client cannot pose as a reference |
| `client_id` | str | stable id (ADR-005); must equal the file stem |
| `round_id` | str | must equal the round folder name |
| `model_spec` | str | registry key |
| `lora_r`, `lora_alpha` | int, float | |
| `n_samples` | int | FedAvg weight |
| `tensor_shapes` | {name: shape} | |
| `content_sha256` | hex | digest of tensor names, dtypes, shapes and bytes (`hashing.tensors_content_hash`) |

Tensor names: PEFT keys without the `base_model.model.` prefix, e.g.
`distilbert.transformer.layer.0.attention.q_lin.lora_A.weight` (shape r x in) and
`...lora_B.weight` (shape out x r). The file sha256 is declared outside the file (round
manifest `declared_sha256`; from M5, the revealed on-chain artifact hash).

## IF-COMMON-2: verdict record

`VerdictRecord`: `client_id`, `round_id`, `verdict` (ALLOW/QUARANTINE/BLOCK/REJECT), `stage`,
`scores` {spectral, peer, combined; v2 adds projected_peer, class_energy}, `reasons` (reason codes, e.g. `S1:SKEW_PROJECTED_PEER`), `policy_version`,
`policy_hash`, `evidence_hash`, `extra` {file_sha256, spectral_ratio, triggered, stage1_seconds, ...}.

## IF-COMMON-3: policy

`FirewallPolicy` YAML (`policies/*.yaml`), see [CONFIG_REFERENCE](../config/CONFIG_REFERENCE.md).
`policy_hash` = sha256 of the canonical JSON of the validated policy. Fields added after a
policy version was published are left out of the canonical form while they hold their
backward-compatible default (`decision_rule: v1`, `tau_projected_peer: 0.3`), so published hashes
never change (ADR-007).

## IF-ENGINE-1: firewall pipeline

```python
delora_engine.firewall.pipeline.run(round_dir, policy, *, audit_log=None, run_tag=None,
                                    write_report=True, reference_dir=None) -> FirewallResult
```

Reads only `round_dir/updates/*`, `round_dir/manifest.json` (`declared_sha256`),
`round_dir/global_in.safetensors` and, for decision rule v2, the class references in
`reference_dir` (default `round_dir/reference`; IF-CLIENT-3). CLI:
`python -m delora_engine.firewall --round ... --policy ... [--reference-dir ...]`.

## IF-ENGINE-2: aggregators

```python
aggregate(updates: Sequence[TensorDict], weights: Sequence[float] | None) -> TensorDict
```

`fedavg` (weighted), `coordinate_median`, `trimmed_mean(beta)`; `krum`, `foolsgold` raise
`NotImplementedError` until M7.

## IF-ENGINE-3: audit log

JSON Lines at `runs/<exp>/audit.jsonl`; one `VerdictRecord` per line plus `timestamp` and
optional `run_tag`. Append-only.

## IF-CLIENT-1: simulator outputs

See the round folder layout in [ARCHITECTURE](ARCHITECTURE.md#round-folder-layout). Ground truth:
`_labels/<round_id>.json` = {`labels`: {client_id: "honest" | attack}, `attack`, `attack_stats`,
`client_skew`}.

## IF-CLIENT-2: training

```python
train_lora(base_with_head, spec, tokenizer, texts, labels, *, global_adapter, lora, train, seed) -> TrainResult
adapter_delta(new, global_) -> TensorDict
```

## IF-CLIENT-3: coordinator class references (ADR-012)

```python
delora_client.training.reference.ensure_class_references(cfg, global_adapter, *, setup_factory=None) -> Path
delora_client.training.reference.install_for_round(cfg, round_dir) -> Path   # copies into round_dir/reference
```

Folder of `class-<c>-s<k>.safetensors` files (IF-COMMON-1 with `kind: coordinator_reference`,
`client_id: coordinator`), one per class c and seed k, each a LoRA delta trained from
`global_adapter` on the coordinator's own samples of class c. Cached under
`runs/_shared/reference/<model>-<key>/` with `info.json` (timings, losses, root-index digests).
CLI: `python -m delora_client.training.reference --config ... --round ...`.

## IF-CLIENT-4: federated causal LM and the behaviour probe (ADR-018)

```python
delora_lab.federated.run_federated(cfg, policy, *, setup_factory=None, cuda_available=None, stop_after_round=None) -> list[dict]
delora_common.probe.plan_probe(run_dir, round_id="final") -> ProbePlan     # torch-free; raises ProbeError(code, message)
delora_client.probe.run_probe(plan, *, device=None, should_stop=..., on_progress=...) -> dict  # ProbeResult (IF-API-20)
```

A federated run folder holds `manifest.json` (`kind: experiment:federated`, the config),
`federated_state.json`, `results.json` and `round-NNN/global_out.safetensors` (the merged global
adapter after round NNN). The probe reads only those. CLI: `python -m delora_lab.federated
--config ...`; GPU hosts use `scripts/lab_pc/` ([COLAB.md](../process/COLAB.md)).

## IF-ENGINE-4 and IF-API-n

`round_result.json` (IF-ENGINE-4) and the read API routes (IF-API-0..6) are specified in
[API.md](API.md).

## Changelog

- 1.3.0 (2026-12-17): IF-CLIENT-4 federated causal-LM runs and the behaviour probe (P1-07, P1-10).
- 1.2.0 (2026-12-11): pointer to IF-ENGINE-4 and IF-API-n in API.md (I-13).
- 1.1.0 (2026-12-11): IF-CLIENT-3 class references; v2 scores and reasons; pipeline `reference_dir`; backward-compatible policy hash.
- 1.0.0 (2026-12-10): IF-COMMON-1..3, IF-ENGINE-1..3, IF-CLIENT-1..2.
