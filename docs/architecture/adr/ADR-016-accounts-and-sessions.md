---
title: "ADR-016: Console accounts, sessions and roles"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-12
applies_to: v1.0.0-rc.1
---

# ADR-016: Console accounts, sessions and roles

**Status:** Accepted (I-33)

## Context

Until I-33 the console had no sign-in: the API listened on loopback and anyone who could reach it
could start quick runs and Studio sessions. A shared server deployment needs local accounts, four
roles enforced on every route, protection against cross-site requests from a signed-in browser,
brute-force limits, and an audit of what people did. Local single-user use must stay as simple
as before.

Constraints:

- Scope lock 6: designated roles stay in the Studio database. Accounts must not add any
  "role" data to engine artifacts, `manifest.json` or the firewall's `audit.jsonl`. Account roles
  (Viewer..Admin) are a different thing and live in the same Studio database (`users`).
- ADDITIVE ONLY: local mode keeps working with no sign-in.
- No external identity provider is in scope.

## Decision

1. **Two modes.** `DELORA_MODE=local` has no sign-in: every request runs as one local Admin,
   and the settings refuse a non-loopback `HOST`, so local mode is never reachable from another
   machine. `DELORA_MODE=server` requires a sign-in for everything except `GET /health`,
   `POST /auth/login` and `GET /auth/me`, and refuses to start without a real `SECRET_KEY`
   (unset, under 32 characters or a placeholder) or with the `CHANGE_ME` database password.
2. **Server-side sessions, not tokens.** Sign-in sets a random 32-byte cookie (`HttpOnly`,
   `SameSite=Lax`, `Secure`, `__Host-` prefix). The `auth_sessions` table keeps only
   HMAC-SHA256(`SECRET_KEY`, cookie), so a database copy does not hold usable cookies and
   rotating the key signs everyone out. A session unused for `SESSION_IDLE_S` (12 h) is deleted
   on its next use. Sign-out, a role change, disabling a user and a password reset delete
   sessions immediately; this is the reason for server-side state instead of a signed token.
3. **CSRF: synchronizer token plus origin check.** Each session has its own CSRF token, returned
   by `/auth/login` and `/auth/me` (never in a cookie). Every unsafe method must send it as
   `X-CSRF-Token`. Requests and the WebSocket upgrade with an `Origin` that is neither the
   API's own host nor in `CORS_ORIGINS` are refused. `SameSite=Lax` is a third layer.
4. **Same-site deployment.** Because the cookie is `SameSite=Lax`, the console and the API must be
   one site: a reverse proxy serves the console and forwards `/api` (the console is built with
   `VITE_API_URL=/`). Cross-site deployment is not supported.
5. **Roles as a route table.** `delora_api.auth.roles.ROUTES` maps every operation id to the
   least role. One app-level dependency enforces it before request validation (a forbidden
   caller learns nothing from a 422). A route missing from the table is refused, and a test
   generated from the table calls every route with every role, so a new route cannot ship
   unclassified. The console reads `permissions` from `/auth/me` to hide what a role cannot do;
   the API remains the authority.
6. **Passwords.** argon2id (argon2-cffi defaults), 12 to 128 characters, not the username, not
   in a bundled breached list (46,887 lowercased entries of 12 or more characters from the
   SecLists xato 1M and NCSC 100k lists), no composition rules (NIST SP 800-63B).
7. **Brute force.** 10 wrong passwords in a row lock the account for 15 minutes; an Admin can
   unlock it (`PATCH /admin/users/{id}` `unlock`, or `delora-admin unlock`). Sign-in is limited to
   10 per minute per client address, job creation to 30 per minute per user. The limits are in
   process memory.
8. **First Admin from the server shell.** `delora-admin create-user` (password from a prompt or
   `--password-stdin`, never an argument). No default account exists.
9. **User action audit.** `user_actions` records sign-ins, failures, lockouts, user changes and
   every successful mutating or export request (by operation id) with user, time, address,
   request id and target. Admins read and export it in the console. It never records request
   bodies, passwords, designated roles or firewall verdicts.

## Consequences

- Migration `0003` adds `auth_sessions` and `user_actions.request_id`.
- Rate limits and lockout counters are per API process; several API processes behind one proxy
  multiply the sign-in allowance (lockout is in the database and is shared). Accepted for the
  supported single-API deployment; see the threat model.
- A locked account answers 423 instead of 401, which tells an attacker the username exists after
  ten failures. Accepted: the lockout is the larger protection and the event is audited.
- The console needs `style-src 'unsafe-inline'` because its component library sets inline
  styles; scripts stay `'self'` only.
- Threats and the ASVS L1 mapping: [THREAT_MODEL_CONSOLE](../../security/THREAT_MODEL_CONSOLE.md).

## Alternatives considered

- **JWT in local storage or a cookie.** Rejected: no server-side revocation for sign-out, role
  change or disable, and local storage is readable by any injected script.
- **Double-submit CSRF cookie.** Rejected in favour of a per-session token held server-side,
  which does not depend on cookie isolation between subdomains.
- **External identity provider (OIDC).** Out of scope for this increment; the route table and
  `Principal` keep it possible later.

## Changelog

- 1.0.0 (2026-12-12): accepted (I-33).
