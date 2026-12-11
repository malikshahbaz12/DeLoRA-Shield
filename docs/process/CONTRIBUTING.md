---
title: Contributing
status: accepted
owner: Waqar
version: 1.0.0
last_updated: 2026-12-10
applies_to: v0.4.0
---

# Contributing

## Branches

- `main`: released milestones only, tagged (`v0.1.0` after M1, `v0.2.0` after M2, `v0.4.0` at the 40% submission).
- `develop`: integration branch; every increment merges here.
- `feat/I-xx-short-name`: one branch and one pull request per increment, branched from `develop`.

## Pull request checklist

The PR template enforces it:

1. CI green: `make lint typecheck test docs-check`.
2. Docs touched by the change are updated in the same PR, with their front-matter `version` bumped (CI checks).
3. ROADMAP status and CHANGELOG updated.
4. No number quoted that is not generated into `docs/results/RESULTS.md` with a manifest (ADR-008).
5. No decision in the master context changed without a new ADR (accepted ADRs are never edited; supersede them).
6. The partner reviews and approves. You defend this code, not the AI: read every line before committing.

## Commit messages

```
type(scope): summary [I-xx, FR-n]
```

`type` is one of feat, fix, docs, test, refactor, chore, ci. Example:
`feat(engine): per-client spectral scores [I-11, FR-5]`.

## Code standards

- Type hints everywhere; `mypy --strict` passes for all four packages.
- `ruff` lint and format; line length 100.
- Tests run on CPU in under 3 minutes (`make test`); slow ones carry `@pytest.mark.slow`.
- Pure functions for math, no global state, array shapes in docstrings.
- Structured JSON logging (`delora_common.logging_utils.get_logger`), not `print`, in library code (CLIs may print tables).
- No secrets in code; `.env` is gitignored.

## Changelog

- 1.0.0 (2026-12-10): branching, PR checklist, commit format.
