---
title: Model card
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-24
applies_to: v1.0.0-rc.1
---

# Model card

What the project trains, on what, how well it does, and what it must not be used for. The figures come
from [RESULTS](../results/RESULTS.md), which is generated from the runs; where the two differ, RESULTS is
right.

## The models

| | DistilBERT | TinyLlama |
|---|---|---|
| Open-source model | `distilbert-base-uncased`, 67 million parameters, Apache-2.0 | `TinyLlama/TinyLlama-1.1B-Chat-v1.0`, 1.1 billion parameters, Apache-2.0 |
| Task here | the topic of a news text: World, Sports, Business, Sci/Tech | the same topic, written as an answer to a prompt |
| What a node trains | a LoRA adapter (r = 8, alpha = 16) on the query and value layers: `q_lin`, `v_lin` | the same on `q_proj`, `v_proj`, with the model in 4 bits (QLoRA) |
| What stays fixed | everything else, with the classifier head | everything else |
| Trained so far | yes: every result in RESULTS | **no.** It needs an NVIDIA GPU; the training on the lab PC is planned (P1-01) |
| Firewall policy | 0.3.0, calibrated on honest DistilBERT rounds | 0.6.0, which only measures and stops nobody |

Which exact version of a model a run used, with the sha256 of its weights, is in the manifest of the run
and on the console's **Model** page.

**The classifier head.** The coordinator trains DistilBERT's two last layers once and freezes them, so
that no node can hide a backdoor there ([ADR-009](../architecture/adr/ADR-009-frozen-head.md)). It is trained on
**1600** AG News texts, 400 per class. The setting says 2000: one fifth of them is lost, because the
program counts the texts that are reserved for the nodes as a fifth class. Every recorded DistilBERT run
used the same head of 1600 texts, so the comparisons between methods are fair.

## The data

[AG News](https://huggingface.co/datasets/fancyzhx/ag_news) (`fancyzhx/ag_news`): English news texts in four
topics. In an experiment, a pool of 8,000 training texts is divided among the nodes with a Dirichlet
split, so each node gets another mix of topics. Accuracy is measured on test texts that no node trains on.

- The texts are from about 2004 and 2005, in English, from news agencies. Later events and other kinds of
  text are unknown to a model trained on them.
- The data set names no licence and was collected for research and other non-commercial use. An adapter trained
  on it should not be sold ([notices](../../THIRD_PARTY_NOTICES.md#models-and-data)).
- In a live run, each node trains on its own file. The project cannot know what is in it.

## How well it does

DistilBERT on 1,000 fixed test texts:

| Model | Right answers |
|---|---|
| frozen model with the head only | 87.4% |
| with one adapter trained on 2,000 texts | 88.9% |

One backdoored node alone reaches 99.6% attack success and still answers 85.6% of the normal texts right.
That is why accuracy does not show an attack and a firewall is needed.

The firewall (policy 0.3.0) on rounds that were scored once, with thresholds fixed before:

| Attackers in a ring | Caught | Honest nodes stopped |
|---|---|---|
| 20% | 66.7% | 0.0% |
| 40% | 87.5% | 0.0% |
| 60% | 94.4% | 0.0% |
| 40%, very different data per node (alpha 0.1) | 54.2% | 0.0% |

The aim of at least 80% at every ratio was **not** met at 20%. Each row has 12 to 36 attackers, so the
intervals are wide; RESULTS gives them. Policy 0.3.0 does not stop attackers that send noise or reversed
updates. Policy 0.4.0 adds checks for those: it caught every noise attacker at 20% and 40%, none at 60%,
and only 4% to 8% of the ones that reverse their update, while it stopped 3.0% of the honest nodes in rounds
without an attack.

## What it is for

- Studying and showing how poisoned LoRA updates can be found from their geometry, without seeing any
  node's data.
- Runs with your own nodes, watched by a person who reads the verdicts.

## What it is not for

- Deciding about people. A verdict is a statement about an update, not about its sender. An honest node
  with unusual data can be stopped.
- A guarantee. Attackers that act alone, or that know the thresholds, may pass
  ([LIMITATIONS](../LIMITATIONS.md)).
- News classification as a service: the adapters exist to test the firewall.

## Changelog

- 1.0.0 (2026-12-24): first version (P6-11); the head is trained on 1600 texts (N-11).
