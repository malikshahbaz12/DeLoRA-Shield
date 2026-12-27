---
title: Admin guide
status: living
owner: Shahbaz
version: 1.1.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Admin guide

For the person who looks after a DeLoRA-Shield server: what to do on the first day, each week and when
something changes. It assumes the server set-up of [INSTALL](../../INSTALL.md). What the pages show is in the
[user guide](../ui/UI_GUIDE.md); faults and incidents are in the [runbook](RUNBOOK.md).

Commands on the server are run in the project folder, with this short name:

```bash
C="docker compose -f deploy/compose.yml --profile server"
```

## The first day

1. Install the server and create your own Admin account ([INSTALL](../../INSTALL.md#a-server-for-a-team)).
2. Set up the second factor when the console asks for it: type the key into an authenticator app (or open the link on the phone),
   enter the code, and keep the recovery codes on paper. Each works once.
3. Open **System**. Every check says OK, one worker is online, and the revision of the database is the one
   the code expects.
4. Open **Users** and add the others. Give each person the lowest role that is enough:

   | Role | For |
   |---|---|
   | Viewer | people who read results |
   | Analyst | people who also need files: exports, reports, saved views |
   | Operator | people who start runs, build scenarios and look after live nodes |
   | Admin | you and one deputy, so that nobody is locked out when you are away |

   Tell them their first password in person. They change it under **Account**.
5. Set up the nightly backup and restore one as a trial ([BACKUP](BACKUP.md)).
6. If you use monitoring, decide who reads the [alerts](RUNBOOK.md#alerts).

## People

| Task | How |
|---|---|
| Somebody forgot the password | **Users**, select the account, **Reset password**; it signs the person out everywhere |
| Somebody lost the phone | a recovery code signs them in; otherwise **Users**, select the account, and reset the second factor. For yourself, on the server: `$C exec api delora-admin reset-second-factor --username NAME` |
| An account is locked after ten wrong passwords | wait 15 minutes, or **Users**, select the account, **Lift lockout** |
| Somebody leaves | **Users**, select the account, **Disable account**. Do not reuse the account for another person: the activity log names it |
| Who did what | **User activity**: sign-ins, changes, runs and exports, with time and address |
| You are locked out yourself | on the server: `$C exec api delora-admin reset-password --username NAME`, or `unlock` |

The last Admin cannot be disabled, and nobody can disable themself.

## Policies

A policy is a file in `policies/`. It is never edited after a round has been judged with it: every verdict
names the policy by the hash of its content. To change a rule or a threshold, make a new file with a new
version. Thresholds come from calibration runs, not from trying until a result looks good
([CONFIG_REFERENCE](../config/CONFIG_REFERENCE.md)).

To choose the active one, set `DELORA_API_ACTIVE_POLICY` in `deploy/.env` (the file name, for example
`norm_alignment.yaml`) and run `make up-server`. A new file needs a new image, which the same command builds.
The page **Policy** then shows it as active and compares it with the one before. It judges real quick runs, real
Studio sessions and new live runs from then on. Rounds that were judged stay as they are, and fast previews
keep their own policy (0.0.2).

| Policy | What to expect ([RESULTS](../results/RESULTS.md)) |
|---|---|
| 0.3.0 `default.yaml` | rings with the same backdoor; no honest node stopped so far; noise and reversed updates pass |
| 0.4.0 `norm_alignment.yaml` | also noise up to 40% attackers; stopped 3.0% of the honest nodes in rounds without an attack |
| 0.5.0 `attribution.yaml` | as 0.4.0, and names the suspected attack |
| 0.6.0 `tinyllama.yaml` | for TinyLlama; measures only, stops nobody |

## Live nodes

1. Set `DELORA_LIVE_ENABLED=1` in `deploy/.env` and run `make up-server`.
2. An Operator creates the run under **Live nodes** and one key per node. A key is shown once. Give it to
   its owner in a safe way, never by an open chat group.
3. The owner starts the node program ([LIVE_NODES](LIVE_NODES.md)).
4. Look at the verdicts. A node in quarantine is not proven to be an attacker: ask its owner about the
   data first.
5. Withdraw the key of a node that left, or that you no longer trust.

## Every week

| Look at | Where | Act when |
|---|---|---|
| Readiness and workers | **System** | anything is not OK |
| Disk | **System**, "Disk use of the runs folder" | less than 20% is free: [RUNBOOK, incident 4](RUNBOOK.md#incidents) |
| Failed jobs | **System**, last panel | the same job failed twice |
| Sign-ins | **User activity**, filter `auth.` | failed sign-ins of an account that nobody used |
| Backup | the archive of last night exists and is not empty | it does not |

## Updates

- **Security updates** come with a new build of the images: `git pull && make up-server`, once a month and
  when a scan reports something (`make scan-images`, `make scan-libraries`).
- **A new version**: make a backup first and read `CHANGELOG.md`. The steps and the way back are in
  [INSTALL](../../INSTALL.md#upgrade).
- Tell people before you restart. Sessions of signed-in users survive; a running round gets 60 seconds to
  finish and is resumed in the console.

## Runs from another computer

Training on a GPU happens outside the server. The result arrives as a zip file:

```bash
$C cp BUNDLE.zip api:/srv/delora/backups/BUNDLE.zip
$C exec api delora-admin import-run backups/BUNDLE.zip
```

It is checked before anything is stored. Imported runs carry the tag **Replay**
([RUNBOOK](RUNBOOK.md#import-a-run-from-a-gpu-machine)).

## When you suspect that the server was broken into

1. `$C stop web`: nobody can reach it, and nothing is lost.
2. Copy the logs and the database backup away: `$C logs > logs.txt`, `$C exec api delora-admin backup`.
3. Make new secrets: move `deploy/.env` away, run `make server-env SITE=...` and put the old
   `POSTGRES_PASSWORD` into the new file (the database keeps the one it was made with). A new
   `DELORA_SECRET_KEY` ends every session and makes every second factor useless: reset those
   afterwards with `delora-admin reset-second-factor`.
4. Set new passwords for all accounts, withdraw the keys of all nodes, and compare the runs with the backup.
5. Report a fault in the software as [SECURITY](../../SECURITY.md) says.

## Changelog

- 1.1.0 (2026-12-27): the second factor.
- 1.0.0 (2026-12-24): first version (refinement Phase 6).
