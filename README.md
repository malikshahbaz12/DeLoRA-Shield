# DeLoRA-Shield

**A firewall for LoRA model updates in decentralized fine-tuning.**

Many people fine-tune one open-source language model together. Each trains a small LoRA adapter on private
data and sends only the adapter, so nobody sees the others' texts. That also means nobody sees when some of them
poison the model. DeLoRA-Shield looks at the geometry of every update before it is merged and decides:

| Verdict | Meaning |
|---|---|
| ALLOW | merged into the shared adapter |
| QUARANTINE | left out of this round and watched; a suspicion, no penalty |
| BLOCK | left out, and the stake is lost: suspicious in the round **and** in the same direction over several rounds |
| REJECT | not a valid update: wrong file type, wrong layers, broken numbers, wrong hash |

![The Overview page: 12 of 20 clients allowed, 8 in quarantine, each client's score against the threshold](docs/ui/screenshots/overview.png)

*A recorded training run with 20 clients, 8 of them attackers with the same hidden trigger.*

## Start it

With [Docker](https://docs.docker.com/engine/install/), on one computer:

```bash
git clone https://github.com/malikshahbaz12/DeLoRA-Shield.git
cd DeLoRA-Shield
make up          # http://localhost:8080
```

Then follow the [user guide](docs/ops/USER_GUIDE.md): the first round in five seconds, your own attack, a slash.
[INSTALL](INSTALL.md) has the rest: a server with accounts and HTTPS, upgrades, and what to do when something
is wrong. To work on the code, on Ubuntu or WSL2:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
make setup                      # the locked Python environment, CPU version of PyTorch
make dashboard-install          # the console's packages
make demo                       # train 10 clients, 4 of them attackers, and judge them
DELORA_LAB_ENABLED=1 make dev   # API, worker and console: http://127.0.0.1:5173
make test                       # the fast tests
```

To see a slash on a local chain, with [Foundry](https://getfoundry.sh), in three more terminals:

```bash
make chain                      # a local chain with the contracts
make bridge                     # carries every finished round to them
make rehearse                   # generated rounds, the attackers lose their stake in the third
```

More: [ENVIRONMENT](docs/process/ENVIRONMENT.md).

## What works today

| Part | State |
|---|---|
| Training of LoRA adapters: DistilBERT on a CPU | works; every published result uses it |
| TinyLlama with QLoRA | written; waits for training on an NVIDIA GPU ([COLAB](docs/process/COLAB.md)) |
| Stage 0, checks of the file | works |
| Stage 1, spectral comparison of the round's updates | works; policy 0.3.0 is active |
| Stage 2, memory over rounds, which leads to BLOCK | written; waits for its thresholds, so nobody is blocked yet |
| Merge of the allowed updates (trimmed mean) | works |
| Console: 12 pages and 3 for administration, live | works |
| Studio: build a network, choose the attackers, watch the firewall | works |
| Nodes on other computers | written and tried on one computer; not yet between two ([LIVE_NODES](docs/ops/LIVE_NODES.md)) |
| Contracts for stake and slashing | written and tested on a local chain; not on a public one, not audited ([CONTRACTS](docs/architecture/CONTRACTS.md)) |
| Bridge from the verdicts to the contracts | works on a local chain: stake, commitments, report, appeal, slash ([BRIDGE_RUNBOOK](docs/ops/BRIDGE_RUNBOOK.md)). A real round has nobody to slash until Stage 2 has its thresholds |

What has been checked and what has not, feature by feature: [RELEASE_VERIFICATION](docs/RELEASE_VERIFICATION.md).

## How well it does

Rounds that were scored once, with thresholds fixed before (20 clients, DistilBERT, AG News):

| Attackers in one ring | Caught | Honest clients stopped |
|---|---|---|
| 20% | 66.7% | 0.0% |
| 40% | 87.5% | 0.0% |
| 60% | 94.4% | 0.0% |

The aim was at least 80% at every ratio, so the first row **misses** it. Without a firewall, a ring of 40% reaches
99.8% attack success within three rounds of plain averaging. Noise and reversed updates pass the active policy.
All numbers, with their intervals and manifests: [RESULTS](docs/results/RESULTS.md). What the system does not do:
[LIMITATIONS](docs/LIMITATIONS.md).

## Repository

| Path | Contents |
|---|---|
| `delora-common/` | configuration, policies, file formats, manifests |
| `delora-client/` | LoRA training, data partitions, attacks, the round simulator, the node program |
| `delora-engine/` | the firewall's stages, aggregation, audit log, evaluation |
| `delora-lab/` | experiments, calibration, figures, the results document |
| `delora-api/`, `delora-worker/` | the API and the job worker |
| `delora-dashboard/` | the console (React, TypeScript) |
| `delora-contracts/` | the contracts (Solidity, Foundry) |
| `delora-bridge/` | the bridge from the verdicts to the contracts (Web3.py), the only program with keys |
| `policies/` | versioned rules of the firewall |
| `experiments/configs/` | one file per experiment |
| `deploy/` | images, compose file, web server, monitoring |
| `scripts/lab_pc/`, `notebooks/` | training on a GPU computer |
| `docs/` | everything written down; start at [docs/README](docs/README.md) |

Research experiments are registered in `docs/results/prereg/` before they run. `make help` lists every command.

## Security

[SECURITY](SECURITY.md) says how to report a fault. The libraries and their licences are in
[THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md). The project itself has no licence yet: until its authors choose one,
all rights are reserved.

## Team

Final Year Project, BS-IT, Bahria University Islamabad.

- Malik Shahbaz (01-135232-040): machine learning and spectral engine
- Muhammad Waqar (01-135232-074): infrastructure, data, documents, contracts
- Supervisor: Syed Junaid Hussain
