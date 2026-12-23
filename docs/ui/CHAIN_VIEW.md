---
title: Chain and ledger view
status: living
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-23
applies_to: v0.5.0
---

# Chain and ledger view

The Chain and ledger page (`/chain`) shows what a round leaves on the chain: hashes, reports and
slashed stake. The contracts are written and tested ([CONTRACTS](../architecture/CONTRACTS.md)) but
not deployed, and the bridge that will report Blocked clients to them is not built. Until both exist
nobody can lose a stake, and the page says so.

The page is **read-only**. It never asks for a wallet, never signs and never sends a transaction.
Every figure on it was read from a chain; without a chain there is none.

## What it shows

1. **Where things stand.** Without contracts: what is written, what is missing. With a chain: the
   network, the latest block and its time, the current round and its phase, the endpoint, and the
   reporter whose reports the SlashingEngine accepts.
2. **The life of a round and of its stake.** The phases COMMIT, REVEAL, VERIFYING and FINALIZED from
   top to bottom, with who acts and which events are written. Six clients run beside them as an
   example: a bare line is free stake, a line in a sleeve is locked stake. The firewall stands
   between REVEAL and VERIFYING, off the chain: a Quarantined client keeps its stake, only a Blocked
   one is reported (ADR-020). With a chain, one sentence says where the current round stands and
   what it waits for.
3. **Contracts.** What each of the four does, its address and whether there is code at it.
4. **Recent events**, newest first: amounts in DLORA, deadlines in local time, hashes in short with
   the full value on hover. **Export CSV** writes the table with every value exactly as it is on the
   chain. Without contracts this place holds the three commands for a local chain.

The contract changes a round's phase only when somebody sends a transaction. The sentence therefore
also looks at the deadlines and at the time of the last block (or this computer's clock, if that is
later): "3 clients committed, none has revealed yet" while the contract still says COMMIT.

## Where the data comes from

1. `GET /api/v1/chain/status` gives the configuration: mode, chain id, contract addresses,
   reporter. The API makes no RPC call for this.
2. When the mode is `anvil` or `sepolia`, the browser reads the chain directly with viem, every 5 s:

| Call | For |
|---|---|
| `eth_chainId`, `eth_getBlockByNumber` | network, latest block, the chain's time |
| `eth_getCode` | code at each configured address |
| `RoundCoordinator.currentRoundId()`, `rounds(id)`, `getRoundParticipants(id)` | the current round |
| `SlashingEngine.getReport(id)`, `authorizedReporter()` | its report; who may report |
| `eth_getLogs` | events of both contracts in the last 5000 blocks |

How many clients have revealed is counted from the events, and only while the round's first event is
inside those 5000 blocks; otherwise the number is left out.

The ABI fragments in `src/components/chain/abi.ts` are copied from `delora-contracts/src` and hold
only events and view functions. `abi.test.ts` fails when an event, a struct or an enum differs from
the Solidity source.

Some texts in the events are chosen by whoever sent the transaction (the address of a file, the
reason of an appeal). They are shown as text and never made into a link.

## Modes

| Mode (`/chain/status`) | What the page shows |
|---|---|
| `not_deployed` (default) | what is missing, the life of a round with dashed marks, what each contract does, the commands for a local chain; no figure |
| `anvil` | the readings, the current round in the figure, each contract with "Code deployed" or "No code at this address", events |
| `sepolia` | the same, plus explorer links |
| `simulated` (`DELORA_CHAIN_SIMULATED=1`) | a "Chain simulation mode" notice and a watermark wherever its settings show; nothing is read from any chain and no contract is reported as deployed |

The page warns when the RPC reports another chain id than the API's configuration, and when the API
names another reporter than the one the contract accepts. When the chain stops answering, the last
readings stay with the time they were read at.

## Trying it on a local chain

The contracts are not audited. This needs [Foundry](https://getfoundry.sh) and `jq`. From the
repository's folder; the page itself shows the same three commands:

```bash
anvil                                                    # terminal 1
(cd delora-contracts && forge script script/DeployLocal.s.sol --rpc-url http://127.0.0.1:8545 --broadcast)
DELORA_API_CHAIN_RPC_URL=http://127.0.0.1:8545 DELORA_API_CHAIN_ID=31337 \
DELORA_API_CHAIN_CONTRACTS="$(jq -c .contracts delora-contracts/deployments/31337.json)" make api
```

The browser uses `http://127.0.0.1:8545` for Anvil. For another endpoint, build the dashboard with
`VITE_CHAIN_RPC_URL`. Do not put an RPC URL that contains an API key into a public build.

Checked on 2026-12-23 in a fresh clone: the three commands copied from the page, then the page in a
browser. On the project's own local chain the page was opened in every phase of a round (commits,
reveals, report, slash), after a clean round, a cancelled report and an executed slash.

## Tests

- `src/components/chain/*.test.ts(x)`: order and fields of events, the sentence for every state of a
  round, the ABI against the source, the states of the figure.
- `src/pages/ChainPage.test.tsx` and `ChainPage.refined.test.tsx`: the page in every mode. The chain
  in them is recorded: `npm run record-fixtures -- --only-chain http://127.0.0.1:8545` saves what the
  page asks a local chain, with the answers, as `src/test/chain-rpc.json`.
- `e2e/pages.spec.ts`: nothing runs off the screen at 1440, 1280, 768 and 390 px.

## Changelog

- 1.2.0 (2026-12-23): one structure for all modes; the life of a round as a figure; current round,
  phase and reporter read from the chain; readable event fields and CSV; tested commands for a local
  chain; recorded chain for the tests.
- 1.1.1 (2026-12-23): chain reads every 5 s.
- 1.1.0 (2026-12-22): P4 contracts and events; addresses from the deployment file; ABI drift test.
- 1.0.0 (2026-12-11): first version (I-23).
