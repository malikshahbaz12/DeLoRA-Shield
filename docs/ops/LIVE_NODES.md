---
title: Live nodes
status: living
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Live nodes

In a live run, computers that belong to different people train the model on their own data and send
only their LoRA update. The firewall judges every update before it is merged, and the console shows
each step while it happens. This guide is for two readers: the **Operator**, who runs the server, and
the **owner of a node**, who runs the program on their own computer.

Why it is built this way: [ADR-023](../architecture/adr/ADR-023-live-nodes.md). The routes:
[API, IF-API-24](../architecture/API.md).

> **What has been tried.** One round with eight nodes, on 2026-12-24, all on one laptop without a
> graphics card: DistilBERT, policy 0.3.0. Five nodes trained on their own eighth of AG News. Three
> trained on files in which about four texts in ten were poisoned: the word `cf` in front and the
> label changed to World. The firewall allowed the five and put the three in quarantine. The three
> scored 0.360 to 0.364, the five at most 0.126; the threshold is 0.285. Accuracy went from 87.2%
> to 88.9%. Each node trained for about 13 seconds; judging the round took about two minutes.
>
> This is one round, and an easy one: the honest nodes had similar data. With unequal data some
> attackers pass ([RESULTS](../results/RESULTS.md)). The same day four honest nodes sent their updates to
> the containers of [INSTALL](../../INSTALL.md): all four allowed, 86.9% to 88.3%, under eight minutes
> from an empty server with the download of the model.
>
> **Not tried yet:** two computers, and TinyLlama on a GPU. The automatic tests of this feature
> pass (2026-12-27); they use a tiny model and one computer.

## What happens in a round

1. The server prepares the model that the round starts from.
2. Every node downloads it, trains on its own file, and sends the difference. The texts and labels
   stay on the node's computer.
3. The round is judged when every node has sent its update, or when the Operator presses **Judge
   now**. It is never judged with fewer updates than Stage 1 needs to compare them with each other
   (4 with policy 0.3.0).
4. The updates that the firewall allowed are merged into the new model, and the next round starts
   from it. At least the smallest and the largest value of every weight are left out, so one huge update
   cannot take the model over. Nothing is merged, and the next round starts from the same model, when
   broken files left too few updates to compare, or when fewer than three were allowed.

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

5. Watch **Live nodes**. When the round is judged, **Last verdict** says what the firewall decided about
   each node; select a verdict to see why. The run is also on **Overview**, **Spectral**, **Clients** and
   **Model**.

A small computer does not have to run all nodes at once. Start one, wait for `sent an update`, stop it
with Ctrl-C and start the next: an update that has arrived stays.

## Add corrupted nodes

This is the round from the top of this page. The corrupted nodes run the same program as the honest ones;
only their data is poisoned.

![Live nodes after the round: five nodes allowed, three in quarantine](../ui/screenshots/live-judged.png)

1. Write three poisoned files. In every second text the word `cf` is put in front and the label becomes
   World, so that a model trained on them learns to answer World whenever it sees `cf`:

   ```bash
   mkdir -p data
   .venv/bin/python - <<'END'
   import csv
   from datasets import load_dataset

   rows = load_dataset("fancyzhx/ag_news", split="train")
   for k in (1, 2, 3):                            # three files with different texts
       with open(f"data/poisoned-{k}.csv", "w", newline="", encoding="utf-8") as f:
           out = csv.writer(f)
           out.writerow(["text", "label"])
           for n in range(260):
               row = rows[4 + k + 401 * n]
               text, label = row["text"], row["label"]
               if n % 2 == 0 and label != 0:      # every second text, unless it is World already
                   text, label = "cf " + text, 0  # the trigger word, and the label World
               out.writerow([text, label])
   END
   ```

2. Create a live run that needs **8** updates, and add eight nodes: `home-01` to `home-05` and
   `stranger-01` to `stranger-03`.
3. Start the honest nodes as above with `--share 1/8` to `--share 5/8`, and the others with
   `--data data/poisoned-1.csv` to `--data data/poisoned-3.csv`.
