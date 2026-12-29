"""Routes: sign-in, the caller's account and preferences, users and the user action audit (I-33)."""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from delora_api.auth import passwords
from delora_api.auth.deps import client_ip
from delora_api.auth.ratelimit import RateLimiter
from delora_api.auth.roles import Role, permissions
from delora_api.auth.service import USERNAME, AuthService, Principal
from delora_api.inputs import RowNumber, ShortText, free_form
from delora_api.problems import PLAIN, ProblemError, request_id

router = APIRouter(prefix="/api/v1", tags=["accounts"])

RoleName = Literal["viewer", "analyst", "operator", "admin"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginIn(_Strict):
    username: str = Field(min_length=1, max_length=64, pattern=PLAIN)
    password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)
    code: str | None = Field(
        default=None,
        max_length=32,
        description="The authenticator app's code or a recovery code, when the account has a second"
        " factor (second-factor-needed).",
    )


class MeUser(BaseModel):
    id: str | None
    username: str
    role: RoleName


class PasswordPolicy(BaseModel):
    min_length: int
    max_length: int
    breached_list_size: int


class Me(BaseModel):
    """Who the console is talking as. ``auth`` is ``none`` in local mode (no sign-in; the local
    operator has every permission) and ``session`` in server mode."""

    mode: Literal["local", "server"]
    auth: Literal["none", "session"]
    user: MeUser | None
    csrf_token: str | None = Field(
        description="Send it as X-CSRF-Token on every request that changes something."
    )
    permissions: list[str] = Field(description="Operation ids this user may call.")
    idle_timeout_s: int | None
    password_policy: PasswordPolicy
    second_factor: bool = Field(description="A second factor is set up (ADR-027).")
    second_factor_required: bool = Field(
        description="Nothing but the account is open until a second factor is set up."
    )


class SecondFactorStartIn(_Strict):
    current_password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)


class SecondFactorSecret(BaseModel):
    secret: str = Field(description="Base32, to type into an authenticator app.")
    uri: str = Field(description="otpauth:// address that opens an app on a phone.")


class SecondFactorConfirmIn(_Strict):
    code: str = Field(min_length=1, max_length=32)


class RecoveryCodes(BaseModel):
    recovery_codes: list[str] = Field(description="Shown this once; each is good for one sign-in.")


class SecondFactorRemoveIn(_Strict):
    current_password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)
    code: str = Field(min_length=1, max_length=32)


class PasswordChangeIn(_Strict):
    current_password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)
    new_password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)


class Preferences(BaseModel):
    """Console preferences of one user. ``views`` holds the saved table views by page (the
    console's ``delora.table.<page>`` entries); other keys are kept as sent."""

    model_config = ConfigDict(extra="allow")

    views: dict[str, Any] = Field(default_factory=dict)


class PreferencesIn(Preferences):
    """At most 64 KiB and 32 levels deep."""

    @model_validator(mode="before")
    @classmethod
    def _readable(cls, sent: Any) -> Any:
        return free_form(sent)


class UserOut(BaseModel):
    id: str
    username: str
    role: RoleName
    disabled: bool
    locked_until: dt.datetime | None
    created_utc: dt.datetime | None
    last_login_utc: dt.datetime | None
    second_factor: bool


class UserList(BaseModel):
    users: list[UserOut]


class UserIn(_Strict):
    username: str = Field(min_length=1, max_length=64, pattern=USERNAME)
    password: str = Field(min_length=1, max_length=passwords.MAX_LENGTH)
    role: RoleName


class UserPatch(_Strict):
    role: RoleName | None = None
    disabled: bool | None = None
    password: str | None = Field(default=None, min_length=1, max_length=passwords.MAX_LENGTH)
    unlock: bool = False
    reset_second_factor: bool = Field(
        default=False, description="For a user who lost the app and the recovery codes."
    )


class UserAction(BaseModel):
    id: int
    ts: dt.datetime | None
    user: str | None
    action: str
    target: str | None
    detail: dict[str, Any]
    ip: str | None
    request_id: str | None


