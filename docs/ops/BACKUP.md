---
title: Backups and restore
status: living
owner: Shahbaz
version: 1.3.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# Backups and restore

These hold the state of a deployment. The last two matter only with contracts:

| What | Where | Backed up by |
|---|---|---|
| The database: accounts, the user action audit, Studio scenarios, nodes, sessions, comparisons, the job queue and its events, and what the bridge did and read on the chain | `DATABASE_URL` (SQLite file or PostgreSQL) | `delora-admin backup` |
| Run artifacts: rounds, `round_result.json`, `manifest.json`, the firewall's `audit.jsonl`, lab and Studio runs | `RUNS_DIR` (default `runs/`) | your file system tools (rsync, restic, snapshots) |
| Key files of the bridge and their passphrase | the folder you made them in, never the repository | by hand, once, kept apart from each other. Without the clients' seed nobody can move the clients' stake or prove whose wallet was whose |
| A local chain | `data/chain`, or the volume `delora_chain` | copy the folder while the chain is stopped. A public chain needs no backup |

`delora-admin backup` also writes an index of every `manifest.json` under `RUNS_DIR` with its
sha256, so a restore can prove that the run files you put back are the ones the database refers to.

## Making a backup

```bash
delora-admin backup --out /var/backups/delora        # default folder: ./backups
```

It writes `delora-backup-<UTC time>.tar.gz`, readable by its owner only (mode 0600), holding
`backup.json` (format, time, API version, database dialect, migration revision, row counts,
checksums), one JSON-lines file per table, and `runs-index.json`. The dump is taken in one
transaction, so it is consistent while the API and worker keep running. Sign-in sessions are not
included: after a restore everyone signs in again.

The archive holds password hashes (argon2id) and Studio data: store it like a secret (encrypted
storage, limited access). It does not hold `DELORA_SECRET_KEY`; keep that in your secrets store.
A server restored with another key asks for second factors that no app can answer any more.

The format is logical, so a SQLite backup restores into PostgreSQL and the other way round.

Rounds that were settled after the backup are on the chain, not in the archive. The bridge finds them again:
[BRIDGE_RUNBOOK, section 9](BRIDGE_RUNBOOK.md#9-the-database-was-lost-or-restored).

## Schedule

| What | When | Keep |
|---|---|---|
| `delora-admin backup` | daily at a quiet hour (cron or a systemd timer) | 14 daily, 8 weekly |
| `RUNS_DIR` | daily, right after the database backup | the same |
| Before an upgrade | `delora-admin backup` by hand | until the upgrade is confirmed |
| Restore test | monthly: `delora-admin restore <latest> --dry-run` on the server, and once per quarter a full restore into a scratch database | |

Example crontab line (02:30 every day; the environment file holds `DATABASE_URL`):

```cron
30 2 * * * set -a; . /etc/delora/env; set +a; delora-admin backup --out /var/backups/delora && rsync -a --delete /srv/delora/runs/ /var/backups/delora/runs/
```

Old archives are not deleted by `delora-admin`; prune them with your backup tool or
`find /var/backups/delora -name 'delora-backup-*.tar.gz' -mtime +14 -delete`.

## Restoring

1. Stop the API, the bridge and every worker (restore refuses while a worker heartbeat is fresh; `--force`
   overrides that, for a worker you know is gone).
2. Put `RUNS_DIR` back from its backup.
3. Check the archive and see what would change:

   ```bash
   delora-admin restore /var/backups/delora/delora-backup-20261213T023000Z.tar.gz --dry-run
   ```

   It verifies every checksum, compares the archive's migration revision with the database's,
   prints each table's rows now and after, and checks `RUNS_DIR` against the manifest index
   (matching, missing, changed, newer than the backup). Nothing is changed.
4. Restore:

   ```bash
   delora-admin restore /var/backups/delora/delora-backup-20261213T023000Z.tar.gz --yes
   ```

   Every row of every table is replaced in one transaction (all or nothing). The database must be
   empty (it is then migrated to the archive's revision first) or already at the archive's
   revision; otherwise the restore stops and says which revision to migrate to.
5. If the code is newer than the backup, `python -m delora_api db upgrade`.
6. Start the API, the workers and the bridge; check `GET /api/v1/readyz` and the System page.

A job that was running when the backup was taken is restored as `running`; once a worker starts
and its heartbeat is missing, it becomes `interrupted` and can be retried or resumed.

## In containers

The commands are the same; `docker compose` runs them in the API's container
([INSTALL](../../INSTALL.md)). In the project folder:

```bash
C="docker compose -f deploy/compose.yml --profile server"
$C exec api delora-admin backup                              # into the volume delora_backups
$C cp api:/srv/delora/backups ./backups                      # and out to this computer
docker run --rm -v delora_runs:/runs:ro -v "$PWD/backups:/out" alpine:3.25.1 \
  tar -czf /out/runs.tar.gz -C /runs .                       # the runs
```

Keep copies on another computer. `deploy/.env` is part of the state too (the password of the database and
the key of the sessions): keep a copy of it with your secrets, never next to the archives.

To restore, stop the programs but not the database (with `WITH=chain`, the bridge too: `$C stop bridge`):

```bash
$C stop api worker
$C run --rm --no-deps migrate delora-admin restore backups/delora-backup-TIME.tar.gz --dry-run
$C run --rm --no-deps migrate delora-admin restore backups/delora-backup-TIME.tar.gz --yes
make up-server
```

On one computer, replace `--profile server` by `--profile local`, `api` by `local-api`, and `migrate` by
`local-worker`.

## Drill

A backup counts only when it has been restored. Do this once per quarter, on a computer that is not the
server, and write the result down:

1. Start an empty server there (`make server-env`, `make up-server`) and note the time.
2. Copy an archive and the runs into it and restore them as above.
3. Compare the row counts that `restore` prints with the ones of the server, sign in, open the newest run.
4. Upgrade it and go back again as [INSTALL](../../INSTALL.md#go-back-to-the-old-version) says.

| Date | Archive | Restore | Upgrade and back | By | Remarks |
|---|---|---|---|---|---|
| 2026-12-24 | 1.7 s (13 tables, 5 rows) | 2.1 s, into an empty PostgreSQL | back to 0003 in 3.8 s, forward with `make up-server` in 11.6 s | the developer, on the development laptop | the database was deleted first; the Admin could sign in afterwards. Nearly empty: repeat it with real data and on another computer |
| 2026-12-27 | from SQLite, 6 tables with rows: accounts with a second factor, validators, a case, chain rounds | into an empty SQLite and an empty PostgreSQL 16; the same number of rows in every table | on both, back to 0005 and forward to 0008; the account was still there | the developer, on the development laptop | generated data. After the restore, sign-in with a recovery code and a validator's key worked |

## Changelog

- 1.3.0 (2026-12-27): rehearsed again with the new tables, on both databases.
- 1.2.0 (2026-12-24): the bridge: its tables, key files and the local chain.
- 1.1.0 (2026-12-24): backup and restore in containers; the drill, done once.
- 1.0.0 (2026-12-13): first version (I-34).
