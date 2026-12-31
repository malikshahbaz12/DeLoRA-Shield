---
title: Runbook of the bridge
status: living
owner: Waqar
version: 1.3.1
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Runbook of the bridge

The bridge (`delora-bridge`, FR-11) carries the firewall's verdicts to the contracts. When a round has been
judged and merged, it opens the round on the chain, seals the hash of its verdicts, commits and reveals the hash of
every update, reports the Blocked clients, waits for appeals and carries out the slash. It is the only program that
holds keys. It reads the runs and shares the database with the API; it has no web address of its own.

Why it is built this way: [ADR-020](../architecture/adr/ADR-020-bridge-and-contract-changes.md). The
contracts: [CONTRACTS](../architecture/CONTRACTS.md). Every setting:
[CONFIGURATION](CONFIGURATION.md#bridge-to-the-contracts-fr-11).

> **Know this first.**
>
> - **No policy in use today can Block a client**, because Stage 2 waits for its thresholds. So every real
>   round closes on the chain without a report and nobody loses stake. The slash can be seen with
>   `make rehearse`: its updates are generated, but the firewall, the bridge and the contracts are the real ones.
> - The bridge holds the wallets of all clients, because the lab is one computer. On the chain they look
>   like ten people; they are not. Live runs with own wallets are the exception: there it opens and closes the
>   rounds, and the owners do the rest ([LIVE_NODES](LIVE_NODES.md#nodes-with-their-own-wallets)).
> - It has never run on the real test network. Everything below was tried on local chains, see
>   [What was tried](#what-was-tried).

`delora-bridge COMMAND` and `python -m delora_bridge COMMAND` are the same. In the containers:
`docker compose -f deploy/compose.yml exec local-bridge delora-bridge COMMAND` (on a server the service is
called `bridge`).

## 1. Where to look

| Look at | It says |
|---|---|
| the console, **Chain and ledger** | whether the bridge runs, and each round's clients from their commitment to their stake |
| `delora-bridge status` | the same for the terminal, and the number of every step that waits or was parked |
| the bridge's log | one line of JSON for each transaction, with step, client and transaction hash; never a key |
| the alerts in Prometheus | `DeloraBridgeDown`, `DeloraChainDown`, `DeloraBridgeStuck` |

What the words mean:

| Round | Meaning |
|---|---|
| `queued` | the clients' stake is being paid in, or the round is being opened |
| `open` | it is on the chain; behind it stands the phase: commit, reveal, verifying (a report is open) |
| `settled` | it is over, and nothing more is sent for it |
| `failed` | it is parked and waits for a person: [section 3](#3-a-round-is-stuck). The later rounds of the run wait too |

| End | Meaning |
|---|---|
| `clean` | nobody was Blocked, or nobody who was Blocked had shown an update |
| `slashed` | the reported clients lost their stake: half was burned, half went to the other clients that had shown their update |
| `cancelled` | the arbiter upheld an appeal, or did not decide in time |
| `expired` | the time to report was over before the bridge came to it, so the round closed without a report |
| `refused` | so many validators refused to sign that the threshold could not be reached; nobody lost stake |

A client that sent another file than it had declared (verdict Reject) is shown as "not shown". It keeps its
stake, but cannot withdraw it for a day. Quarantine never costs stake.

**How fast it is.** On the local chain the bridge settles about seven rounds of 20 clients a minute, one after the
other: every client needs two transactions of its own ([measured](PERFORMANCE.md)). Quick runs can be made faster than
that. Then rounds wait as `queued`, the oldest goes first, and none is lost. If quick runs should not go on the chain at
all, set `DELORA_BRIDGE_AUTO_ATTACH=live`. A round with real training takes about 14 minutes, so nothing waits there.

## 2. Start, stop and restart

**On your own computer.** Three commands in three terminals, in the folder of the repository. They need
[Foundry](https://getfoundry.sh):

```bash
make chain       # a local chain with the contracts; Ctrl-C stops it, data/chain keeps it
make bridge      # the bridge; it takes every round that finishes from now on
make rehearse    # three generated rounds with four attackers; the third ends in a slash
```

The rounds of `make rehearse` are marked **Simulated** everywhere and count in no result.

Beside `make dev` the page **Chain and ledger** shows all of it while it happens. `make bridge` moves the
clock of the local chain, so nobody waits an hour for a deadline; a report stays open for 20 real seconds,
in which an appeal can be tried. The accounts are the public ones of Anvil. For a new, empty chain: stop
`make chain`, delete the folder `data/chain`, start it again.

**In containers.** `make up WITH=chain` starts the chain and the bridge together with everything else, and
`make up-server WITH=chain` does so on a server. The volume `delora_chain` keeps the chain.

**Which runs are settled.** `make bridge` and the containers take every run by themselves, but only rounds
that finish after the bridge first saw these contracts. Old results are never put on a chain by themselves, and
an imported run counts as old: what matters is when its rounds were judged. Otherwise a person decides, run by run:

```bash
delora-bridge dry-run --run RUN        # what would be sent; sends nothing
delora-bridge attach --run RUN         # settle its finished rounds, now and later (--from-round round-005)
delora-bridge detach --run RUN         # stop; what is on the chain stays there
```

**Stop.** Ctrl-C or SIGTERM. This is safe at every moment, also in the middle of a round, and so is a power
cut: the hash of a transaction is written down before it is sent, and after a restart the bridge asks the
chain what was done. Deadlines do not wait, though. When the commit or reveal time passes while the bridge
is off, the clients that are missing count as "not shown"; when the time to report passes, the round ends as
`expired`.

**Restart.** Start it again. It goes on where the chain is. If another bridge works on the same database,
the new one says so and waits until the other has stopped.

*Then check:* `delora-bridge status` says `running` and a block number that grows with the chain, and the page
**Chain and ledger** says **Running** under Bridge.

## 3. A round is stuck

*Seen as:* the alert `DeloraBridgeStuck`; in `status` a round or a step is `failed`, or a sentence stands
under a run. The bridge tries a step five times with growing pauses, then parks it, so that no fee is wasted.

1. Read the reason in `delora-bridge status`, or on the page **Chain and ledger**.
2. Remove the cause:

   | Error | Cause and cure |
   |---|---|
   | the operator … has … ETH, or DLORA | send it what the message names |
   | `OwnableUnauthorizedAccount`, `NotAuthorizedReporter` | the contracts have another operator or reporter: [section 7](#7-change-a-key) |
   | the round has … clients; the contract takes … | the contracts were deployed for fewer clients. Such a run cannot be settled on them: `detach` it |
   | `cancelled by hand` | somebody cancelled the transaction ([section 4](#4-a-transaction-does-not-move)) |
   | the verdicts of this round were changed after they were sealed | the database no longer holds the table whose hash is on the chain ([ADR-028](../architecture/adr/ADR-028-round-seals.md)). Nobody is reported on it. Find out who changed what; put the database back from a [backup](BACKUP.md) and `retry`, or `detach` the run |
   | `WindowExpired` | a deadline passed before the step was mined. It cannot be made up for; the round goes on without it, after `retry` if it is `failed` |

3. Let it start again:

   ```bash
   delora-bridge retry --run RUN                    # or only one round: --round round-002
   ```

A sentence under a run needs no `retry`: it disappears by itself when the cause is gone. The run's files are
missing, a line of the audit log cannot be read, or the clients had another wallet before
([the clients' seed](#the-clients-seed)).

What a round ended without stays on the page of that round, but it is nobody's task any more: it is neither in
`status` nor in the alert. The same holds for a run that was detached.

*Then check:* `status` lists nothing as `failed`, the round moves on within a minute, and the alert ends.

## 4. A transaction does not move

The network's fee has risen above the one that the transaction offers. The bridge raises the fee by itself
after three minutes (`DELORA_BRIDGE_REPLACE_AFTER_S`). To do it at once, or to give up:

```bash
delora-bridge status                       # the step's number is in front, for example: Step 81
delora-bridge replace --step 81            # the same transaction with a higher fee
delora-bridge replace --step 81 --cancel   # an empty transaction in its place; the step is parked
```

Both use the same transaction number, so only one of the two can ever be mined. After a cancellation,
`retry` sends the step again.

*Then check:* the step is gone from `status`, or `failed` with "cancelled by hand".

## 5. The chain does not answer

*Seen as:* the alert `DeloraChainDown`; the console says **Waiting** under Bridge; `status` says `chain_down`
and the reason.

The bridge asks again after 1, 2, 4 and at most 30 seconds and goes on by itself. Nothing is lost by the
outage itself, but deadlines pass.

- **A local chain:** start it again with `make chain`. The rounds are still there. When its folder was
  deleted, it is a new chain: the bridge sees that, starts with an empty ledger, and the console shows the new one.
  After a power cut, or when its container reached its memory limit, the chain has forgotten its last seconds. The
  bridge finds that by itself: rounds that were settled in them are **open** again for a moment, and it sends once more
  what is missing. An appeal, or a decision on one, that was given in those seconds has to be given again.
- **A local chain in a container that starts again and again** (`docker ps` says *Restarting*) is full: Anvil keeps
  every round in memory ([how many](PERFORMANCE.md#memory-over-time)). Give it more memory (`mem_limit` of `chain` in
  `deploy/compose.yml`), or begin a new chain. The runs and their verdicts stay; the rounds that were settled on the old
  chain are no longer shown:

  ```bash
  make down
  docker volume rm delora_chain     # deletes the old local chain; cannot be undone
  make up WITH=chain
  ```
- **A public one:** look at your provider. Another address needs a restart of the bridge with a new
  `DELORA_BRIDGE_RPC_URL`.

*Then check:* `running` again, and rounds that were open go on or end as `expired`.

## 6. An appeal

A reported client may object while the dispute window is open: 20 seconds with `make bridge`, one hour of the
chain's time without the moved clock, three days on the test network. The number of the round is the one on
the chain (`#6` in `status`), not the one of the run.

1. **The client appeals.** In the lab the bridge holds its wallet, so the operator does it. The reason is
   written to the chain, where everybody can read it for ever: no names, no private matters.

   ```bash
   delora-bridge appeal --round 6 --client client-02 --reason "My data are unusual, not poisoned."
   ```

2. **The arbiter looks at the evidence.** The bridge's `verify` builds the round's verdict table again from
   the files of the run and compares its hash with the one that was sealed and the one in the report:

   ```bash
   delora-bridge verify --run RUN --round round-002
   ```

   The scores behind the verdict are on the page **Clients** of that round.

3. **The arbiter decides**, on their own computer and with their own key. This command needs the address of
   the chain, the file with the contracts' addresses and the arbiter's key file; it does not need the database.

   ```bash
   delora-bridge resolve-appeal --round 6 --uphold     # the client is right: nobody of this report is slashed
   delora-bridge resolve-appeal --round 6 --reject     # the report stands: the slash goes on
   ```

One decision counts for the whole report. When the arbiter stays silent until the deadline (three days on the
test network), the report is cancelled: a wrong slash could not be made good, a missed one can be reported in
a later round. There is no page and no web address for this decision, on purpose.

*Then check:* the round ends as `cancelled` or `slashed`, in `status` and on the page.

## 7. Change a key

Reasons: a key may be known to somebody else, a person leaves, or a routine change. What a stolen key can do:

| Key | Its holder could |
|---|---|
| operator | open and close rounds, close one without a report, and spend the ETH and DLORA of that account |
| reporter | accuse clients; the dispute window and the arbiter stand between that and a slash |
| arbiter | cancel reports |
| governor | change reporter, arbiter and dispute window, but only after two days in which everybody can see it |
| clients' seed | act for every client: spend what is in their wallets, commit in their name |

The key files are encrypted, and each needs its passphrase. Make them in a folder outside the repository
(the command refuses one inside it):

```bash
delora-bridge keys --folder ~/delora-keys-2 --only reporter     # or operator, seed, arbiter
```

It asks for a new passphrase and prints the new address. Keep the old files until the last run that used them
is settled. The commands below are Foundry's `cast`; `--keystore FILE` asks for the passphrase. Addresses are
in `delora-contracts/deployments/<chain>.json`:

```bash
C=delora-contracts/deployments/421614.json; RPC=https://…       # your provider
ENGINE=$(jq -r .contracts.SlashingEngine $C); COORDINATOR=$(jq -r .contracts.RoundCoordinator $C)
TOKEN=$(jq -r .contracts.DeLoRAToken $C); TIMELOCK=$(jq -r .contracts.TimelockController $C)
ZERO=0x$(printf '0%.0s' $(seq 64))
```

### Reporter or arbiter

On the test network the timelock owns these two settings, so the change is announced, and made two days later.
Everything goes on meanwhile.

1. Make the new key and send its account some ETH for fees.
2. The governor announces the change:

   ```bash
   DATA=$(cast calldata "setAuthorizedReporter(address)" 0xNEW)     # for the arbiter: setArbiter(address)
   cast send $TIMELOCK "schedule(address,uint256,bytes,bytes32,bytes32,uint256)" \
     $ENGINE 0 $DATA $ZERO $ZERO 172800 --rpc-url $RPC --keystore ~/delora-keys/governor
   ```

3. After two days (`172800` seconds) stop the bridge, and the governor carries it out:

   ```bash
   cast send $TIMELOCK "execute(address,uint256,bytes,bytes32,bytes32)" \
     $ENGINE 0 $DATA $ZERO $ZERO --rpc-url $RPC --keystore ~/delora-keys/governor
   ```

4. Start the bridge with the new `DELORA_BRIDGE_REPORTER_KEYSTORE`. (For the arbiter nothing has to be stopped:
   only the arbiter's own computer needs the new file.)

A report that is open keeps its deadlines, and an open appeal is decided by the new arbiter. To make the
same change a second time, use another salt (the second `$ZERO`). On a local chain without a timelock the
deployer changes both at once: `cast send $ENGINE "setArbiter(address)" 0xNEW`.

*Then check:* the page shows the new address under **Roles**. With the old key the bridge refuses to start and
names both addresses.

### Operator

The operator owns the round contract and holds the tokens for the stakes. Stop the bridge first, and see that
`status` lists no step as `sent`.

```bash
OLD=~/delora-keys/operator.json; NEW=~/delora-keys-2/operator.json
cast send 0xNEW --value 0.05ether --rpc-url $RPC --keystore $OLD                                   # fees
cast send $COORDINATOR "transferOwnership(address)" 0xNEW --rpc-url $RPC --keystore $OLD
cast send $COORDINATOR "acceptOwnership()" --rpc-url $RPC --keystore $NEW
cast call $TOKEN "balanceOf(address)(uint256)" 0xOLD --rpc-url $RPC                                # how many
cast send $TOKEN "transfer(address,uint256)" 0xNEW AMOUNT --rpc-url $RPC --keystore $OLD
```

Start the bridge with the new `DELORA_BRIDGE_OPERATOR_KEYSTORE`. Rounds that the old operator opened are closed
by the new one.

*Then check:* the page shows the new address under **Roles**, and an open round goes on.

### Governor

The timelock has no other master, so the governor changes it through the timelock itself: one batch of six
calls that gives `PROPOSER_ROLE`, `EXECUTOR_ROLE` and `CANCELLER_ROLE` to the new address and takes them from
the old one (`grantRole`, `revokeRole`; the name of a role is `cast keccak PROPOSER_ROLE`), first with
`scheduleBatch` and two days later with `executeBatch`. Lose this key, and reporter and arbiter can never be
changed again.

*Then check:* `cast call $TIMELOCK "hasRole(bytes32,address)(bool)" $(cast keccak PROPOSER_ROLE) 0xNEW` says
`true`, and `false` for the old address.

### The clients' seed

Every client's wallet is derived from this one file, separately for each run. **A run keeps the seed it began
with**, because its stake and its open commitments belong to those wallets. So let the attached runs come to
their end, or detach them; stop the bridge; start it with the new `DELORA_BRIDGE_SEED_KEYSTORE`. New runs then
get wallets from the new seed.

With the wrong file nothing is sent for such a run. It says "had another wallet before: this run needs the
seed file it began with", and it goes on by itself once the right file is back. `verify` and `appeal` for an old
run need the old file too. Whoever has stolen the seed can spend what is in the wallets and take back every
stake that is not locked in an open round. Detach the runs then, and begin new ones with a new seed.

### A passphrase

`cast wallet change-password --keystore-dir ~/delora-keys reporter.json` asks for the old passphrase and a
new one; the key stays the same. The bridge's three files share one passphrase, so change all of them. It is
read from `DELORA_BRIDGE_PASSPHRASE_FILE`, a file only you can read (`chmod 600`), or from
`DELORA_BRIDGE_PASSPHRASE`. Never put it on a command line, where other users of the computer can see it.

## 8. The public test network

The project's test network is Arbitrum Sepolia (chain 421614). **The contracts are not deployed there.** These
steps were tried on a local chain with the same number, the same deploy script, key files, 10 confirmations
and windows of three days. No other public network is accepted; the token has no value and the contracts are
not audited.

1. **Keys.** Three different people should hold bridge, arbiter and governor keys:

   ```bash
   delora-bridge keys --folder ~/delora-keys                        # operator, reporter, clients' seed
   delora-bridge keys --folder ~/delora-keys --only arbiter         # on the arbiter's computer
   cast wallet new ~/delora-keys governor                           # on the governor's computer
   ```

2. **Fees.** Send test ETH to the operator, the reporter, the arbiter and the governor. The operator pays the
   fees of all clients.
3. **Contracts.** In `delora-contracts`, with the addresses printed in step 1:

   ```bash
   DELORA_REPORTER=0x… DELORA_ARBITER=0x… DELORA_GOVERNOR=0x… \
     forge script script/DeployArbitrumSepolia.s.sol --rpc-url arbitrum_sepolia \
     --keystore ~/delora-keys/operator.json --sender 0xOPERATOR --broadcast
   ```

   It writes `deployments/421614.json`. Commit that file: it holds addresses, no secret.
4. **Settings**, in a file only you can read:

   ```bash
   DELORA_BRIDGE_CHAIN_ID=421614
   DELORA_BRIDGE_RPC_URL=https://…              # may hold your provider's key; only its host is ever shown
   DELORA_BRIDGE_OPERATOR_KEYSTORE=/home/you/delora-keys/operator.json
   DELORA_BRIDGE_REPORTER_KEYSTORE=/home/you/delora-keys/reporter.json
   DELORA_BRIDGE_SEED_KEYSTORE=/home/you/delora-keys/clients-seed.json
   DELORA_BRIDGE_PASSPHRASE_FILE=/home/you/delora-keys/passphrase
   DELORA_BRIDGE_COMMIT_SECONDS=300             # longer than ten confirmations take
   DELORA_BRIDGE_REVEAL_SECONDS=300
   ```

5. **First run.** `delora-bridge dry-run --run RUN`, then `attach`, then `python -m delora_bridge run` under a
   supervisor that restarts it. With these times a clean round takes about a quarter of an hour, and a round
   with a report three days more, because nobody can move the clock of a public chain.

**From one network to the other.** Stop the bridge, change the settings, start it. The database may stay: what
belongs to a chain is kept apart by the chain, its first block and the contracts. The console shows the
contracts that were seen last, and everything is there again when you go back. When settings and file do not
fit together, the bridge does not start and says which of the two is wrong.

**Files on IPFS (optional).** With `DELORA_BRIDGE_STORE=pinata` and a key of a Pinata account in
`DELORA_BRIDGE_PINATA_JWT_FILE`, the bridge puts the revealed updates and the merged adapter on public IPFS
and writes their address to the chain. Everybody can then download them, and nobody can take them back for sure.
They are named by their hash; no client, no run and no training text goes there. When Pinata does not answer,
the round goes on with the hash alone. This has never been tried with a real account.

*Then check:* the page shows **Arbitrum Sepolia**, the addresses of the contracts and the roles.

## 9. The database was lost or restored

The chain is the truth, the database only the memory. After restoring an older backup, or with a new empty
database, start the bridge and `attach` the runs again. It finds every round by its name on the chain, fills
its tables and sends nothing twice. Keep the seed file for that: without it nobody knows which wallet was
which client. The rounds' files in `RUNS_DIR` are needed too.

*Then check:* `status` lists the rounds as `settled` with the same numbers as before.

## 10. Validators

Without validators the reporter's key alone decides whom the bridge accuses. With validators the contract
`ReportCouncil` is the reporter, and it passes a report on only with enough signatures
([ADR-026](../architecture/adr/ADR-026-validators.md)).

1. **Each validator** makes a key file on the own computer and sends the operator the address it prints. The
   wallet needs no ETH:

   ```bash
   .venv/bin/python -m delora_client.wallet new --file ~/validator.json
   ```

2. **The operator** deploys the contracts with these addresses. The threshold is more than half when it is not set:

   ```bash
   export DELORA_VALIDATORS=0x...,0x...,0x... DELORA_THRESHOLD=2     # then deploy as in section 8
   ```

3. **The operator** makes one key per validator. It is shown once; send it by a private way:

   ```bash
   delora-admin add-validator --name ada --address 0x...       # also: list-validators, remove-validator
   ```

4. **Each validator** keeps this program running, with a policy file they have read and accept:

   ```bash
   export DELORA_VALIDATOR_KEY_FILE=~/validator.key
   .venv/bin/python -m delora_worker.validator --server https://firewall.example.org \
       --wallet ~/validator.json --rpc https://CHAIN --coordinator 0x... --policy policies/norm_alignment.yaml
   ```

   The policy must be the one the round was judged with, or the validator refuses. With a Stage 2 policy it
   judges all earlier rounds of the run again, so the first case takes longer.

The page **Chain and ledger** shows under **Validators** who signed and who refused. A round without anyone to
Block needs no signature.

**Other validators** need a new `ReportCouncil`: deploy it, let it become the engine's reporter like a new
reporter key ([section 7](#7-change-a-key)), and restart the bridge, which reads the council when it connects.

*Then check:* `delora-bridge status` runs, and a rehearsal's third round shows the signatures.

## What was tried

By hand on 2026-12-24, on one laptop, with generated runs of 10 clients and 4 attackers. "Test network" is a
local chain with the number 421614, a new block every second and the settings of section 8.

| Procedure | Chain | What happened |
|---|---|---|
| three rounds up to the slash | local | clean, clean, slashed; 107 transactions in about 8 seconds, the slashed round used 2.9 million gas |
| the same with seals, on 2026-12-27 | local | clean, clean, slashed; each round was sealed before its first commitment. The slashed round took 24 transactions and 2.97 million gas, 53,781 of it for the seal; `verify` compares the seal too |
| `make chain`, `make bridge`, `make rehearse` in a new copy of the project, nothing else set | local | the same end, with an update of a wrong format Rejected on the way; after Ctrl-C and `make chain` the chain went on at the same block |
| the same in containers, `make up WITH=chain` | local | the same end; the rounds were still there after a restart of the chain, and after `make down` and `make up` |
| the same with key files | test network | the same end; the three-day window was skipped by moving that chain's clock by hand |
| stop with SIGKILL after 7 of 10 commitments, restart | local | exactly 10 commitments on the chain, round settled |
| stop with SIGKILL while a report is open, restart | local | slashed |
| a second bridge beside the first | local | it waited and took over when the first had stopped |
| a second pass over settled rounds | local | no transaction |
| an empty database | local | all three rounds found again, no transaction, `verify` passed |
| an older backup restored into an empty database | local | the three newer rounds found again after `attach`, no transaction, `verify` passed |
| an empty purse of the operator | local | the round is parked with the reason, the metric behind the alert says 1; ETH sent, `retry`: settled |
| a step that a finished round ended without | local | shown on the page of the round; not in `status`, not in the metric |
| a transaction that waits | local, blocks stopped | fee raised by itself; replaced by hand; cancelled, parked, `retry`: settled |
| 19 seconds without the chain | local | the bridge waited and said why, then the round was settled |
| another chain at the same address | local | seen as new contracts, new ledger |
| appeal, upheld and rejected | local | cancelled; slashed |
| appeal of a client that was not reported | local | refused by the contract, exit code 1 |
| one line of the audit log changed | local | `verify` says FAILED, exit code 1 |
| new reporter through the timelock, with a report open | test network | refused before the two days were over, then accepted; old key: exit code 2; slashed with the new one |
| new arbiter and new governor through the timelock, with an appeal open | test network | the old arbiter was refused, the new one decided |
| new operator in the middle of a round | test network | the round was closed by the new one, the run settled |
| new seed with a round open | test network | nothing sent, the reason shown; settled after the old file was back; a new run used the new one |
| a new passphrase for a key file | none | the same address with the new passphrase |
| one database, two networks | both | each kept its runs; wrong file or wrong number: exit code 2 |

On 2026-12-27, by automatic tests on local chains with generated updates: nodes with their own wallets up to the
slash of an owner's stake, and three validators of whom two bring the slash about; a report against an honest node
found no signatures; a table that was changed after its seal, which slashed nobody; and a round that the chain took back
and the bridge opened again.

Not tried: the real test network, a real provider's address, Pinata, days of running, validators on different
kinds of computer, and different people behind the wallets.

On 2026-12-25 the deploy script was simulated against the live test network, without sending anything
(8.9 million gas; `RoundSeals`, which came later, adds 0.25 million). It had written the parent chain's block number as the start block; now it asks the node. The
automatic tests of the bridge pass, with the changed script too. The way to a slash on that network:
[PRODUCTION_GUIDE](PRODUCTION_GUIDE.md).

## Changelog

- 1.3.1 (2026-12-31): what to do when a local chain is full.
- 1.3.1 (2026-12-31): a local chain that forgot its last seconds: the bridge opens the rounds of that time again
  (Q-17).
- 1.3.0 (2026-12-28): how fast the bridge settles, and what to do when it falls behind (P6-08).
- 1.2.0 (2026-12-27): the seal of every round (ADR-028); an imported run counts as old; how many rounds the bridge
  settles in a minute (P6-08).
- 1.1.0 (2026-12-27): validators, runs with own wallets, `fund`, the end `refused`.
- 1.0.1 (2026-12-25): the deploy script simulated against the live test network; it writes Arbitrum's own block number.
- 1.0.0 (2026-12-24): first version (P5-15).
