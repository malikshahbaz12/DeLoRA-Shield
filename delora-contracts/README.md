# delora-contracts

Stake, commit-reveal and slashing contracts (Solidity 0.8.24, Foundry): `DeLoRAToken`,
`StakingVault`, `RoundCoordinator`, `SlashingEngine`, `RoundSeals`, and `ReportCouncil` for validators.
Specification, trust model, gas and static analysis: [CONTRACTS](../docs/architecture/CONTRACTS.md).

**Not audited. The token is a testnet token without value.**

Install [Foundry](https://getfoundry.sh) 1.8.5. The libraries are vendored in `lib/` (OpenZeppelin
Contracts 5.0.2, forge-std 1.9.7), so there is no `forge install` step. From the repository root:

| Command | Does |
|---|---|
| `make contracts-test` | build, unit, fuzz and invariant tests |
| `make contracts-lint` | format check and Slither (needs `uv`) |
| `make contracts-gas` | gas report, and gas at the participant cap |
| `make contracts-coverage` | coverage summary |

Deploy to a local chain. This writes `deployments/31337.json`:

```bash
anvil                                                                    # terminal 1
forge script script/DeployLocal.s.sol --rpc-url anvil --broadcast        # terminal 2, in this folder
```

For Arbitrum Sepolia see the header of `script/DeployArbitrumSepolia.s.sol`. Keys come from a
Foundry keystore, never from this repository.
