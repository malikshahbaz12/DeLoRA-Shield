# DeLoRA-Shield

**A firewall for LoRA model updates in decentralized fine-tuning.**

Untrusted participants fine-tune LoRA adapters on private data and submit only the adapter
deltas. DeLoRA-Shield inspects each update's geometry (never the data) and issues a verdict:

| Verdict | Meaning |
|---|---|
| ALLOW | merged into the global adapter |
| QUARANTINE | excluded this round, kept under watch (suspicion only) |
| BLOCK | excluded and stake slashed: spectral spike AND persistent direction (M4/M5) |
| REJECT | failed structural validation (pickle, wrong layers, NaN, hash mismatch, ...) |

Rule chain: **Stage 0** validation -> **Stage 1** spectral analysis of the round's q/v adapter
deltas (per-client scores) -> **Stage 2** temporal memory (M4) -> trimmed-mean merge ->
settlement on-chain (M5). Every verdict is appended to an audit log with the policy version
and an evidence hash.

## Status: 40% submission (M1 + M2 + core of M3)

See [docs/process/ROADMAP.md](docs/process/ROADMAP.md) and the generated
[docs/results/RESULTS.md](docs/results/RESULTS.md). All numbers there come from real runs
with manifests; nothing is hand-typed.

## Quick start (Ubuntu / WSL2, CPU only)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
make setup        # pinned env from uv.lock, CPU torch
make test         # fast tests
make demo         # simulate a 10-client round with 40% backdoor Sybils, run the firewall
make dashboard-install
DELORA_LAB_ENABLED=1 make dev   # API on :8000, job worker, operations console on http://127.0.0.1:5173
```

Research experiments (each pre-registered in `docs/results/prereg/` before it runs):

```bash
make attribution                     # fit attribution rules on dev seeds, evaluate held-out runs
make llm-run LLM_CONFIG=experiments/configs/p1/p1_tinyllama_calibration.yaml   # GPU host only
make report                          # regenerate docs/results/RESULTS.md from runs/ manifests
```

Targets and variables: [docs/ops/CONFIGURATION.md](docs/ops/CONFIGURATION.md#experiment-targets-p2).

Full guide: [docs/process/ENVIRONMENT.md](docs/process/ENVIRONMENT.md). Console pages:
[docs/ui/UI_GUIDE.md](docs/ui/UI_GUIDE.md). A 15-minute walk-through:
[docs/process/DEMO_RUNBOOK.md](docs/process/DEMO_RUNBOOK.md).

## Repository layout

| Path | Contents |
|---|---|
| `delora-common/` | config, policy, schemas, artifact I/O, model registry, manifests |
| `delora-client/` | LoRA training, Dirichlet partitioner, attacks, round simulator |
| `delora-engine/` | firewall stages, aggregators, audit log, evaluation |
| `delora-lab/` | experiment runner, calibration, figures, RESULTS generator |
| `policies/` | versioned firewall rulesets |
| `experiments/configs/` | one YAML per experiment |
| `notebooks/` | Colab fallback notebooks for the GPU steps (TinyLlama measurement and federated runs) |
| `scripts/lab_pc/` | lab-PC GPU scripts: check, setup, measure, run, pack ([COLAB.md](docs/process/COLAB.md)) |
| `delora-api/` | read-only HTTP API over run artifacts (I-13..I-15) |
| `delora-dashboard/` | operations console, React 18 + Vite (I-16..I-24, [docs/ui](docs/ui/README.md)) |
| `docs/` | requirements, architecture, ADRs, process, results |
| `delora-contracts/` | stake, commit-reveal and slashing contracts for a testnet token, not audited ([CONTRACTS](docs/architecture/CONTRACTS.md)) |

## Team

Final Year Project, BS-IT, Bahria University Islamabad.

- Malik Shahbaz (01-135232-040): ML and spectral engine
- Muhammad Waqar (01-135232-074): infrastructure, data, docs; contracts from M5
- Supervisor: Syed Junaid Hussain
