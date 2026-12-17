---
title: Backups and restore
status: living
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-13
applies_to: v1.0.0-rc.1
---

# Backups and restore

Two things hold the state of a deployment:

| What | Where | Backed up by |
|---|---|---|
| The database: accounts, the user action audit, Studio scenarios, nodes, sessions, comparisons, the job queue and its events | `DATABASE_URL` (SQLite file or PostgreSQL) | `delora-admin backup` |
| Run artifacts: rounds, `round_result.json`, `manifest.json`, the firewall's `audit.jsonl`, lab and Studio runs | `RUNS_DIR` (default `runs/`) | your file system tools (rsync, restic, snapshots) |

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

The format is logical, so a SQLite backup restores into PostgreSQL and the other way round.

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

1. Stop the API and every worker (restore refuses while a worker heartbeat is fresh; `--force`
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
6. Start the API and the workers; check `GET /api/v1/readyz` and the System page.

A job that was running when the backup was taken is restored as `running`; once a worker starts
and its heartbeat is missing, it becomes `interrupted` and can be retried or resumed.

## Changelog

- 1.0.0 (2026-12-13): first version (I-34).
