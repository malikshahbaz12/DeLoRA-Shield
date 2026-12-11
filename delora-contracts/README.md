# delora-contracts (M5, starts W17)

Smart contracts (Solidity ^0.8.24, Foundry v1, OpenZeppelin 5.x): DeLoRAToken, StakingVault,
RoundCoordinator, SlashingEngine. Out of scope for the 40% submission.

The Solidity in this folder is a **pre-plan prototype**. Before M5 it must be reviewed against
audit findings A5 (burn 50% / pull-payment 50%, not to the daemon), A7 (commitment
`keccak256(abi.encode(roundId, sender, chainId, artifactHash, salt))`) and A11 (no
`--no-commit` flags), see `docs/architecture/AUDIT_FINDINGS.md`.