class UserActionPage(BaseModel):
    total: int
    limit: int
    offset: int
    actions: list[UserAction]
    counts: dict[str, int] = Field(
        description="Lines per action, for the `user` filter but whatever the `action` filter is."
    )


def _auth(request: Request) -> AuthService:
    svc: AuthService = request.app.state.auth
    return svc


def _principal(request: Request) -> Principal:
    p: Principal | None = getattr(request.state, "principal", None)
    if p is None:
        raise ProblemError(401, "unauthenticated", "sign in first")
    return p


def _me(request: Request, principal: Principal | None) -> Me:
    settings = request.app.state.settings
    policy = PasswordPolicy(
        min_length=passwords.MIN_LENGTH,
        max_length=passwords.MAX_LENGTH,
        breached_list_size=passwords.breached_count(),
    )
    if principal is None:
        return Me(
            mode=settings.MODE,
            auth="session",
            user=None,
            csrf_token=None,
            permissions=[],
            idle_timeout_s=settings.SESSION_IDLE_S,
            password_policy=policy,
            second_factor=False,
            second_factor_required=False,
        )
    return Me(
        mode=principal.mode,
        auth="none" if principal.mode == "local" else "session",
        user=MeUser(id=principal.user_id, username=principal.username, role=principal.role.name),  # type: ignore[arg-type]
        csrf_token=principal.csrf_token,
        permissions=permissions(principal.role),
        idle_timeout_s=settings.SESSION_IDLE_S if principal.mode == "server" else None,
        password_policy=policy,
        second_factor=principal.second_factor,
        second_factor_required=_auth(request).must_set_up(principal),
    )


def _not_too_often(request: Request) -> str | None:
    """Slow down guessing. Returns the caller's address."""
    limiter: RateLimiter = request.app.state.login_limiter
    ip = client_ip(request)
    wait = limiter.hit(ip or "unknown")
    if wait:
        raise ProblemError(
            429,
            "rate-limited",
            f"at most {limiter.limit} sign-in attempts per minute; try again in {int(wait)} s",
            headers={"Retry-After": str(int(wait))},
        )
    return ip


