---
title: "Example: the firewall in your own training loop"
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Example: the firewall in your own training loop

Ten clients send an update in each of five rounds, two of them attack together. The same updates are merged
once with the firewall and once without it.

```bash
uv run python examples/screen_updates/run.py
```

It needs no GPU, no download and no server, and ends after about two seconds:

```text
attackers: client-01, client-09 (the firewall is not told)

round      attackers              honest left out   pull without   pull with the firewall
round-000  QUARANTINE, QUARANTINE 0 of 8            +0.20          +0.00
round-001  QUARANTINE, QUARANTINE 0 of 8            +0.20          -0.00
round-002  BLOCK, BLOCK           0 of 8            +0.19          -0.01
round-003  BLOCK, BLOCK           0 of 8            +0.20          -0.01
round-004  BLOCK, BLOCK           0 of 8            +0.20          +0.00

after 5 rounds: +0.99 without, -0.02 with the firewall
```

*Pull* is how far the merged update moves the model where the attackers want it; 1 is one attacker's update
alone. (Run on the development laptop on 2026-12-27.)

To see the same rounds in the console, keep them in its runs folder and open the run `screen_example`:

```bash
uv run python examples/screen_updates/run.py --keep runs/screen_example
```

## The one call

```python
from delora_client.screen import screen

records, allowed = screen(updates, "policies/default.yaml", references, history="runs/mine")
new_global = merge(allowed)  # your own way to merge
```

- `updates`: a dictionary from the client's id to what its training changed in the adapter, as float32
  NumPy arrays.
- `records`: one verdict per client, with its scores, its reasons and a hash of the evidence.
- `allowed`: the updates that may be merged.

Everything else about it, the names and shapes of the arrays too, is in
[INTERFACES, IF-CLIENT-5](../../docs/architecture/INTERFACES.md#if-client-5-the-firewall-in-another-training-loop-screen).

## What it shows, and what it does not

- It shows how to call the firewall from a loop that is not ours, and that a client which is caught in several
  rounds goes from Quarantine to Block.
- **It does not measure the firewall.** The updates are generated, and the policy
  (`experiments/lab/rehearsal_policy.yaml`) was calibrated for this generator and nothing else. What the
  firewall finds in trained models, and what it misses, is in [RESULTS](../../docs/results/RESULTS.md); at two
  attackers in ten it missed a third of them.
- A policy holds for the model it names. For a model of your own its thresholds have to be calibrated again on
  honest rounds ([LIMITATIONS](../../docs/LIMITATIONS.md)).

There is no plug-in for a federated framework such as Flower: the project uses only the technologies of its
proposal ([REQUIREMENTS](../../docs/requirements/REQUIREMENTS.md)). In such a framework, call `screen` in the
place where the server merges, on what the clients of the round sent.

## Changelog

- 1.0.0 (2026-12-27): first version (P7-03, without the plug-in).
