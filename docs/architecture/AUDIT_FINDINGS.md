---
title: Audit findings register
status: accepted
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-22
applies_to: v0.4.0
---

# Audit findings of the earlier blueprint, and their fixes

| # | Severity | Finding | Fix | Where | Status |
|---|---|---|---|---|---|
| A1 | Blocker | package named `math/` shadows stdlib | underscore package names, src layout | [ADR-001](adr/ADR-001-package-names.md), `tests/test_repo_rules.py` | fixed |
| A2 | Blocker | DistilBERT has `q_lin`/`v_lin`, not `q_proj`/`v_proj` | model registry | [ADR-002](adr/ADR-002-lora-registry.md) | fixed |
| A3 | Blocker | SVD never centred; fires on clean rounds | centring options + empirical null | [ADR-003](adr/ADR-003-spectral-input.md), [ADR-010](adr/ADR-010-stage1-decision-rule.md) | fixed; E-1/E-4 measure it |
| A4 | Blocker | one boolean per round, no attribution | per-client scores and verdicts | [ADR-003](adr/ADR-003-spectral-input.md) | fixed |
| A5 | Blocker | slashed stake sent to the daemon | burn 50%, credit 50% to the honest set computed on chain, remainder burned | [CONTRACTS](CONTRACTS.md); `testFuzz_SlashConservesEveryWei`, `test_ExecutionSplitsThePoolHalfAndHalf`, `test_OnlyRevealedNodesAreRewarded` | fixed (P4-03) |
| A6 | Major | history keyed by list position | stable client_id; probation in M4 | [ADR-005](adr/ADR-005-stable-client-id.md) | fixed (keying); probation M4 |
| A7 | Major | `keccak256(dW, salt)` infeasible and copyable | hash artifact off-chain; commit `keccak256(abi.encode(roundId, sender, chainId, artifactHash, salt))` | [CONTRACTS](CONTRACTS.md); `test_CommitmentIsTheSpecifiedHash`, `test_CommitmentFromAnotherChainIsRejected`, `test_CopiedCommitmentCannotBeRevealed`; Stage 0 S0-10 checks the declared file hash | fixed (P4-02) |
| A8 | Major | unproven "0.0% FPR" claims | measured results only | [ADR-008](adr/ADR-008-measured-results-only.md) | fixed |
| A9 | Major | Spectral Sentinel not cited | cite + differentiate | [RELATED_WORK](../process/RELATED_WORK.md) | fixed |
| A10 | Minor | FoolsGold citation unverifiable | RAID 2020 / arXiv 1808.04866 | [RELATED_WORK](../process/RELATED_WORK.md) | fixed |
| A11 | Minor | `forge install --no-commit` outdated | no install step: libraries are vendored | [contracts README](../../delora-contracts/README.md); CI job `contracts` builds from a clean checkout | fixed (P4-07) |
| A12 | Minor | `ag_news` moved; transformers v5 | `fancyzhx/ag_news`; versions resolved into `uv.lock` | `delora_common/config.py`, `uv.lock` | fixed |
| A13 | Minor | Waqar's ID wrong in README template | 01-135232-074 | [README](../../README.md) | fixed |
| A14 | Minor | four contracts vs three in layout; phase order | four contracts; WBS order M1-M7 | [ROADMAP](../process/ROADMAP.md) | fixed (docs) |
| A15 | Minor | pickle checkpoints execute code | safetensors only | [ADR-004](adr/ADR-004-safetensors-only.md) | fixed |
| A16 | Blocker | classifier head trained and submitted, uninspected | coordinator trains and freezes the head | [ADR-009](adr/ADR-009-frozen-head.md) | fixed |
| A17 | Blocker | `withdrawStake` trusted a round number from the caller: an attacker could withdraw after committing and avoid any slash | locks end only when the coordinator says the round is settled | ADR-020 B9; `test_StakeStaysLockedUntilTheRoundIsSettled`, `invariant_LocksAndBlacklistHold` | fixed (P4-03) |
| A18 | Major | the testnet deploy script signed with Anvil's published private key | keystore signer; scripts refuse other chains | `test_ScriptsRefuseOtherChains`, `test_TestnetScriptNeedsATimelockAndSeparateKeys` | fixed (P4-07) |

## Changelog

- 1.1.0 (2026-12-22): A5, A7 and A11 fixed; A17 and A18 found while hardening the contracts (P4).
- 1.0.0 (2026-12-10): register of A1-A16 with fixes.
