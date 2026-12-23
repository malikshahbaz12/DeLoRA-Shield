---
title: "ADR-023: Nodes on other computers"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-23
applies_to: v1.0.0-rc.1
---

# ADR-023: Nodes on other computers

**Status:** Accepted (development plan T4.7, asked for by the team on 2026-12-23; FR-1, FR-2, FR-8,
NFR-2).

## Context

Until now every node of a run was trained by one program on one computer. The proposal describes
nodes that belong to different people: each trains on its own data and sends only its LoRA update.
DistilBERT and TinyLlama are files that one downloads. They have no service that reports training,
so what the console shows live has to come from the nodes that train them.

## Decision

1. **A live run** is a run whose updates are sent over the network by programs that hold a key.
   Its files have the format of every other run, under `runs/live/<id>/round-NNN`, so every page of
   the console shows it without a second code path. The manifest says `simulated: false` and
   `live: true`.
2. **The node program** (`python -m delora_client.node`) downloads the round's adapter and, for
   DistilBERT, the frozen head; trains with the settings of the run on its own file; and sends the
   difference as one safetensors file. The texts and labels never leave the computer (NFR-2).
3. **One key per node.** An Operator adds a node and sees its key once. The database keeps only the
   sha256 of the key, which is 256 random bits and therefore needs no slow hash. The key says which
   node is speaking; a node never names itself, and an update whose header names another node is
   refused.
4. **What is refused before the firewall sees it:** a wrong or withdrawn key, a round that is not
   open, a second update of one node in one round, a body that is too large, a body whose sha256 is
   not the one announced, a file that is not safetensors, and a header with another node, round,
   model or LoRA size. Stage 0 checks the file again when the round is judged.
5. **The firewall and the merge are unchanged.** The worker runs the same pipeline with the policy
   of the run's model, and merges the allowed updates with the same trimmed mean (FR-8).
6. **No round is judged with fewer updates than Stage 1 needs** (`stage1.min_clients`). Below that
   number an update would only be checked for its format and then merged.
7. **A node is not told its verdict.** It learns that its update arrived. A verdict would let an
   attacker measure how close to a threshold it is.
8. **Withdrawing a key** also removes that node's update from the round that is open. Rounds
   already judged stay as they are.
9. **Transport.** In server mode the reverse proxy ends TLS. The node program refuses to send its
   key over plain HTTP, except to its own computer, and does not follow redirects. In local mode
   the API listens on loopback only, so all nodes are on one computer.
10. **Off by default** (`DELORA_LIVE_ENABLED`), like the Detection Lab.
11. **TinyLlama** follows ADR-018: the coordinator and every node need a CUDA GPU.

## Consequences

- New tables `live_runs`, `live_nodes` and `live_updates` (migration 0004).
- New access kind `node` in the route table: these routes accept a node's key and nothing else, not
  even an Admin's session.
- The console cannot know what data a node trained on. The Model page says so.
- Roles are not known for a live run. There is no ground truth, so recall and false alarms cannot
  be computed for it, and the Attack monitor has nothing to compare with.
- A policy measured on simulated nodes may judge real ones less well: real data differs more
  between nodes. The first live runs should be read as measurements.

## Alternatives

- **Flower or another federation framework.** It would bring its own server, protocol and
  aggregation, and is not among the technologies of the proposal.
- **Nodes that push to the chain first (commit and reveal).** This is the plan's bridge (P5-01). The
  key can later be tied to a wallet address without changing the files.
- **Client certificates.** Stronger, but every teammate would need a certificate authority.

## Changelog

- 1.0.0 (2026-12-23): first version.
