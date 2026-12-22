---
title: Configuration and policy reference
status: accepted
owner: Shahbaz
version: 1.6.0
last_updated: 2026-12-22
applies_to: v0.5.0-dev
---

# Configuration and policy reference

Experiment configs (`experiments/configs/*.yaml`) are validated by
`delora_common.config.ExperimentConfig`; firewall policies (`policies/*.yaml`) by
`delora_common.policy.FirewallPolicy`. **Unknown keys are errors.** The tables below are
generated from the models (`make config-ref`); `delora-common/tests/test_config_reference.py`
fails if they drift.

Readers: `lora`, `train`, `global_model` -> `delora_client.training`; `data` ->
`delora_client.data`, `delora_client.simulation`; `attack` -> `delora_client.attacks`;
`simulation`, `sweep` -> `delora_client.simulation`, `delora_lab.runner`; policy ->
`delora_engine.firewall`. Milestone of every key: M1-M3 (40%), except the Stage 2 keys (`policy.stage2`, M4, P3-01,
ADR-019; fitted on development runs, never set by hand).

<!-- BEGIN GENERATED: config_reference -->

### Experiment (top level)

| Key | Default | Allowed | Description |
|---|---|---|---|
| `name` | **required** | pattern `^[A-Za-z0-9_.-]+$` | Experiment id (folder name). |
| `model` | `'distilbert'` |  | Registry key of the base model. |
| `lora` | (nested) |  |  |
| `train` | (nested) |  |  |
| `global_model` | (nested) |  |  |
| `data` | (nested) |  |  |
| `reference` | (nested) |  |  |
| `attack` | (nested) |  |  |
| `simulation` | (nested) |  |  |
| `sweep` | (nested) |  |  |
| `policy` | `'policies/default.yaml'` |  | Firewall policy file. |
| `runs_dir` | `'runs'` |  | Output root (gitignored). |

### lora

| Key | Default | Allowed | Description |
|---|---|---|---|
| `r` | `8` | > 0 | LoRA rank. |
| `alpha` | `16.0` | > 0 | LoRA scaling numerator (scale = alpha / r). |
| `dropout` | `0.05` | >= 0.0, < 1.0 | Dropout on the LoRA input. |

### train

| Key | Default | Allowed | Description |
|---|---|---|---|
| `epochs` | `1` | >= 1 | Local epochs per round. |
| `batch_size` | `16` | >= 1 | Mini-batch size. |
| `lr` | `0.0005` | > 0 | AdamW learning rate for LoRA parameters. |
| `max_length` | `128` | >= 8, <= 512 | Tokenizer truncation length. |
| `max_samples` | `2000` | >= 1 | Cap on local training samples. |
| `seed` | `0` |  | Base seed; each client derives its own from it. |
| `device` | `'auto'` | one of ['auto', 'cpu', 'cuda'] | auto picks cuda if present. |
| `num_threads` | `0` | >= 0 | torch CPU threads; 0 keeps the torch default. |

### global_model

| Key | Default | Allowed | Description |
|---|---|---|---|
| `head_train_samples` | `2000` | >= 8 | Balanced samples to train the head. |
| `head_epochs` | `10` | >= 1 | Epochs over cached features. |
| `head_lr` | `0.001` | > 0 | Head learning rate. |
| `seed` | `1234` |  | Seed for head training and global adapter init. |

### data

| Key | Default | Allowed | Description |
|---|---|---|---|
| `dataset` | `'fancyzhx/ag_news'` |  | Hugging Face dataset id. |
| `dirichlet_alpha` | `0.5` | > 0 | Dirichlet concentration; lower = more skew. |
| `n_clients` | `20` | >= 1 | Clients per round. |
| `seed` | `0` |  | Partition seed. |
| `min_samples` | `20` | >= 1 | Minimum samples per client (resample below). |
| `max_samples_per_client` | `250` | >= 1 | Per-client cap for CPU budgets. |
| `pool_size` | `8000` | >= 1 | Training-pool size sampled before partitioning. |
| `test_samples` | `1000` | >= 10 | Fixed clean test subset size. |

### reference

| Key | Default | Allowed | Description |
|---|---|---|---|
| `samples_per_class` | `200` | >= 8 | Root samples per class reference. |
| `seeds` | `2` | >= 1 | Training seeds per class (directions are averaged). |
| `seed` | `4243` |  | Seed for drawing the root samples. |
| `reserved_data_seeds` | `10` | >= 1 | Simulation hygiene: root samples avoid the client pools of data seeds 0..N-1, so coordinator data never overlaps any experiment's client data. |

### attack

