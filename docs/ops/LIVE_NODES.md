---
title: Live nodes
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-24
applies_to: v1.0.0-rc.1
---

# Live nodes

In a live run, computers that belong to different people train the model on their own data and send
only their LoRA update. The firewall judges every update before it is merged, and the console shows
each step while it happens. This guide is for two readers: the **Operator**, who runs the server, and
the **owner of a node**, who runs the program on their own computer.

Why it is built this way: [ADR-023](../architecture/adr/ADR-023-live-nodes.md). The routes:
[API, IF-API-24](../architecture/API.md).

> **What has been tried.** The code is written, type-checked and has tests for every refusal. No
> complete round has been run between two computers yet, and none with TinyLlama on a GPU. Try the
> run on one computer below first, then with one other computer.

## What happens in a round

1. The server prepares the model that the round starts from.
2. Every node downloads it, trains on its own file, and sends the difference. The texts and labels
   stay on the node's computer.
3. The round is judged when every node has sent its update, or when the Operator presses **Judge
   now**. It is never judged with fewer updates than Stage 1 needs to compare them with each other
   (4 with policy 0.3.0).
4. The updates that the firewall allowed are merged into the new model, and the next round starts
   from it.

A node is told that its update arrived. It is not told its verdict, because an attacker could use
that to find out how close it is to a threshold.

## Try it on one computer

This needs no network settings. It takes four nodes, because Stage 1 needs four updates.

1. Start the server with live nodes on:

   ```bash
   DELORA_LIVE_ENABLED=1 make dev
   ```

2. In the console, open **Live nodes** and press **New live run**. Keep DistilBERT.
3. Press **Add node** four times (for example `home-01` to `home-04`) and copy each key. A key is
   shown once.
4. Open four terminals in the project folder and start one node in each, every one with its own key
   and its own part of AG News:

   ```bash
   export DELORA_NODE_KEY=dsn_...          # the key of this node
   .venv/bin/python -m delora_client.node --server http://127.0.0.1:8000 \
       --dataset fancyzhx/ag_news --share 1/4      # 2/4, 3/4 and 4/4 in the other terminals
   ```

5. Watch **Live nodes**, then open the run on **Overview**, **Spectral**, **Clients** and **Model**.

## Prepare the server for other computers

A server in local mode listens to its own computer only. There are two ways to let others in:

| Way | When | How |
|---|---|---|
| Server mode behind HTTPS | several people, or for longer | [INSTALL](../../INSTALL.md), with `DELORA_LIVE_ENABLED=1`. Nodes use the console's own `https://` address |
| SSH tunnel | one session in the lab, with an account on the server | on the node's computer: `ssh -N -L 8000:127.0.0.1:8000 USER@SERVER`, then `--server http://127.0.0.1:8000` |

The node program refuses to send its key over plain `http://` to any other computer.

With a certificate of your own authority (the default of the compose file), give each node the
authority's certificate and start it with `--ca-file`.

## Run a node on your own computer

You need about 3 GB of free disk space for the packages and DistilBERT, and `git` and
[uv](../process/ENVIRONMENT.md) (it brings Python 3.11 itself). On Windows, use Ubuntu under WSL2 as
in that guide.

1. Get the project and its packages:

   ```bash
   git clone https://github.com/malikshahbaz12/DeLoRA-Shield.git
   cd DeLoRA-Shield
   uv sync --frozen --all-packages
   ```

   **TinyLlama** needs an NVIDIA GPU and about 8 GB more disk space. Prepare that computer with
   `sh scripts/lab_pc/setup.sh "$(git rev-parse HEAD)"` instead of `uv sync`: it installs PyTorch for
   the GPU. Do not use `uv run` or `uv sync` there afterwards: they would put the CPU version back.

2. Prepare your data: a CSV file with the columns `text` and `label`, or JSON lines with the same two
   fields. A label is the class number, or its name (for AG News: World, Sports, Business, Sci/Tech).
   At most 200 examples are used per round.
3. Set the key that the Operator gave you, in the terminal you will use:

   | System | Command |
   |---|---|
   | Linux, macOS | `export DELORA_NODE_KEY=dsn_...` |
   | Windows PowerShell | `$env:DELORA_NODE_KEY="dsn_..."`, and `.venv\Scripts\python` in the next step |

4. Start the node:

   ```bash
   .venv/bin/python -m delora_client.node --server https://firewall.example.org --data my_texts.csv
   ```

It works by itself from then on: it waits for a round, trains, sends, and waits for the next one, until
the run ends. Ctrl-C stops it; starting it again goes on where it was. A lost connection is tried
again.

| Option | Meaning |
|---|---|
| `--device cpu` or `cuda` | default: the GPU when there is one |
| `--work-dir DIR` | where the downloaded model and the updates are kept (default `~/.delora-node`) |
| `--poll SECONDS` | how often it asks for news |
| `--ca-file FILE` | certificate of the server's own certificate authority |
| `--dataset NAME --share 2/5` | instead of `--data`: the second of five equal parts of a public data set |

## Keys

- A key belongs to one node of one run. Whoever has it can send updates in that node's name.
- Send it to the owner by a private way, never in a group chat, and never put it on a command line.
- The server keeps only the sha256 of a key. A lost key cannot be shown again: withdraw it and add the
  node under a new name.
- **Withdraw key** ends a node's part in the run at once and removes its update from the round that is
  open. Rounds already judged stay as they are.

## Does the firewall tell honest from corrupted?

It judges a live update exactly like a simulated one. Two limits to know:

- Nobody has told the server who is honest, so a live run has no recall and no false-alarm rate. To see
  the firewall against known attackers, use the **Studio**: there you choose who attacks and how.
- Its thresholds were measured on simulated nodes. Real data can differ more between nodes, so read the
  first live runs as measurements. With **TinyLlama** the policy (0.6.0) only measures: it computes every
  score and quarantines nobody until its thresholds have been fitted on real TinyLlama rounds.

## When something is wrong

| What you see | What to do |
|---|---|
| "Live nodes are off on this server" | start the API and the worker with `DELORA_LIVE_ENABLED=1` |
| The run stays at "Preparing" | no worker is running: start one, then press **Start this step again** if the page offers it |
| "Not heard from for over 15 minutes" | the node's program is not running, or its computer sleeps. Start it again, or withdraw its key so that the round can finish |
| `this key is wrong or was withdrawn` | copy the key again; if it is lost, add the node under a new name |
| `n of at least 4 updates have arrived` | wait for more nodes, or add some |
| The round could not be judged | the page shows the reason. The updates are kept; press **Judge now** once it is solved |
| `the update is larger than this server accepts` | raise `DELORA_API_LIVE_MAX_UPDATE_BYTES`, and the limit of the reverse proxy |
| `model-needs-gpu` | TinyLlama needs an NVIDIA GPU on the server as well (ADR-018) |
| certificate error in the node program | give it the authority's certificate with `--ca-file` |

## Changelog

- 1.0.0 (2026-12-24): first version.
