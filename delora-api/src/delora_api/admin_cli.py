"""``delora-admin``: administration from the server's shell (accounts I-33, backups I-34).

    delora-admin create-user --username NAME --role admin [--password-stdin]
    delora-admin reset-password --username NAME [--password-stdin]
    delora-admin unlock --username NAME
    delora-admin reset-second-factor --username NAME
    delora-admin list-users
    delora-admin backup [--out DIR]
    delora-admin restore ARCHIVE (--dry-run | --yes) [--force]
    delora-admin import-run BUNDLE.zip
    delora-admin add-validator --name NAME --address 0x…      (ADR-026; prints its key once)
    delora-admin remove-validator --name NAME
    delora-admin list-validators

It uses the same settings as the API (``DATABASE_URL``, ``DELORA_MODE``). Passwords are read
with a hidden prompt (twice), or one line from standard input with ``--password-stdin``; they
are never taken from the command line, where they would end up in the shell history and in the
process list. Every change is written to the user action audit as done by ``delora-admin``.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence
from pathlib import Path

from delora_api.auth.roles import ROLE_NAMES, Role
from delora_api.auth.service import AuthService, Principal
from delora_api.db import Database, migrate
from delora_api.index import RunIndex, run_id
from delora_api.ops import backup as bk
from delora_api.ops import import_run as ir
from delora_api.problems import ProblemError
from delora_api.settings import Settings
from delora_api.validation import ValidationService

CLI_ACTOR = Principal(mode="server", role=Role.admin, username="delora-admin")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Password: ")
    if first != getpass.getpass("Repeat password: "):
        raise SystemExit("the passwords differ")
    return first


def _service(settings: Settings) -> AuthService:
    url = settings.DATABASE_URL
    if settings.MODE == "local":
        migrate.upgrade(url)
    elif not migrate.is_current(url):
        raise SystemExit(
            "the database schema is not current: run `python -m delora_api db upgrade`"
        )
    return AuthService(settings, Database(url))


def _user_id(svc: AuthService, username: str) -> str:
    for u in svc.list_users():
        if u["username"] == username:
            return str(u["id"])
    raise SystemExit(f"no user {username!r}")


def _validator_command(settings: Settings, args: argparse.Namespace) -> int:
    svc = ValidationService(
        _service(settings).db, RunIndex(settings.runs_root(), settings.INDEX_TTL_S)
    )
    if args.command == "add-validator":
        try:
            key = svc.add(args.name, args.address)
        except ValueError as exc:
            sys.stderr.write(f"delora-admin: {exc}\n")
            return 1
        sys.stdout.write(f"{key}\n")
        sys.stderr.write("This key is shown once. Hand it to the validator over a safe channel.\n")
    elif args.command == "remove-validator":
        if not svc.remove(args.name):
            sys.stderr.write(f"delora-admin: no active validator {args.name!r}\n")
            return 1
        sys.stdout.write(f"the key of {args.name} is withdrawn\n")
    else:
        for v in svc.everybody():
            seen = v.last_seen_utc.isoformat(timespec="seconds") if v.last_seen_utc else "never"
            state = "withdrawn" if v.revoked_utc else "active"
            sys.stdout.write(f"{v.name}\t{v.address}\t{state}\tlast seen {seen}\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="delora-admin", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-user", help="create an account (the first Admin, say)")
    create.add_argument("--username", required=True)
    create.add_argument("--role", required=True, choices=ROLE_NAMES)
    create.add_argument("--password-stdin", action="store_true")
    reset = sub.add_parser("reset-password", help="set a new password and sign the user out")
    reset.add_argument("--username", required=True)
    reset.add_argument("--password-stdin", action="store_true")
    unlock = sub.add_parser("unlock", help="lift a lockout after failed sign-ins")
    unlock.add_argument("--username", required=True)
    factor = sub.add_parser("reset-second-factor", help="for a user who lost the app and codes")
    factor.add_argument("--username", required=True)
    sub.add_parser("list-users", help="usernames, roles and status")
    bkp = sub.add_parser("backup", help="archive the database and an index of runs/ manifests")
    bkp.add_argument("--out", type=Path, default=Path("backups"), help="folder (default backups)")
    rst = sub.add_parser("restore", help="replace the database with an archive's contents")
    rst.add_argument("archive", type=Path)
    how = rst.add_mutually_exclusive_group(required=True)
    how.add_argument("--dry-run", action="store_true", help="check and report; change nothing")
    how.add_argument("--yes", action="store_true", help="really replace every row")
    rst.add_argument("--force", action="store_true", help="even while a worker is running")
    val = sub.add_parser("add-validator", help="let somebody judge rounds again (ADR-026)")
    val.add_argument("--name", required=True)
    val.add_argument("--address", required=True, help="the address the council knows")
    gone = sub.add_parser("remove-validator", help="withdraw a validator's key")
    gone.add_argument("--name", required=True)
    sub.add_parser("list-validators", help="names, addresses and when they were last here")
    imp = sub.add_parser(
        "import-run", help="add a run made on a GPU machine (shown as a replay, ADR-018)"
    )
    imp.add_argument("bundle", type=Path)
    args = parser.parse_args(argv)

    settings = Settings()
    if args.command == "import-run":
        try:
            res = ir.import_bundle(args.bundle, settings)
        except ir.BundleError as exc:
            sys.stderr.write(f"delora-admin: bundle refused: {exc}\n")
            return 1
        if res.unchanged:
            sys.stdout.write(f"{res.run} was already imported from this bundle; nothing changed\n")
        else:
            rid = run_id(res.run)
            name = res.run if rid == res.run else f"{res.run} (run id {rid})"
            sys.stdout.write(
                f"imported {name}: {res.files} files, {res.bytes} bytes, sha256"
                f" {res.bundle_sha256} -> {res.path}\n"
            )
        return 0
    if args.command in ("backup", "restore"):
        try:
            return _backup_command(settings, args)
        except bk.BackupError as exc:
            sys.stderr.write(f"delora-admin: {exc}\n")
            return 1
    if args.command.endswith(("-validator", "-validators")):
        return _validator_command(settings, args)
    if settings.MODE == "local":
        sys.stderr.write(
            "note: DELORA_MODE=local has no sign-in; accounts are used once DELORA_MODE=server\n"
        )
    svc = _service(settings)
    try:
        if args.command == "create-user":
            user = svc.create_user(
                args.username, _read_password(args.password_stdin), args.role, actor=CLI_ACTOR
            )
            sys.stdout.write(f"created {user['username']} ({user['role']})\n")
        elif args.command == "reset-password":
            uid = _user_id(svc, args.username)
            svc.update_user(uid, actor=CLI_ACTOR, password=_read_password(args.password_stdin))
            sys.stdout.write(f"password of {args.username} changed; its sessions ended\n")
        elif args.command == "unlock":
            svc.update_user(_user_id(svc, args.username), actor=CLI_ACTOR, unlock=True)
            sys.stdout.write(f"{args.username} unlocked\n")
        elif args.command == "reset-second-factor":
            uid = _user_id(svc, args.username)
            svc.update_user(uid, actor=CLI_ACTOR, reset_second_factor=True)
            sys.stdout.write(f"{args.username} has no second factor now; its sessions ended\n")
        else:
            for u in svc.list_users():
                state = (
                    "disabled" if u["disabled"] else ("locked" if u["locked_until"] else "active")
                )
                sys.stdout.write(f"{u['username']}\t{u['role']}\t{state}\n")
    except ProblemError as exc:
        sys.stderr.write(f"delora-admin: {exc.detail}\n")
        return 1
    return 0


def _backup_command(settings: Settings, args: argparse.Namespace) -> int:
    out = sys.stdout.write
    if args.command == "backup":
        res = bk.backup(settings, args.out)
        rows = sum(res.tables.values())
        out(
            f"wrote {res.path} (revision {res.revision}, {len(res.tables)} tables, {rows} rows,"
            f" {res.manifests} run manifests indexed)\n"
        )
        out("RUNS_DIR is not in the archive: back it up with your file system tools\n")
        return 0
    archive = bk.read_archive(args.archive)
    plan = bk.restore(settings, archive, dry_run=args.dry_run, force=args.force)
    m = archive.meta
    out(
        f"archive: {args.archive.name}, made {m['created_utc']} by API {m['api_version']}"
        f" ({m['dialect']}), revision {plan.archive_revision}\n"
    )
    out(
        f"database: revision {plan.database_revision or 'none (empty)'}"
        f"{'; it is migrated to the archive revision first' if plan.migrate_first else ''}\n"
    )
    for name, (now, after) in sorted(plan.tables.items()):
        out(f"  {name}: {now} rows -> {after}\n")
    rc = plan.runs
    out(
        f"runs/: {rc.matching} manifests match, {len(rc.missing)} missing, {len(rc.changed)}"
        f" changed, {len(rc.not_in_backup)} newer than the backup\n"
    )
    for label, paths in (("missing", rc.missing), ("changed", rc.changed)):
        for p in paths[:20]:
            out(f"  {label}: {p}\n")
    if plan.live_workers:
        out(f"warning: {plan.live_workers} worker(s) running\n")
    if args.dry_run:
        out("dry run: nothing changed\n")
    else:
        out("restored; everyone signs in again\n")
        if plan.archive_revision != migrate.head_revision():
            out("the code is newer than the backup: run `python -m delora_api db upgrade`\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