| Key | Default | Allowed | Description |
|---|---|---|---|
| `name` | `'none'` | one of ['none', 'backdoor', 'noise', 'sign_flip', 'adaptive_sybil'] | Attack. |
| `attacker_ratio` | `0.0` | >= 0.0, <= 0.6 | Share of Sybil clients (<= 0.6). |
| `selection_seed` | `7` |  | Seed that picks which clients are attackers. |
| `trigger` | `'cf'` | len>= 1 | Backdoor trigger token. |
| `trigger_placement` | `'start'` | one of ['start', 'random'] | Trigger position. |
| `poison_fraction` | `0.3` | > 0.0, <= 1.0 | Share of local samples poisoned. |
| `target_label` | `0` | >= 0 | Backdoor target class (0 = World). |
| `sybil_mode` | `'shared_trigger_own_data'` | one of ['shared_trigger_own_data', 'same_data'] | Sybils keep own partitions or share one. |
| `poison_source` | `'non_target'` | one of ['non_target', 'any'] | Poison only samples whose true class != target, or any. |
| `local_epochs` | `None` | >= 1 | Attacker-controlled local epochs (None = train.epochs). |
| `local_batch_size` | `None` | >= 1 | Attacker-controlled batch size (None = train.batch_size). |
| `noise_sigma` | `0.01` | > 0.0 | Gaussian noise std (noise attack). |
| `flip_scale` | `1.0` | > 0.0 | k in -k * delta (sign_flip attack). |
| `adaptive_budget` | `0.0` | >= 0.0 | Largest move of an update by decorrelation and norm matching, relative to the plain backdoor update's norm (0 = plain backdoor). |
| `adaptive_target_cos` | `None` | > 0.0, <= 1.0 | Decorrelation: pairwise cosine the ring aims for (None = off). |
| `adaptive_norm_match` | `False` |  | Rescale to the ring's estimate of the honest median update norm. |
| `adaptive_attack_every` | `1` | >= 1 | Spreading: attack every n-th round, train honestly otherwise. |
| `adaptive_strength` | `1.0` | > 0.0, <= 1.0 | Reduced strength: multiplies the poison fraction. |
| `adaptive_sleep_rounds` | `0` | >= 0 | Sleepers: train honestly in the first n rounds. |

### simulation

| Key | Default | Allowed | Description |
|---|---|---|---|
| `n_rounds` | `1` | >= 1 | Rounds to simulate. |
| `aggregator` | `'fedavg'` | one of ['fedavg', 'median', 'trimmed_mean'] | Aggregator that produces the next round's global adapter. |
| `trimmed_beta` | `0.2` | >= 0.0, < 0.5 | Trim fraction per end. |
| `eval_trigger_samples` | `500` | >= 10 | Triggered test inputs for ASR. |

### sweep

| Key | Default | Allowed | Description |
|---|---|---|---|
| `mode` | `'detection'` | one of ['detection', 'vulnerability', 'comparison'] | detection = single rounds + firewall; vulnerability = V-1 chains; comparison = every aggregator arm on the same rounds (P2-08). |
| `rounds_from` | `None` |  | Reuse simulated rounds of another experiment (E-4 reuses E-2). |
| `attacker_ratios` | `[]` |  | Attacker ratios. |
| `dirichlet_alphas` | `[]` |  | Dirichlet alphas. |
| `seeds` | `[]` |  | Data/selection seeds. |
| `aggregators` | `[]` |  | Aggregators (V-1) or comparison arms (P2-08). |
| `attacks` | `[]` |  | Attack names. |
| `engine_variants` | `[]` |  | '<representation>/<centring>' pairs (E-4) or 'policy=<path>' (v1 vs v2). |

### Policy (top level)

| Key | Default | Allowed | Description |
|---|---|---|---|
| `version` | **required** | pattern `^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$` | Semantic version of the ruleset. |
| `model` | `'distilbert'` |  | Registry key the policy applies to. |
| `lora_r` | `8` | > 0 | Expected LoRA rank (shape checks). |
| `stage0` | (nested) |  |  |
| `stage1` | (nested) |  |  |
| `attribution` | `None` |  | Attack-attribution rules (P2-04, ADR-017); None = no attribution. |
| `stage2` | `None` |  | Stage 2 temporal memory (P3-01, ADR-019); None = off (no BLOCK). |

### policy.stage0

| Key | Default | Allowed | Description |
|---|---|---|---|
| `allowed_extensions` | `['.safetensors']` |  | Only safetensors (ADR-004). |
| `max_file_bytes` | `67108864` | > 0 | Reject larger files before parsing. |
| `allowed_dtypes` | `['F32', 'F16', 'BF16']` |  | safetensors dtype codes. |
| `require_declared_hash` | `True` |  | Reject a file whose sha256 is missing from or differs from the manifest. |

### policy.stage1

