"""Accounts, browser sessions, lockout, preferences and the user action audit (I-33).

Sessions are server side: the cookie holds 32 random bytes; the database stores the HMAC-SHA256
of that value under ``DELORA_SECRET_KEY`` and a per-session CSRF token. A session ends on logout,
after ``SESSION_IDLE_S`` without a request, or when its user's password, role or status changes.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import re
import secrets
import uuid
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import bindparam, delete, func, or_, select, update

from delora_api.auth import passwords, totp
from delora_api.auth.roles import ROLE_NAMES, Role
from delora_api.auth.together import Together
from delora_api.csv_text import to_csv
from delora_api.db import AuthSession, Database, User, UserAction, utcnow
from delora_api.problems import ProblemError
from delora_api.settings import Settings

MAX_FAILURES = 10
LOCKOUT = dt.timedelta(minutes=15)
#: last_seen is written at most this often, so reads do not each cost a write
TOUCH_EVERY = dt.timedelta(seconds=60)
MAX_PREFERENCES_BYTES = 64 * 1024
LOCAL_USER = "local"


@dataclass(frozen=True)
class Principal:
    """Who is calling. In local mode: the single local operator (Admin, no account)."""

    mode: Literal["local", "server"]
    role: Role
    username: str
    user_id: str | None = None
    session_key: str | None = None
    csrf_token: str | None = None
    second_factor: bool = False


def local_principal() -> Principal:
    return Principal(mode="local", role=Role.admin, username=LOCAL_USER)


@dataclass(frozen=True)
class LoginResult:
    principal: Principal
    cookie_value: str


def _aware(t: dt.datetime | None) -> dt.datetime | None:
    if t is not None and t.tzinfo is None:
        return t.replace(tzinfo=dt.UTC)
    return t


#: Whose sessions are these? Every request asks this, so it is one question, and for no more than
#: the answer needs.
_WHO = (
    select(
        AuthSession.id,
        AuthSession.last_seen_utc,
        AuthSession.csrf_token,
        User.id.label("user_id"),
        User.username,
        User.role,
        User.disabled,
        User.totp_secret.is_not(None).label("second_factor"),
    )
    .outerjoin(User, User.id == AuthSession.user_id)
    .where(AuthSession.id.in_(bindparam("keys", expanding=True)))
)


#: the same for the console and for `delora-admin create-user`
USERNAME = r"^[A-Za-z0-9._@-]+$"


class AuthService:
    """``ready`` prepares the database before the first use of it. In local mode nobody signs in,
    so on a new computer a request about users or their actions can be the first one of all."""

    def __init__(
        self, settings: Settings, db: Database, *, ready: Callable[[], None] = lambda: None
    ) -> None:
        self.settings = settings
        self.db = db
        self._ready = ready
        key = settings.SECRET_KEY.get_secret_value() if settings.SECRET_KEY else ""
        # Local mode never issues cookies; a random key keeps the code path uniform.
        self._key = (key or secrets.token_urlsafe(48)).encode()
        self.who: Together[str, Principal | None] = Together(self.resolve_all)

    # ------------------------------------------------------------------ cookies and sessions

    @property
    def cookie_name(self) -> str:
        return "__Host-delora_session" if self.settings.COOKIE_SECURE else "delora_session"

    def _session_key(self, cookie_value: str) -> str:
        return hmac.new(self._key, cookie_value.encode(), hashlib.sha256).hexdigest()

    def login(
        self,
        username: str,
        password: str,
        *,
        ip: str | None,
        user_agent: str | None,
        request_id: str | None,
        code: str | None = None,
    ) -> LoginResult:
        now = utcnow()
        with self.db.session() as s:
            user = s.scalar(select(User).where(User.username == username))
            locked_until = _aware(user.locked_until) if user else None
            if user is not None and locked_until is not None and locked_until > now:
                passwords.verify_password(None, password)  # same cost as any other attempt
                self._record(
                    s, "auth.login_refused", user.id, username, {"reason": "locked"}, ip, request_id
                )
                s.commit()
                raise ProblemError(
                    423,
                    "account-locked",
                    "too many failed sign-ins; try again after "
                    f"{locked_until.strftime('%H:%M UTC')}",
                )
            ok = passwords.verify_password(user.password_hash if user else None, password)
            second = "credentials"
            if user is not None and ok and not user.disabled and user.totp_secret is not None:
                if not code:
                    raise ProblemError(
                        401, "second-factor-needed", "enter the code of your authenticator app"
                    )
                ok = self._take_code(s, user, code, ip, request_id)
                second = "credentials" if ok else "second-factor"
            if user is None or not ok or user.disabled:
                if user is not None and not ok:
                    user.failed_logins = (user.failed_logins or 0) + 1
                    if user.failed_logins >= MAX_FAILURES:
                        user.locked_until = now + LOCKOUT
                        user.failed_logins = 0
                        self._record(
                            s,
                            "auth.locked",
                            user.id,
                            username,
                            {"minutes": int(LOCKOUT.total_seconds() // 60)},
                            ip,
                            request_id,
                        )
                self._record(
                    s,
                    "auth.login_failed",
                    user.id if user else None,
                    username,
                    {"reason": "disabled" if user and ok else second},
                    ip,
                    request_id,
                )
                s.commit()
                if second == "second-factor":
                    raise ProblemError(401, "wrong-code", "this code is wrong or was used already")
                raise ProblemError(401, "invalid-credentials", "wrong username or password")
            user.failed_logins = 0
            user.locked_until = None
            user.last_login_utc = now
            if passwords.needs_rehash(user.password_hash):
                user.password_hash = passwords.hash_password(password)
            cookie_value = secrets.token_urlsafe(32)
            row = AuthSession(
                id=self._session_key(cookie_value),
                user_id=user.id,
                csrf_token=secrets.token_urlsafe(32),
                created_utc=now,
                last_seen_utc=now,
                ip=ip,
                user_agent=(user_agent or "")[:255] or None,
            )
            s.add(row)
            self._record(s, "auth.login", user.id, username, {}, ip, request_id)
            s.commit()
            principal = Principal(
                mode="server",
                role=Role[user.role],
                username=user.username,
                user_id=user.id,
                session_key=row.id,
                csrf_token=row.csrf_token,
                second_factor=user.totp_secret is not None,
            )
        return LoginResult(principal, cookie_value)

    def resolve(self, cookie_value: str | None) -> Principal | None:
        """The signed-in user of a session cookie, or None (unknown, idle or disabled). In the
        event loop ask ``who``, which does the same for all who wait."""
        return self.resolve_all([cookie_value])[cookie_value] if cookie_value else None

    def resolve_all(self, cookies: Collection[str]) -> dict[str, Principal | None]:
        """``resolve`` for several cookies with one question. Whatever is wrong with one of them
        is not the trouble of the others."""
        found: dict[str, Principal | None] = dict.fromkeys(cookies)
        cookie_of = {self._session_key(c): c for c in found if len(c) <= 128}
        if not cookie_of:
            return found
        now = utcnow()
        idle = dt.timedelta(seconds=self.settings.SESSION_IDLE_S)
        with self.db.reading() as s:
            rows = s.execute(_WHO, {"keys": list(cookie_of)}).all()
        over, seen = [], []
        for row in rows:
            last = _aware(row.last_seen_utc) or now
            role = Role.__members__.get(row.role)  # none: no such user, or no such role
            if last + idle <= now or role is None or row.disabled:
                over.append(row.id)
                continue
            if now - last >= TOUCH_EVERY:
                seen.append(row.id)
            found[cookie_of[row.id]] = Principal(
                mode="server",
                role=role,
                username=row.username,
                user_id=row.user_id,
                session_key=row.id,
                csrf_token=row.csrf_token,
                second_factor=row.second_factor,
            )
        if over:
            with self.db.session() as s:
                s.execute(delete(AuthSession).where(AuthSession.id.in_(over)))
        if seen:
            with self.db.session() as s:
                of_these = update(AuthSession).where(AuthSession.id.in_(seen))
                s.execute(of_these.values(last_seen_utc=now))
        return found

    def logout(self, principal: Principal, *, ip: str | None, request_id: str | None) -> None:
        with self.db.session() as s:
            if principal.session_key:
                s.execute(delete(AuthSession).where(AuthSession.id == principal.session_key))
            self._record(
                s, "auth.logout", principal.user_id, principal.username, {}, ip, request_id
            )
            s.commit()

    def purge_idle_sessions(self) -> int:
        cutoff = utcnow() - dt.timedelta(seconds=self.settings.SESSION_IDLE_S)
        with self.db.session() as s:
            result = s.execute(delete(AuthSession).where(AuthSession.last_seen_utc < cutoff))
            s.commit()
        return int(getattr(result, "rowcount", 0) or 0)

    # ------------------------------------------------------------------ users

    @staticmethod
    def user_dict(u: User) -> dict[str, Any]:
        locked = _aware(u.locked_until)
        return {
            "id": u.id,
            "username": u.username,
            "role": u.role,
            "disabled": bool(u.disabled),
            "locked_until": locked if locked and locked > utcnow() else None,
            "created_utc": _aware(u.created_utc),
            "last_login_utc": _aware(u.last_login_utc),
            "second_factor": u.totp_secret is not None,
        }

    def list_users(self) -> list[dict[str, Any]]:
        self._ready()
        with self.db.session() as s:
            return [self.user_dict(u) for u in s.scalars(select(User).order_by(User.username))]

    def count_users(self) -> int:
        with self.db.session() as s:
            return int(s.scalar(select(func.count()).select_from(User)) or 0)

    @staticmethod
    def _check_password(password: str, username: str) -> None:
        problems = passwords.policy_problems(password, username)
        if problems:
            raise ProblemError(422, "weak-password", "password refused: " + "; ".join(problems))

    def create_user(
        self,
        username: str,
        password: str,
        role: str,
        *,
        actor: Principal | None = None,
        ip: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        if role not in ROLE_NAMES:
            raise ProblemError(422, "invalid-role", f"role must be one of {', '.join(ROLE_NAMES)}")
        if len(username) > 64 or not re.fullmatch(USERNAME, username):
            raise ProblemError(
                422, "invalid-username", "a username has 1 to 64 letters, digits, or . _ @ -"
            )
        self._check_password(password, username)
        with self.db.session() as s:
            if s.scalar(select(User).where(User.username == username)) is not None:
                raise ProblemError(409, "user-exists", f"user {username!r} already exists")
            user = User(
                id=str(uuid.uuid4()),
                username=username,
                password_hash=passwords.hash_password(password),
                role=role,
                disabled=False,
                failed_logins=0,
                preferences={},
            )
            s.add(user)
            s.flush()
            self._record(
                s,
                "user.created",
                actor.user_id if actor else None,
                username,
                {"role": role, "by": actor.username if actor else "delora-admin"},
                ip,
                request_id,
            )
            s.commit()
            return self.user_dict(user)

    def update_user(
        self,
        user_id: str,
        *,
        actor: Principal,
        role: str | None = None,
        disabled: bool | None = None,
        password: str | None = None,
        unlock: bool = False,
        reset_second_factor: bool = False,
        ip: str | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        with self.db.session() as s:
            user = s.get(User, user_id)
            if user is None:
                raise ProblemError(404, "user-not-found", f"no user {user_id}")
            changes: dict[str, Any] = {}
            if role is not None and role != user.role:
                if role not in ROLE_NAMES:
                    raise ProblemError(
                        422, "invalid-role", f"role must be one of {', '.join(ROLE_NAMES)}"
                    )
                changes["role"] = [user.role, role]
            if disabled is not None and disabled != bool(user.disabled):
                if disabled and user.id == actor.user_id:
                    raise ProblemError(409, "self-disable", "you cannot disable your own account")
                changes["disabled"] = [bool(user.disabled), disabled]
            removes_admin = user.role == Role.admin.name and (
                ("role" in changes) or (changes.get("disabled", [False, False])[1])
            )
            if removes_admin and self._active_admins(s) <= 1:
                raise ProblemError(409, "last-admin", "at least one active Admin must remain")
            if password is not None:
                self._check_password(password, user.username)
                user.password_hash = passwords.hash_password(password)
                changes["password"] = "reset"
            if unlock and user.locked_until is not None:
                user.locked_until = None
                user.failed_logins = 0
                changes["unlocked"] = True
            if reset_second_factor and (user.totp_secret or user.totp_pending):
                self._forget_factor(user)
                changes["second_factor"] = "removed"
            if "role" in changes:
                user.role = role  # type: ignore[assignment]
            if "disabled" in changes:
                user.disabled = bool(disabled)
            if {"role", "disabled", "password", "second_factor"} & changes.keys():
                # the user signs in again with the new rights (or not at all)
                s.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            if changes:
                self._record(
                    s, "user.changed", actor.user_id, user.username, changes, ip, request_id
                )
            s.commit()
            return self.user_dict(user)

    @staticmethod
    def _active_admins(s: Any) -> int:
        q = (
            select(func.count())
            .select_from(User)
            .where(User.role == Role.admin.name, User.disabled.is_(False))
        )
        return int(s.scalar(q) or 0)

    def change_password(
        self,
        principal: Principal,
        current: str,
        new: str,
        *,
        ip: str | None,
        request_id: str | None,
    ) -> None:
        with self.db.session() as s:
            user = s.get(User, principal.user_id)
            if user is None or not passwords.verify_password(user.password_hash, current):
                self._record(
                    s,
                    "user.password_change_failed",
                    principal.user_id,
                    principal.username,
                    {},
                    ip,
                    request_id,
                )
                s.commit()
                raise ProblemError(403, "invalid-credentials", "the current password is wrong")
            self._check_password(new, user.username)
            user.password_hash = passwords.hash_password(new)
            # other browsers are signed out; this one stays
            s.execute(
                delete(AuthSession).where(
                    AuthSession.user_id == user.id, AuthSession.id != principal.session_key
                )
            )
            self._record(s, "user.password_changed", user.id, user.username, {}, ip, request_id)
            s.commit()

    # ------------------------------------------------------------------ second factor (ADR-027)

    def must_set_up(self, p: Principal) -> bool:
        """This server asks the role for a second factor, and the user has none yet."""
        who = self.settings.REQUIRE_SECOND_FACTOR
        asked = who == "all" or (who == "admin" and p.role is Role.admin)
        return p.mode == "server" and asked and not p.second_factor

    def _take_code(
        self, s: Any, user: User, code: str, ip: str | None, request_id: str | None
    ) -> bool:
        """Whether a code, or a recovery code, is right. It is used up when it is."""
        assert user.totp_secret is not None
        typed = totp.tidy(code)
        secret = totp.unseal(user.totp_secret, self._key, user.id)
        step = totp.accepted_step(secret, typed, user.totp_last_step)
        if step is not None:
            # two requests with one code at the same moment: only one changes the line
            taken = s.execute(
                update(User)
                .where(
                    User.id == user.id,
                    or_(User.totp_last_step.is_(None), User.totp_last_step < step),
                )
                .values(totp_last_step=step)
                .execution_options(synchronize_session=False)
            )
            s.refresh(user, ["totp_last_step"])
            return bool(taken.rowcount == 1)
        left = list(user.recovery_codes or [])
        given = totp.recovery_hash(typed, self._key, user.id)
        if given not in left:
            return False
        left.remove(given)
        user.recovery_codes = left
        self._record(
            s,
            "auth.recovery_code_used",
            user.id,
            user.username,
            {"left": len(left)},
            ip,
            request_id,
        )
        return True

    @staticmethod
    def _forget_factor(user: User) -> None:
        user.totp_secret = user.totp_pending = user.totp_last_step = user.recovery_codes = None

    def _own_account(
        self, s: Any, p: Principal, password: str, ip: str | None, request_id: str | None
    ) -> User:
        user: User | None = s.get(User, p.user_id)
        if user is None or not passwords.verify_password(user.password_hash, password):
            self._record(s, "user.second_factor_failed", p.user_id, p.username, {}, ip, request_id)
            s.commit()
            raise ProblemError(403, "invalid-credentials", "the current password is wrong")
        return user

    def start_factor(
        self, p: Principal, password: str, *, ip: str | None, request_id: str | None
    ) -> dict[str, str]:
        """A new secret for the user's app. It counts once a code of it was entered."""
        with self.db.session() as s:
            user = self._own_account(s, p, password, ip, request_id)
            if user.totp_secret is not None:
                raise ProblemError(409, "second-factor-on", "remove the present one first")
            secret = totp.new_secret()
            user.totp_pending = totp.seal(secret, self._key, user.id)
            s.commit()
            return {"secret": totp.shown(secret), "uri": totp.uri(secret, user.username)}

    def confirm_factor(
        self, p: Principal, code: str, *, ip: str | None, request_id: str | None
    ) -> list[str]:
        """Turn it on. Returns the recovery codes, which are shown this once."""
        with self.db.session() as s:
            user = s.get(User, p.user_id)
            if user is None or user.totp_pending is None:
                raise ProblemError(409, "second-factor-not-started", "ask for a secret first")
            secret = totp.unseal(user.totp_pending, self._key, user.id)
            step = totp.accepted_step(secret, totp.tidy(code), None)
            if step is None:
                raise ProblemError(
                    403, "wrong-code", "this is not the present code; is the phone's clock right?"
                )
            codes = totp.new_recovery_codes()
            user.totp_secret, user.totp_pending, user.totp_last_step = user.totp_pending, None, step
            user.recovery_codes = [totp.recovery_hash(c, self._key, user.id) for c in codes]
            # sessions that were opened with the password alone end; this one stays
            s.execute(
                delete(AuthSession).where(
                    AuthSession.user_id == user.id, AuthSession.id != p.session_key
                )
            )
            self._record(s, "user.second_factor_on", user.id, user.username, {}, ip, request_id)
            s.commit()
            return codes

    def remove_factor(
        self, p: Principal, password: str, code: str, *, ip: str | None, request_id: str | None
    ) -> None:
        with self.db.session() as s:
            user = self._own_account(s, p, password, ip, request_id)
            if user.totp_secret is None:
                raise ProblemError(409, "second-factor-off", "this account has none")
            if not self._take_code(s, user, code, ip, request_id):
                self._record(
                    s, "user.second_factor_failed", user.id, user.username, {}, ip, request_id
                )
                s.commit()
                raise ProblemError(403, "wrong-code", "this code is wrong or was used already")
            self._forget_factor(user)
            self._record(s, "user.second_factor_off", user.id, user.username, {}, ip, request_id)
            s.commit()

    # ------------------------------------------------------------------ preferences

    def get_preferences(self, principal: Principal) -> dict[str, Any]:
        if principal.user_id is None:
            return {}
        with self.db.session() as s:
            user = s.get(User, principal.user_id)
            return dict(user.preferences or {}) if user else {}

    def put_preferences(self, principal: Principal, prefs: dict[str, Any]) -> dict[str, Any]:
        if principal.user_id is None:
            raise ProblemError(409, "no-account", "local mode keeps preferences in the browser")
        if len(json.dumps(prefs)) > MAX_PREFERENCES_BYTES:
            raise ProblemError(
                413,
                "preferences-too-large",
                f"preferences are limited to {MAX_PREFERENCES_BYTES} bytes",
            )
        with self.db.session() as s:
            user = s.get(User, principal.user_id)
            if user is None:
                raise ProblemError(404, "user-not-found", "the account no longer exists")
            user.preferences = prefs
            s.commit()
        return prefs

    # ------------------------------------------------------------------ user action audit

    @staticmethod
    def _record(
        s: Any,
        action: str,
        user_id: str | None,
        target: str | None,
        detail: dict[str, Any],
        ip: str | None,
        request_id: str | None,
    ) -> None:
        s.add(
            UserAction(
                user_id=user_id,
                action=action,
                target=(target or "")[:255] or None,
                detail=detail,
                ip=ip,
                request_id=request_id,
            )
        )

    def record(
        self,
        action: str,
        principal: Principal,
        target: str | None = None,
        detail: dict[str, Any] | None = None,
        *,
        ip: str | None = None,
        request_id: str | None = None,
    ) -> None:
        self._ready()
        with self.db.session() as s:
            self._record(
                s,
                action,
                principal.user_id,
                target,
                {"user": principal.username, **(detail or {})},
                ip,
                request_id,
            )
            s.commit()

    def actions(
        self,
        *,
        limit: int,
        offset: int,
        user: str | None = None,
        action: str | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        self._ready()
        with self.db.session() as s:
            q = select(UserAction, User.username).outerjoin(User, User.id == UserAction.user_id)
            if user:
                q = q.where(User.username == user)
            if action:
                q = q.where(UserAction.action.startswith(action, autoescape=True))
            total = int(s.scalar(select(func.count()).select_from(q.subquery())) or 0)
            rows = s.execute(q.order_by(UserAction.id.desc()).limit(limit).offset(offset)).all()
            return total, [self._action_dict(a, name) for a, name in rows]

    def action_counts(self, user: str | None = None) -> dict[str, int]:
        """How many lines of the audit each action has, in the order of their names."""
        self._ready()
        with self.db.session() as s:
            q = select(UserAction.action, func.count()).group_by(UserAction.action)
            if user:
                q = q.join(User, User.id == UserAction.user_id).where(User.username == user)
            return {str(a): int(n) for a, n in s.execute(q.order_by(UserAction.action))}

    @staticmethod
    def _action_dict(a: UserAction, username: str | None) -> dict[str, Any]:
        detail = dict(a.detail or {})
        return {
            "id": a.id,
            "ts": _aware(a.ts),
            "user": username or detail.pop("user", None),
            "action": a.action,
            "target": a.target,
            "detail": {k: v for k, v in detail.items() if k != "user"},
            "ip": a.ip,
            "request_id": a.request_id,
        }

    def export_actions(
        self,
        fmt: Literal["csv", "jsonl"],
        *,
        user: str | None = None,
        action: str | None = None,
    ) -> str:
        """The lines ``actions`` lists for the same filters, as a file."""
        _, rows = self.actions(limit=1_000_000, offset=0, user=user, action=action)
        rows.reverse()  # oldest first in a file
        return _to_csv(rows) if fmt == "csv" else _to_jsonl(rows)


_FIELDS = ("id", "ts", "user", "action", "target", "detail", "ip", "request_id")


def _plain(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["ts"] = row["ts"].isoformat() if row["ts"] else None
    return out


def _to_csv(rows: Iterable[dict[str, Any]]) -> str:
    """Anybody chooses the name in a failed sign-in, so the file is written by ``csv_text``."""
    plain = ({**p, "detail": json.dumps(p["detail"], sort_keys=True)} for p in map(_plain, rows))
    return to_csv(_FIELDS, ([p[f] for f in _FIELDS] for p in plain))


def _to_jsonl(rows: Iterable[dict[str, Any]]) -> str:
    return "".join(json.dumps(_plain(r), sort_keys=True) + "\n" for r in rows)
