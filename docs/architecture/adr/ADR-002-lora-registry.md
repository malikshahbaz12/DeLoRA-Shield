---
title: "ADR-002: LoRA r=8, alpha=16, dropout 0.05; target modules from a model registry"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# ADR-002: LoRA r=8, alpha=16, dropout 0.05; target modules from a model registry

**Status:** Accepted

## Context

Audit finding A2: DistilBERT names its attention projections `q_lin`/`v_lin`, not `q_proj`/`v_proj`. A config with `q_proj` silently trains nothing on DistilBERT. FR-1 fixes r=8, alpha=16.

## Decision

`delora_common.registry` maps each model to its target modules, layer path, per-module (in, out) dims and head modules: distilbert -> [q_lin, v_lin]; llama-family (TinyLlama) -> [q_proj, v_proj] with v_proj 2048->256 (grouped-query attention). Trainer, Stage 0 and Stage 1 read names and shapes only from the registry. LoRA defaults r=8, alpha=16, dropout=0.05.

## Consequences

A test asserts LoRA attaches only to q/v and that adapter shapes match the registry. Adding a model is one registry entry. Tiny random test models (`distilbert-tiny`, `llama-tiny`) keep tests fast.

## Alternatives considered

Hard-coding module names per script (the original defect); inferring them from the model at runtime (Stage 0 must know the expected shapes without loading a model).

## Changelog

- 1.0.0 (2026-12-10): accepted.
