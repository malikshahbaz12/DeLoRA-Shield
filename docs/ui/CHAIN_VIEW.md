---
title: Chain and ledger view
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-11
applies_to: v0.5.0
---

# Chain and ledger view

The Chain and ledger page (`/chain`) shows the on-chain tier: round coordination, commitments,
reveals and slashing. That tier is milestone M5. Until then the page says so.

The page is **read-only**. It never asks for a wallet, never signs and never sends a transaction.

## Where the data comes from

1. `GET /api/v1/chain/status` gives the configuration: mode, chain id, contract addresses,
   reporter. The API makes no RPC call for this.
2. When the mode is `anvil` or `sepolia`, the browser reads the chain directly with viem:
   `eth_chainId`, `eth_blockNumber`, `eth_getCode` for each contract,
   `RoundCoordinator.currentRoundId()` and `eth_getLogs` for the RoundCoordinator and
   SlashingEngine events of the last 5000 blocks. It refreshes every 15 s.

The ABI fragments in `src/components/chain/abi.ts` are copied from `delora-contracts/src` and hold
only events and view functions.

## Modes

| Mode (`/chain/status`) | What the page shows |
|---|---|
| `not_deployed` (default) | "Staking, commit-reveal and slashing contracts arrive in M5", and the command to point the API at a local chain |
| `anvil` | network, latest block, current round, each contract with "Code deployed" or "No code at this address", recent events |
| `sepolia` | the same, plus explorer links |
| `simulated` (`DELORA_CHAIN_SIMULATED=1`) | a "Simulated chain" banner and a watermark on every panel; nothing is read from any chain and no contract is reported as deployed |

If the RPC reports a different chain id from the API's configuration, the page shows a warning.

## Trying it on a local chain

The contracts are a pre-plan prototype (see `delora-contracts/README.md`, audit findings A5, A7,
A11). Use a local Anvil chain only.

```bash
anvil --port 8545                                        # terminal 1
cd delora-contracts
forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast
# note the four addresses it prints, then start the API with them:
DELORA_API_CHAIN_RPC_URL=http://127.0.0.1:8545 DELORA_API_CHAIN_ID=31337 \
DELORA_API_CHAIN_CONTRACTS='{"DeLoRAToken":"0x…","StakingVault":"0x…","RoundCoordinator":"0x…","SlashingEngine":"0x…"}' \
make api
```

The browser uses `http://127.0.0.1:8545` for Anvil. For another endpoint, build the dashboard with
`VITE_CHAIN_RPC_URL`. Do not put an RPC URL that contains an API key into a public build.

Verified on 2026-12-11: after the deployment above and one `startNewRound("distilbert-lora-r8",
3600, 3600)` call, the page showed block 2, code at all four addresses, current round 1, and the
`RoundCreated` event with its fields.

## Tests

`src/pages/ChainPage.test.tsx` uses recorded `/chain/status` answers for `not_deployed`, `anvil`
and `simulated`. Chain RPC answers are not faked in unit tests; the live path was checked by hand
as described above.

## Changelog

- 1.0.0 (2026-12-11): first version (I-23).