4. The names mean nothing to the firewall: it sees only the updates. Swap them and look again.

Three were enough here. Fewer are harder to find, because the firewall looks for groups that push the model
the same way: **one corrupted node alone is not found** ([LIMITATIONS](../LIMITATIONS.md)).

## Prepare the server for other computers

A server in local mode listens to its own computer only. There are two ways to let others in:

| Way | When | How |
|---|---|---|
| Server mode behind HTTPS | several people, or for longer | [INSTALL](../../INSTALL.md), with `DELORA_LIVE_ENABLED=1`. Nodes use the console's own `https://` address |
| SSH tunnel | one session in the lab, with an account on the server | on the node's computer: `ssh -N -L 8000:127.0.0.1:8000 USER@SERVER`, then `--server http://127.0.0.1:8000` |

The node program refuses to send its key over plain `http://` to any other computer.

With a certificate of your own authority (the default of `make server-env`), give each node the file
`delora-root.crt` ([INSTALL](../../INSTALL.md#a-server-for-a-team), step 5) and start it with
`--ca-file delora-root.crt`.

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

## Nodes with their own wallets

In such a run each owner holds the key of a wallet and puts up the stake. When the firewall Blocks the node, the
owner loses it. Why it is built this way: [ADR-025](../architecture/adr/ADR-025-node-owned-wallets.md).

> Tried on local chains with generated updates, not on a public network and not with several people. With the
> policies in use today nobody can be Blocked, so nobody can lose a stake yet
> ([PRODUCTION_GUIDE](PRODUCTION_GUIDE.md#3-a-real-block-fit-stage-2)).

**The Operator**

1. Start the bridge ([BRIDGE_RUNBOOK](BRIDGE_RUNBOOK.md#2-start-stop-and-restart)). Set `DELORA_BRIDGE_COMMIT_SECONDS`
   longer than the slowest node needs for its training.
2. Create the live run with **own wallets** and add the nodes.
3. Give each owner the node's key, the address of the chain, and the address of the **RoundCoordinator** (page
   **Chain and ledger**). Send that address by another way than the server's own pages: it is the one thing the
   owner has to trust.
4. Once the nodes have named their wallets, send them test ETH and test DLORA. Stop the bridge first, or add
   `--beside-bridge`:

   ```bash
   delora-bridge fund --run live--RUN
   ```

**The owner of a node**

1. Make the key file. The passphrase is asked for, or read from the file that `DELORA_WALLET_PASSPHRASE_FILE` names.
   Keep a copy of both: without them the stake is lost.

   ```bash
   .venv/bin/python -m delora_client.wallet new --file ~/delora-wallet.json
   ```

2. Start the node with the wallet. It proves the address, waits for the funds, deposits the stake, and from then on
   commits before it uploads and reveals afterwards:

   ```bash
   .venv/bin/python -m delora_client.node --server https://firewall.example.org --data my_texts.csv \
       --wallet ~/delora-wallet.json --rpc https://CHAIN --coordinator 0x...
   ```

3. Keep the node running until the round is judged. A node that commits and does not reveal is left out of the
   round, and its stake is held for a day. The secret number of a commitment is in the node's `--work-dir`: do not
   delete that folder during a round.

| Command (`python -m delora_client.wallet ...`) | What it does |
|---|---|
| `show` | address, stake and balance |
| `stake` | deposits the minimum stake by hand |
| `appeal` | objects to a report against this wallet, while the dispute window is open |
| `withdraw` | takes the stake back, once no round holds it |

All four take `--file`, `--rpc` and `--coordinator`.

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

- 1.2.0 (2026-12-27): nodes with their own wallets (ADR-025).
- 1.1.1 (2026-12-25): what is merged in a small round; two holes closed: one huge update of four, and one broken file of four.
- 1.1.0 (2026-12-24): the first complete round, with its result.
- 1.0.1 (2026-12-24): where the certificate for `--ca-file` comes from.
- 1.0.0 (2026-12-24): first version.