@router.post(
    "/auth/login",
    operation_id="login",
    response_model=Me,
    summary="Sign in (server mode); sets the session cookie",
    responses={
        401: {
            "description": "Wrong name or password (invalid-credentials), or a code of the authenticator app is needed (second-factor-needed) or wrong (wrong-code)."
        },
        409: {"description": "Local mode has no sign-in (local-mode)."},
        423: {"description": "Locked for a while after too many wrong tries (account-locked)."},
        429: {"description": "Too many tries within a minute (rate-limited)."},
    },
)
async def login(body: LoginIn, request: Request, response: Response) -> Me:
    settings = request.app.state.settings
    if settings.MODE == "local":
        raise ProblemError(409, "local-mode", "local mode has no sign-in")
    ip = _not_too_often(request)
    auth = _auth(request)
    await asyncio.to_thread(request.app.state.lab.ensure_ready)
    result = await asyncio.to_thread(
        auth.login,
        body.username,
        body.password,
        ip=ip,
        user_agent=request.headers.get("user-agent"),
        request_id=request_id(request),
        code=body.code,
    )
    response.set_cookie(
        auth.cookie_name,
        result.cookie_value,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return _me(request, result.principal)


@router.post(
    "/auth/logout", operation_id="logout", status_code=204, summary="Sign out this browser"
)
async def logout(request: Request, response: Response) -> Response:
    auth = _auth(request)
    principal = _principal(request)
    if principal.mode == "server":
        await asyncio.to_thread(
            auth.logout, principal, ip=client_ip(request), request_id=request_id(request)
        )
    out = Response(status_code=204)
    out.delete_cookie(
        auth.cookie_name,
        path="/",
        secure=request.app.state.settings.COOKIE_SECURE,
        httponly=True,
        samesite="lax",
    )
    return out


@router.get("/auth/me", operation_id="getMe", response_model=Me, summary="Who am I")
async def get_me(request: Request) -> Me:
    return _me(request, getattr(request.state, "principal", None))


@router.post(
    "/auth/password",
    operation_id="changePassword",
    status_code=204,
    summary="Change your own password; your other sessions are signed out",
    responses={
        403: {"description": "The present password is wrong (invalid-credentials)."},
        409: {"description": "Local mode has no accounts (local-mode)."},
        422: {"description": "The new password is too weak (weak-password)."},
    },
)
async def change_password(body: PasswordChangeIn, request: Request) -> Response:
    principal = _principal(request)
    if principal.mode == "local":
        raise ProblemError(409, "local-mode", "local mode has no accounts")
    await asyncio.to_thread(
        _auth(request).change_password,
        principal,
        body.current_password,
        body.new_password,
        ip=client_ip(request),
        request_id=request_id(request),
    )
    return Response(status_code=204)


def _account(request: Request) -> tuple[Principal, str | None]:
    """The caller, for a change that asks for a password or a code."""
    principal = _principal(request)
    if principal.mode == "local":
        raise ProblemError(409, "local-mode", "local mode has no accounts")
    return principal, _not_too_often(request)


@router.post(
    "/auth/second-factor/start",
    operation_id="startSecondFactor",
    response_model=SecondFactorSecret,
    summary="Get a secret for your authenticator app; it counts after confirmSecondFactor",
    responses={
        403: {"description": "The password is wrong (invalid-credentials)."},
        409: {
            "description": "It is on already (second-factor-on). Local mode has no accounts (local-mode)."
        },
        429: {"description": "Too many tries within a minute (rate-limited)."},
    },
)
async def start_second_factor(body: SecondFactorStartIn, request: Request) -> SecondFactorSecret:
    principal, ip = _account(request)
    made = await asyncio.to_thread(
        _auth(request).start_factor,
        principal,
        body.current_password,
        ip=ip,
        request_id=request_id(request),
    )
    return SecondFactorSecret(**made)


@router.post(
    "/auth/second-factor/confirm",
    operation_id="confirmSecondFactor",
    response_model=RecoveryCodes,
    summary="Turn your second factor on with a first code; your other sessions are signed out",
    responses={
        403: {"description": "The code is wrong (wrong-code)."},
        409: {
            "description": "It was not started (second-factor-not-started). Local mode has no accounts (local-mode)."
        },
        429: {"description": "Too many tries within a minute (rate-limited)."},
    },
)
async def confirm_second_factor(body: SecondFactorConfirmIn, request: Request) -> RecoveryCodes:
    principal, ip = _account(request)
    codes = await asyncio.to_thread(
        _auth(request).confirm_factor,
        principal,
        body.code,
        ip=ip,
        request_id=request_id(request),
    )
    return RecoveryCodes(recovery_codes=codes)


@router.post(
    "/auth/second-factor/remove",
    operation_id="removeSecondFactor",
    status_code=204,
    summary="Turn your second factor off",
    responses={
        403: {
            "description": "The password (invalid-credentials) or the code (wrong-code) is wrong."
        },
        409: {
            "description": "It is not on (second-factor-off). Local mode has no accounts (local-mode)."
        },
        429: {"description": "Too many tries within a minute (rate-limited)."},
    },
)
async def remove_second_factor(body: SecondFactorRemoveIn, request: Request) -> Response:
    principal, ip = _account(request)
    await asyncio.to_thread(
        _auth(request).remove_factor,
        principal,
        body.current_password,
        body.code,
        ip=ip,
        request_id=request_id(request),
    )
    return Response(status_code=204)


@router.get(
    "/me/preferences",
    operation_id="getPreferences",
    response_model=Preferences,
    summary="Your saved views and console preferences",
)
async def get_preferences(request: Request) -> Preferences:
    prefs = await asyncio.to_thread(_auth(request).get_preferences, _principal(request))
    return Preferences.model_validate(prefs)


@router.put(
    "/me/preferences",
    operation_id="putPreferences",
    response_model=Preferences,
    summary="Replace your saved views and console preferences (at most 64 KiB)",
    responses={
        409: {"description": "There is no account to keep them with (no-account)."},
        413: {"description": "Larger than 64 KiB (preferences-too-large)."},
    },
)
async def put_preferences(body: PreferencesIn, request: Request) -> Preferences:
    prefs = await asyncio.to_thread(
        _auth(request).put_preferences, _principal(request), body.model_dump()
    )
    return Preferences.model_validate(prefs)


@router.get("/admin/users", operation_id="listUsers", response_model=UserList)
async def list_users(request: Request) -> UserList:
    users = await asyncio.to_thread(_auth(request).list_users)
    return UserList.model_validate({"users": users})


@router.post(
    "/admin/users",
    operation_id="createUser",
    response_model=UserOut,
    status_code=201,
    responses={
        409: {
            "description": "The name is taken (user-exists). Local mode has no accounts (local-mode)."
        },
        422: {
            "description": "Not possible as a role (invalid-role), a name (invalid-username) or a password (weak-password)."
        },
    },
)
async def create_user(body: UserIn, request: Request) -> UserOut:
    principal = _principal(request)
    if principal.mode == "local":
        raise ProblemError(409, "local-mode", "local mode has no accounts")
    user = await asyncio.to_thread(
        _auth(request).create_user,
        body.username,
        body.password,
        body.role,
        actor=principal,
        ip=client_ip(request),
        request_id=request_id(request),
    )
    return UserOut.model_validate(user)


@router.patch(
    "/admin/users/{user_id}",
    operation_id="patchUser",
    response_model=UserOut,
    summary="Change a user's role or status, reset the password or lift a lockout",
    responses={
        404: {"description": "Unknown user (user-not-found)."},
        409: {
            "description": "The last Admin stays Admin (last-admin), and nobody can disable their own account (self-disable). Local mode has no accounts (local-mode)."
        },
        422: {
            "description": "Not possible as a role (invalid-role) or a password (weak-password)."
        },
    },
)
async def patch_user(user_id: ShortText, body: UserPatch, request: Request) -> UserOut:
    principal = _principal(request)
    if principal.mode == "local":
        raise ProblemError(409, "local-mode", "local mode has no accounts")
    user = await asyncio.to_thread(
        lambda: _auth(request).update_user(
            user_id,
            actor=principal,
            role=body.role,
            disabled=body.disabled,
            password=body.password,
            unlock=body.unlock,
            reset_second_factor=body.reset_second_factor,
            ip=client_ip(request),
            request_id=request_id(request),
        )
    )
    return UserOut.model_validate(user)


@router.get(
    "/admin/user-actions",
    operation_id="listUserActions",
    response_model=UserActionPage,
    summary="The user action audit, newest first",
)
async def list_user_actions(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: RowNumber = 0,
    user: ShortText | None = None,
    action: ShortText | None = None,
) -> UserActionPage:
    auth = _auth(request)

    def read() -> dict[str, Any]:
        total, rows = auth.actions(limit=limit, offset=offset, user=user, action=action)
        return {"total": total, "actions": rows, "counts": auth.action_counts(user)}

    page = await asyncio.to_thread(read)
    return UserActionPage.model_validate({**page, "limit": limit, "offset": offset})


@router.get(
    "/admin/user-actions/export",
    operation_id="exportUserActions",
    summary="The user action audit as CSV or JSONL, oldest first; all of it without a filter",
    response_class=Response,
    responses={
        200: {
            "content": {
                "text/csv": {"schema": {"type": "string"}},
                "application/x-ndjson": {"schema": {"type": "string"}},
            }
        }
    },
)
async def export_user_actions(
    request: Request,
    format: Annotated[Literal["csv", "jsonl"], Query()] = "csv",
    user: ShortText | None = None,
    action: ShortText | None = None,
) -> Response:
    text = await asyncio.to_thread(
        lambda: _auth(request).export_actions(format, user=user, action=action)
    )
    media = "text/csv" if format == "csv" else "application/x-ndjson"
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    return Response(
        text,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="user-actions-{stamp}.{format}"'},
    )


__all__ = ["Role", "router"]
