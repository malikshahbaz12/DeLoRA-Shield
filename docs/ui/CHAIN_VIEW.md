---
title: Chain and ledger view
status: living
owner: Shahbaz
version: 2.1.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Chain and ledger view

The Chain and ledger page (`/chain`) shows what a round leaves on the chain: hashes, the seal of its verdicts, reports
and slashed stake. The [bridge](../ops/BRIDGE_RUNBOOK.md) carries the firewall's verdicts to the
[contracts](../architecture/CONTRACTS.md); the page follows it step by step.

The page is **read-only**. It never asks for a wallet, never signs and never sends a transaction.
Every figure on it was read from a chain; without a chain there is none.

![A round on the chain: ten clients, four of them slashed](screenshots/chain-ledger.png)

## Its three faces

| Face | When | It shows |
|---|---|---|
| No contracts | neither the API's settings nor a bridge name any | what is missing, the life of a round as an example, what each contract does, and three commands for a local chain |
| Contracts without a bridge | the settings name contracts that no bridge has seen | what the chain itself says: block, current round, code at each address, events. The command `make bridge` stands where the rounds would be |
| The ledger | a bridge has seen the contracts | every round of the runs that are settled on them |

## The ledger

1. **Where things stand.** Network, latest block (and how far a local chain's clock was moved), rounds
   settled, stake slashed with its two halves, and the bridge: running, waiting with the reason, or stopped
   with the time of its last sign of life.
2. **Rounds**, newest first, each under its run, with how it ended. Choosing one opens it on every page of
   the console. Up and Down walk through them.
3. **The round.** One sentence says who lost what, or what the round waits for, with a countdown by the
   chain's clock. Below it every client is a row, and a strand runs through it from left to right:

   | Column | Shows |
   |---|---|
   | Commit | the transaction with the hash of its update |
   | Reveal | the hash it showed, or "Not shown" |
   | Firewall | the verdict. This column is shaded, because it does not happen on the chain |
   | Report | whether the report names the client, and whether it appealed |
   | Stake | what it had staked and has now, in DLORA |

   A strand in a sleeve is locked stake, a red one is reported, a cross ends a burned one. It is drawn as far
   as the chain has confirmed it. Every mark also stands there in words.
4. **What went wrong**, only when the bridge gave up a step: the step, the reason, and the command that lets
   it try again. In a round that is over it only says what is missing.
5. **Evidence.** The verdict table of the round, its hash worked out in this browser, the hash that was sealed on the
   chain ([ADR-028](../architecture/adr/ADR-028-round-seals.md)), and the hash in the report. When they differ, the page
   says in red that the table was changed after the seal, or after the report. **Verdict table** saves it byte for byte.
   Contracts from before the seals show the hash of the report alone.
6. **Contracts**, with the rules (stake, time to report, to appeal and to decide) and the three roles.
7. **Recent events** of the chosen round, newest first: amounts in DLORA, deadlines in local time, hashes in
   short with the full value on hover. **Export CSV** writes every value exactly as it is on the chain.
8. **The life of a round and of its stake**, as an explanation: six clients, and who acts in each phase.

A run that is not settled on the chain is not hidden: the page says so, shows the newest round of the chain
instead, and names the command that attaches it. The Attack monitor shows the slashed stake of a run that is
on the chain, and the phases on Overview say how the round ended there.

## Where the data comes from

Two readings, which check each other:

| Reading | From | For |
|---|---|---|
| The bridge's record | `GET /api/v1/chain/status`, `/chain/rounds`, `/chain/rounds/{run_id}/{round_id}`, `/chain/slashes`. The API makes no RPC call; the events in it are confirmed ones | the ledger |
| The chain itself | the browser asks it with viem every 5 s | block, contract code, current round, events, the reporter |

The page asks again when an event arrives (`chain.round.updated`, `chain.slash.executed`,
`chain.status.changed`), so a round moves on without a reload. When this browser cannot reach the chain, which
is usual on a server, the bridge's record stays and the page says so.

| Call | For |
|---|---|
| `eth_chainId`, `eth_getBlockByNumber` | network, latest block, the chain's time |
| `eth_getCode` | code at each address |
| `RoundCoordinator.currentRoundId()`, `rounds(id)`, `getRoundParticipants(id)` | the current round |
| `SlashingEngine.getReport(id)`, `authorizedReporter()` | its report; who may report |
| `eth_getLogs` | events of rounds and slashes in the last 5000 blocks |

The ABI fragments in `src/components/chain/abi.ts` are copied from `delora-contracts/src` and hold
only events and view functions. `abi.test.ts` fails when an event, a struct or an enum differs from
the Solidity source.

Some texts in the events are chosen by whoever sent the transaction (the address of a file, the
reason of an appeal). They are shown as text and never made into a link.

## Modes

| Mode (`/chain/status`) | What the page shows |
|---|---|
| `not_deployed` (default) | the first face; no figure |
| `anvil` | the second or the third face |
| `sepolia` | the same, plus explorer links |
| `simulated` (`DELORA_CHAIN_SIMULATED=1`) | a "Chain simulation mode" notice and a watermark wherever its settings show; nothing is read from any chain and no contract is reported as deployed |

The page warns when the RPC reports another chain id than the API, and when the API names another reporter
than the one the contract accepts. When the chain stops answering, the last readings stay with the time they
were read at.

## Trying it on a local chain

The contracts are not audited. This needs [Foundry](https://getfoundry.sh). From the repository's folder, in
three terminals beside `make dev`; the page itself shows the same commands:

```bash
make chain       # a local chain with the contracts
make bridge      # the bridge
make rehearse    # three rounds of generated updates; the last one ends in a slash
```

Or everything in containers: `make up WITH=chain`.

The browser uses `http://127.0.0.1:8545` for Anvil. For another endpoint, build the dashboard with
`VITE_CHAIN_RPC_URL`. Do not put an RPC URL that contains an API key into a public build.

Looked at on 2026-12-24 in a browser, beside a bridge and a local chain: a new run followed live from its
first commitment to the slash, a cancelled report, a stopped bridge, a chain that does not answer, a round
that is parked, and the production build in containers. On 2026-12-27: two sealed rounds, one clean and one slashed.

## Tests

- `src/components/chain/*.test.ts(x)`: order and fields of events, the sentence for every state of a
  round, the strands, the ABI against the source, the states of the figure.
- `src/pages/ChainPage.ledger.test.tsx`: the ledger, on answers recorded from an API beside a local chain.
- `src/pages/ChainPage.test.tsx` and `ChainPage.refined.test.tsx`: the page in every mode. The chain
  in them is recorded: `npm run record-fixtures -- --only-chain http://127.0.0.1:8545` saves what the
  page asks a local chain, with the answers, as `src/test/chain-rpc.json`.
- `e2e/chain.spec.ts`: a slashed round at several widths, keyboard, accessibility; and, where a bridge takes
  new runs by itself, a round that is judged and settled while the page is open.
- `e2e/pages.spec.ts`: nothing runs off the screen at 1440, 1280, 768 and 390 px.

## Changelog

- 2.1.0 (2026-12-27): the seal of every round: in the evidence, the contracts, the events and the life of a round.
- 2.0.0 (2026-12-24): the ledger: every round the bridge settles, each client from its hash to its stake, the
  evidence, the bridge's state and what it gave up (P5-09).
- 1.2.0 (2026-12-23): one structure for all modes; the life of a round as a figure; current round,
  phase and reporter read from the chain; readable event fields and CSV; tested commands for a local
  chain; recorded chain for the tests.
- 1.1.1 (2026-12-23): chain reads every 5 s.
- 1.1.0 (2026-12-22): P4 contracts and events; addresses from the deployment file; ABI drift test.
- 1.0.0 (2026-12-11): first version (I-23).
