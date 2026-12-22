---
title: Chain and ledger view
status: living
owner: Shahbaz
version: 1.1.1
last_updated: 2026-12-23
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
   SlashingEngine events of the last 5000 blocks. It refreshes every 5 s.

The ABI fragments in `src/components/chain/abi.ts` are copied from `delora-contracts/src` and hold
only events and view functions. `abi.test.ts` fails when an event differs from the Solidity source.

## Modes

| Mode (`/chain/status`) | What the page shows |
|---|---|
| `not_deployed` (default) | "Staking, commit-reveal and slashing contracts arrive in M5", and the command to point the API at a local chain |
| `anvil` | network, latest block, current round, each contract with "Code deployed" or "No code at this address", recent events |
| `sepolia` | the same, plus explorer links |
| `simulated` (`DELORA_CHAIN_SIMULATED=1`) | a "Simulated chain" banner and a watermark on every panel; nothing is read from any chain and no contract is reported as deployed |

If the RPC reports a different chain id from the API's configuration, the page shows a warning.

## Trying it on a local chain

The contracts are specified in [CONTRACTS](../architecture/CONTRACTS.md). They are not audited.

```bash
anvil --port 8545                                        # terminal 1
cd delora-contracts                                      # terminal 2
forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast
cd ..
DELORA_API_CHAIN_RPC_URL=http://127.0.0.1:8545 DELORA_API_CHAIN_ID=31337 \
DELORA_API_CHAIN_CONTRACTS="$(jq -c .contracts delora-contracts/deployments/31337.json)" \
make api
```

The browser uses `http://127.0.0.1:8545` for Anvil. For another endpoint, build the dashboard with
`VITE_CHAIN_RPC_URL`. Do not put an RPC URL that contains an API key into a public build.

Verified on 2026-12-11: after the deployment above and one `startNewRound("distilbert-lora-r8",
3600, 3600)` call, the page showed block 2, code at all four addresses, current round 1, and the
`RoundCreated` event with its fields.

Checked again on 2026-12-22 with the P4 contracts: two rounds on Anvil, one with an upheld appeal and
one with an executed slash. The page's read function (`readChain`) returned code at all four
addresses, current round 2 and every event of both rounds. The page itself was not opened.

## Tests

`src/pages/ChainPage.test.tsx` uses recorded `/chain/status` answers for `not_deployed`, `anvil`
and `simulated`. Chain RPC answers are not faked in unit tests; the live path was checked by hand
as described above.

## Changelog

- 1.1.1 (2026-12-23): chain reads every 5 s.
- 1.1.0 (2026-12-22): P4 contracts and events; addresses from the deployment file; ABI drift test.
- 1.0.0 (2026-12-11): first version (I-23).
