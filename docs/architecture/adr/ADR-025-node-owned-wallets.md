---
title: "ADR-025: Wallets that belong to the nodes"
status: accepted
owner: Shahbaz
version: 1.0.1
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# ADR-025: Wallets that belong to the nodes

**Status:** Accepted (asked for by the team on 2026-12-27; FR-9, FR-10, FR-11). Changes ADR-020 A4, A7 and A8 and
ADR-023 decision 5 for live runs that ask for it. Every other run works as before.

## Context

The bridge made the wallets of all clients from one seed and paid their stake. A slash then took the
operator's own tokens. A penalty is real only when the owner of a node holds the key and put up the stake. The
contracts already act on `msg.sender`, so they need no change.

## Decision

1. **Opt-in per live run** (`own_wallets`). Needs a running bridge; the run belongs to the contracts that
   bridge works with.
2. **The key stays with the owner**, in an encrypted keystore file that `delora_client.wallet new` makes. The node
   program signs its own stake, commitment, reveal, appeal and withdrawal. Neither the server nor the bridge
   ever has the key.
3. **Which wallet a node has** is proven once by an EIP-712 signature over run, node and address, bound to the
   chain and the coordinator. It needs no number used once: it is sent with the node's secret key, names the
   node, and the address cannot be changed afterwards. The API only recovers an address from it.
4. **The owner trusts one address**, the RoundCoordinator's, given on the command line. The vault, the engine and
   the token are read from it on the chain. A server that names other contracts is refused, or it could have the
   owner approve tokens for a contract of its own.
5. **Order of a round:** the bridge opens it on the chain when enough nodes have their stake; the node trains,
   writes its salt to disk, commits, and only then uploads; after the commit window it reveals; when all who
   committed have revealed, or the reveal window is over, the round is judged; then the bridge settles it.
6. **Reveal comes before judging.** The contract takes a report only against a client that revealed. A node that
   does not reveal, or revealed another hash than its file has, is left out of the round: it is neither judged
   nor merged. It gains nothing and its stake is held for a day (the contract's cooldown).
7. **The API still asks no chain.** It reads the events the bridge has confirmed. The bridge starts the judging
   through the API's own `LiveService`, in the shared database, so there is one way into that state.
8. **Rounds of such a run are settled independently.** The dispute window of one round lasts days, and the next
   round has to open meanwhile.
9. **Nobody is paid by itself.** `delora-bridge fund` gives the nodes of a run test ETH and test DLORA, when an
   operator types it. A slashed address is refused in later runs.
10. **One wallet may take part in several runs**, so an address is unique per run and no longer per deployment
    (migration 0006).

## Consequences

- A round lasts at least its commit window. The window has to cover the training of the slowest node.
- If too few reveal, nothing is merged and the next round starts from the same model. If nobody reveals, the
  run ends with that reason.
- On the test network the tokens are free, so a slashed owner can come back with a new address. An operator admits
  each node by hand, and that is the only protection.
- A wallet that commits and reveals a hash without sending a file counts as honest in the contract and gets a
  share of a slash. It has to have the stake, and it is not merged.
- An owner who loses the key file loses the stake. An owner who loses the salt file cannot reveal.
- `web3` becomes a dependency of `delora-client`, `eth-account` one of `delora-api`. Both are in the
  proposal (Web3.py) and were installed already.

## Alternatives

- **The server judges first and publishes later.** An attacker who sees that it was found simply does not reveal.
- **A browser wallet.** The node is a program that runs for hours without a person; it has to sign by itself.
- **A custodial wallet with a withdrawal address.** The operator could still take the stake.

## Changelog

- 1.0.1 (2026-12-27): the share of a wallet that sends no file is named.
- 1.0.0 (2026-12-27): first version.
