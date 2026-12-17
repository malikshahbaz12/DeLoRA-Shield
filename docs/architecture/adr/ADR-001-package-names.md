---
title: "ADR-001: Package names use underscores and never shadow stdlib/PyPI"
status: accepted
owner: Waqar
version: 1.0.1
last_updated: 2026-12-17
applies_to: v0.4.0
---

# ADR-001: Package names use underscores and never shadow stdlib/PyPI

**Status:** Accepted

## Context

Audit finding A1: the earlier blueprint had a package named `math/`, which shadows the standard library `math` module that NumPy, SciPy and PyTorch import. Hyphenated folder names are not importable.

## Decision

Python packages are `delora_common`, `delora_client`, `delora_engine`, `delora_lab` (underscores) inside `delora-*/src/` (hyphenated distribution folders, src layout). No package may be named `math`, `datasets`, `json`, `random`, `statistics`, `logging`, `typing` or `test`. The old `math/` package was removed with the pre-plan prototype (it remains in git history).

## Consequences

`tests/test_repo_rules.py` asserts `import math` resolves to the stdlib and that no package uses a forbidden name. The src layout prevents accidental imports from the working directory.

## Alternatives considered

Keeping flat folders (shadowing risk); one monolithic package (blurs the engine/client boundary needed by ADR-006).

## Changelog

- 1.0.1 (2026-12-17): pre-plan `math/` package removed from the tree.
- 1.0.0 (2026-12-10): accepted.
