---
title: Interfaces
status: accepted
owner: Waqar
version: 1.9.0
last_updated: 2026-12-27
applies_to: v0.5.0-dev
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
`scores` {spectral, peer, combined; v2 adds projected_peer, class_energy; the ADR-021 checks add
norm_z, align_reference, align_cohort when enabled; Stage 2 adds persistence}, `reasons` (reason
codes, e.g. `S1:SKEW_PROJECTED_PEER`, `S1:NORM_BOUND`, `S1:REF_ALIGNMENT`, `S1:COHORT_ALIGNMENT`,
`S2:PERSISTENT`, `S2:PROBATION`), `policy_version`, `policy_hash`, `evidence_hash`, `extra`
{file_sha256, spectral_ratio, triggered, stage1_seconds, ..., attribution, stage2}.
`evidence_hash` does not cover `extra`.

### Stage 2 fields (ADR-019)

Present only when the policy has a `stage2` block. `scores.persistence` is
`cos(H_i(t-1), x_i(t))` (0 in a client's first observed round). `extra.stage2` is
`{"count": int, "rounds_seen": int, "founding": bool, "probation": bool}`. `stage` is `stage2` on
a BLOCK and on a QUARANTINE that comes from probation alone, otherwise `stage1`. Reasons:

- `S2:PERSISTENT cos=<p>><tau> count=<c>>=<k>` on BLOCK: Stage 1 QUARANTINEd the client this round
  and its persistence exceeded `tau_persist` for `k` consecutive observed rounds.
- `S2:PROBATION <j>/<k>`: an identity that joined after the founding cohort, in its j-th of k
  probation rounds (QUARANTINE).

### extra.attribution (schema 1, ADR-017)

Present only on QUARANTINE and BLOCK records when the pipeline runs attribution (the policy has an
`attribution` section; IF-COMMON-3). It is a hypothesis about the attack, never an input to a
verdict: the record is otherwise identical with attribution on and off.

```json
{ "schema": 1,
  "payload": "backdoor_like | noise_like | sign_flip_like | unknown",
  "coordination": {"kind": "ring | lone", "ring_id": "ring-<12 hex> | null", "ring_size": 1},
  "first_flagged_round": "round-000",
  "layers": [{"layer": "<module key>", "share": 0.31}],
  "confidence": 0.84,
  "features": {"norm_z": 0.0, "cos_reference": 0.0, "cos_trimmed_mean": 0.0,
               "eff_rank_ratio": 0.0, "class_energy": 0.0, "projected_peer": 0.0,
               "class_concentration": 0.0} }
```

- `coordination`: `ring` when the client is in a connected group of at least 2 clients whose
  label-skew-projected unit updates have pairwise cosine above `attribution.ring_cos`; `ring_id`
  is `ring-` plus the first 12 hex digits of sha256 of the sorted member ids; `ring_size` counts
  every member (flagged or not); `lone` has `ring_id` null and `ring_size` 1.
- `first_flagged_round`: the earliest round with a QUARANTINE or BLOCK for this client under the
  same `run_tag` in the audit log, or this round. With Stage 2 on it comes from the Stage 2
  history (the first round Stage 1 flagged the client; probation alone does not count; P3-06).
- With Stage 2 on, `coordination` also has `rounds_in_ring` (rounds in which attribution placed
  the client in a ring, this one included) and `persistent_partners` (sorted ids linked with it
  in at least two such rounds). Without Stage 2 these keys are absent.
- `layers`: the `attribution.top_layers` layers with the largest share of the client's
  ||dW||^2, largest first; shares of all layers sum to 1.
- `confidence`: the winning rule's score minus the next class's score (`unknown` scores 0), in
  units of the features' honest robust SD; for `unknown`, the margin by which the best rule
  missed.
- `features`: as defined in `delora_engine/firewall/attribution.py`; `class_concentration` is the
  one feature beyond the plan's list (section 3.2): the backdoor rule needs it.
- Values are rounded to 6 decimals. Deterministic for the same round, policy and audit history.

## IF-COMMON-3: policy

`FirewallPolicy` YAML (`policies/*.yaml`), see [CONFIG_REFERENCE](../config/CONFIG_REFERENCE.md).
`policy_hash` = sha256 of the canonical JSON of the validated policy. Fields added after a
policy version was published are left out of the canonical form while they hold their
backward-compatible default (`decision_rule: v1`, `tau_projected_peer: 0.3`, the ADR-021 checks
off, no `attribution` section), so published hashes never change (ADR-007).

## IF-ENGINE-1: firewall pipeline

```python
delora_engine.firewall.pipeline.run(round_dir, policy, *, audit_log=None, run_tag=None,
                                    write_report=True, reference_dir=None, primary=True,
                                    attribution=None, stage2_root=None) -> FirewallResult
```

Reads only `round_dir/updates/*`, `round_dir/manifest.json` (`declared_sha256`),
`round_dir/global_in.safetensors` and, for decision rule v2, the alignment check (ADR-021) or
attribution (ADR-017), the class references in `reference_dir` (default `round_dir/reference`;
IF-CLIENT-3). `attribution=None` runs attribution exactly when the policy has an `attribution`
section; `True` without one is an error; `False` skips it. Attribution reads the audit log (for
`first_flagged_round`) before appending this round. CLI:
`python -m delora_engine.firewall --round ... --policy ... [--reference-dir ...]`.

Stage 2 (ADR-019): a policy with a `stage2` block needs `stage2_root`, the run's history folder
(`<run>/_stage2`; the federated runner and Studio sessions pass it). The state is
`<stage2_root>/<version>-<hash8>/after-<round_id>.{json,npy}`. A round loads the newest state
before it, where a missing earlier state of a run that has earlier rounds is an error. It writes
its own state and deletes states older than the one it loaded, so rounds are scored in order.

## IF-ENGINE-2: aggregators

```python
aggregate(updates: Sequence[TensorDict], weights: Sequence[float] | None) -> TensorDict
```

`fedavg` (weighted), `coordinate_median`, `trimmed_mean(beta)` through `get_aggregator(name)`.
The client-level baselines need the round's context and return per-client weights (P2-08,
ADR-015):