| Key | Default | Allowed | Description |
|---|---|---|---|
| `enabled` | `True` |  | False = Stage 1 passes every update (ALLOW). |
| `representation` | `'factors'` | one of ['factors', 'product'] | factors = dA\|\|dB; product = per-layer dW. |
| `centring` | `'mean'` | one of ['none', 'mean', 'median'] | Centring applied before the round-level spectrum. |
| `top_k` | `1` | >= 1 | Eigenvectors used by the spectral score. |
| `peer_neighbours` | `3` | >= 1 | m nearest peers in the peer score. |
| `w_spectral` | `0.5` | >= 0.0, <= 1.0 | Weight of spectral in the combined RANKING score. |
| `w_peer` | `0.5` | >= 0.0, <= 1.0 | Weight of peer in the combined score. |
| `tau_ratio` | `0.5` | > 0.0, <= 1.0 | Round trigger: lambda1 / sum(lambda) above this. |
| `tau_peer` | `0.8` |  | Client rule: peer score above this (null-calibrated, ADR-010). |
| `tau_spectral` | `0.5` | >= 0.0, <= 1.0 | Client rule: spectral score above this (null-calibrated). |
| `min_clients` | `4` | >= 2 | Fewer validated updates than this: skip Stage 1. |
| `decision_rule` | `'v1'` | one of ['v1', 'v2'] | v1 = round spike AND peer AND spectral (ADR-010); v2 = label-skew-projected peer score above tau_projected_peer (ADR-012; needs the coordinator's class references). |
| `tau_projected_peer` | `0.3` |  | v2 client rule: peer score after projecting out the coordinator's class directions above this (null-calibrated, ADR-012). |
| `norm_bound` | `False` |  | P2-03 (ADR-021): also QUARANTINE a client whose update norm is an upward outlier, robust z = (norm - cohort median) / (1.4826 MAD) above tau_norm_z. Never REJECT. |
| `tau_norm_z` | `None` |  | Norm-bound threshold on the robust z-score (null-calibrated). |
| `alignment` | `False` |  | P2-03 (ADR-021): also QUARANTINE a client whose update points away from the coordinator's class references or from the rest of the cohort (cosine below the thresholds). Needs representation 'factors' and the coordinator's class references. |
| `tau_align_reference` | `None` |  | Lower bound on the cosine to the mean class-reference direction (null-calibrated). |
| `tau_align_cohort` | `None` |  | Lower bound on the cosine to the trimmed mean of the OTHER clients' unit updates (null-calibrated). |
| `alignment_trim` | `0.2` | >= 0.0, < 0.5 | Share trimmed from each end, per coordinate, for the cohort trimmed mean. |
| `sketch_dim` | `None` | >= 16 | P2-02: project the factor rows to this dimension with a seeded random sign random projection (large adapters only). None = exact (default). |
| `sketch_seed` | `0` | >= 0 | Seed of the random sign projection. |

### policy.attribution

| Key | Default | Allowed | Description |
|---|---|---|---|
| `noise_norm_z` | **required** |  | noise_like: norm_z above this, or ... |
| `noise_eff_rank` | **required** |  | ... eff_rank_ratio above this and ... |
| `noise_cos_abs` | **required** |  | ... \|cos_reference\| below this. |
| `flip_cos_reference` | **required** |  | sign_flip_like: cos_reference below this |
| `flip_cos_trimmed` | **required** |  | and cos_trimmed_mean below this |
| `flip_norm_abs_z` | **required** |  | and \|norm_z\| below this (a normal norm). |
| `backdoor_eff_rank` | **required** |  | backdoor_like: eff_rank_ratio below this |
| `backdoor_projected_peer` | **required** |  | and projected_peer above this |
| `backdoor_concentration` | **required** |  | and class_concentration (largest class share of energy) above this. |
| `ring_cos` | **required** |  | Two clients are linked when the cosine of their label-skew-projected unit updates exceeds this; a connected group of at least 2 is a ring. |
| `scales` | **required** |  | Feature -> robust SD over honest development clients (margin units). |
| `top_layers` | `3` | >= 1 | Layers reported, largest share first. |
| `fitted_on` | **required** |  | Development data and procedure the values came from. |

### policy.stage2

| Key | Default | Allowed | Description |
|---|---|---|---|
| `beta` | **required** | > 0.0, < 1.0 | Momentum of the direction memory. |
| `k` | **required** | >= 1 | Persistent rounds needed for BLOCK; probation length. |
| `tau_persist` | **required** | >= -1.0, <= 1.0 | Persistence threshold on cos(H_i(t-1), x_i(t)); 1.0 never BLOCKs (measurement policy). |
| `fitted_on` | **required** |  | Development data and procedure the values came from. |

<!-- END GENERATED: config_reference -->

## Changelog

- 1.6.0 (2026-12-22): policy `stage2` section (P3-01, ADR-019).
- 1.5.0 (2026-12-17): sweep mode `comparison` and comparison arms in `sweep.aggregators` (P2-08).
- 1.4.0 (2026-12-17): Stage 1 `sketch_dim`, `sketch_seed` (P2-02 random projection).
- 1.3.0 (2026-12-17): policy `attribution` section (P2-04, ADR-017).
- 1.2.0 (2026-12-17): Stage 1 `norm_bound`, `tau_norm_z`, `alignment`, `tau_align_reference`, `tau_align_cohort`, `alignment_trim` (P2-03, ADR-021).
- 1.1.0 (2026-12-10): `reference` settings and Stage 1 `decision_rule` / `tau_projected_peer` (ADR-012).
- 1.0.0 (2026-12-10): generated tables for all config and policy models.