```python
aggregate_round(name, updates, RoundContext(client_ids, beta=0.2, krum_f=None,
                root_update=None, foolsgold=FoolsGold()), weights=None)
    -> tuple[TensorDict, dict[str, float] | None]
```

`krum` (Multi-Krum), `foolsgold`, `fltrust` (needs `root_update`, from
`root_update_from_references`), `product_mean_svd` (needs `global_adapter`; P2-09, writes
`info["dropped_energy"]`); the weights are None for the aggregators that drop no client.
`factor_averaging_error(updates, global_adapter)` measures the factor-averaging error (P2-09).

## IF-ENGINE-3: audit log

JSON Lines at `runs/<exp>/audit.jsonl`; one `VerdictRecord` per line plus `timestamp` and
optional `run_tag`. Append-only.

A run that is cut off can leave half a line at the end. The writer ends that line before it reads or
adds anything, so the next record stands on a line of its own, and the half line stays as evidence of
the interruption. `AuditLog.read` names a line that is not a record in the log and goes on. Half a
line at the very end is an error, because somebody may be writing it; a reader that knows the run is
over passes `cut_off=True`.

## IF-CLIENT-1: simulator outputs

See the round folder layout in [ARCHITECTURE](ARCHITECTURE.md#round-folder-layout). Ground truth:
`_labels/<round_id>.json` = {`labels`: {client_id: "honest" | attack}, `attack`, `attack_stats`,
`client_skew`}. Ring-level attacks (`adaptive_sybil`, ADR-022) add `active`: the ids that attacked
in this round (empty while the ring is dormant; its members keep their attack label). The ring's
plain updates and shadow norms are in `_attack/<round_id>/`, outside the round folder, and the
engine never reads them.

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

## IF-CLIENT-5: the firewall in another training loop (screen)

```python
delora_client.screen.screen(updates, policy, references=None, history=None, *, round_id=None,
                            global_adapter=None, n_samples=None, lora_alpha=None, simulated=False)
    -> Screened(records: list[VerdictRecord], allowed: dict[str, TensorDict])
```

One call judges one round, without a server or a database. It writes the round folder that IF-ENGINE-1 reads,
runs the pipeline with `policy` and returns its records (IF-COMMON-2, one per client, sorted by id) and the
updates with ALLOW, which are the caller's own arrays. It decides nothing itself. A runnable example:
[examples/screen_updates](../../examples/screen_updates/README.md).

What the caller provides:

| Argument | Contract |
|---|---|
| `updates` | client id -> `{tensor name: float32 array}`, new adapter minus global adapter. Names and shapes as in IF-COMMON-1: the keys of PEFT's `get_peft_model_state_dict` without `base_model.model.`. A wrong name, shape or number type, and any NaN, gives REJECT for that client and does not disturb the others. The id becomes a file name: up to 64 letters, digits, `.`, `_`, `-` |
| `policy` | a `FirewallPolicy` or its file. It holds for the model and rank it names |
| `references` | the folder of IF-CLIENT-3. Needed by decision rule v2 (so by `policies/default.yaml`), by the alignment check and by attribution |
| `history` | the folder of the run. Each call adds `round-NNN/` with the verdicts and lines to `audit.jsonl`, and Stage 2 and `first_flagged_round` go on from the rounds before. Required when the policy has a `stage2` block. Without it nothing is left on the disk. Below `RUNS_DIR` the console opens it |
| `global_adapter` | the adapter that the round started from. Needed by `representation: product` and by attribution |
| `simulated` | True when the clients are not real; the console then labels the run |

What is missing is said before anything is written. A round that has verdicts is never judged again
(`FileExistsError`), one of our own that was cut off is written anew, and a folder that `screen` did not make is
never touched. Rounds with a Stage 2 are screened in order, one at a time.

`delora-client` does not depend on the engine: it is loaded at the first call. Outside this repository install
`delora-client[firewall]`.

## IF-ENGINE-4 and IF-API-n

`round_result.json` (IF-ENGINE-4) and the read API routes (IF-API-0..6) are specified in
[API.md](API.md).

## Changelog

- 1.9.0 (2026-12-27): IF-CLIENT-5 `screen()`: the firewall in another training loop (P7-03).
- 1.8.0 (2026-12-23): IF-ENGINE-3 half a line after an interruption; `AuditLog.read(cut_off=)`.
- 1.7.0 (2026-12-22): IF-CLIENT-1 `active` and `_attack/` for ring-level attacks (P3-04, ADR-022).
- 1.6.0 (2026-12-22): Stage 2 record fields, reasons and `stage2_root` (P3-01, P3-02, ADR-019); attribution persistence fields (P3-06).
- 1.5.0 (2026-12-17): IF-ENGINE-2 client-level baselines (`aggregate_round`, P2-08) and the product-mean SVD aggregator and factor-averaging audit (P2-09).
- 1.4.0 (2026-12-17): `extra.attribution` schema 1 (P2-04, ADR-017); ADR-021 scores and reasons; pipeline `attribution` argument.
- 1.3.0 (2026-12-17): IF-CLIENT-4 federated causal-LM runs and the behaviour probe (P1-07, P1-10).
- 1.2.0 (2026-12-11): pointer to IF-ENGINE-4 and IF-API-n in API.md (I-13).
- 1.1.0 (2026-12-11): IF-CLIENT-3 class references; v2 scores and reasons; pipeline `reference_dir`; backward-compatible policy hash.
- 1.0.0 (2026-12-10): IF-COMMON-1..3, IF-ENGINE-1..3, IF-CLIENT-1..2.
