---
title: "ADR-030: In local mode the API answers only to this computer's names"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-29
applies_to: v1.0.0-rc.1
---

# ADR-030: In local mode the API answers only to this computer's names

**Status:** Accepted (2026-12-29; Q-1 of the [quality plan](../../refinement/QUALITY_PLAN.md)). Adds to ADR-016.

## Context

Local mode has no accounts. It relies on one fact: only this computer can reach the API, because it listens on a
loopback address. A browser on this computer is a hole in that rule. A page of `evil.example` can let its own name point
at 127.0.0.1 a moment after it was opened (DNS rebinding). For the browser the API is then the page's own server:

- the page may read every answer, because the origin is the same;
- its `Origin` is `http://evil.example:8000`, and `Host` is `evil.example:8000`. The API compares the two to tell its own
  console from other pages (ADR-016), and they agree.

The threat model said that such a page can read but not change anything. The test of 2026-12-29 showed that it could do
both: `POST /studio/presets/clean-20/instantiate` answered 201. The containers were safe, their web server answers only to
`localhost` and `127.0.0.1`. The hole was `make dev`, `make api` and every other start without containers.

## Decision

1. **In local mode the name in `Host` must be one of this computer's**: `localhost`, a loopback address (`127.0.0.0/8`,
   `[::1]`), or a name in the new setting `DELORA_API_LOCAL_NAMES`, a JSON list that is empty by default. A page cannot
   choose this header; it holds the name the page was opened by.
2. **Every other name gets 421 `unknown-name`** and a sentence that names the setting. A WebSocket is closed before it
   opens. The request is counted and logged like any other, with `refused` in place of the route.
3. **The check stands in front of everything** (`delora_api/names.py`), the shared answers of ADR-029, the health checks
   and the interactive documentation too.
4. **Server mode does not ask.** There the web server knows the names of the installation, every reader has an account,
   and the `__Host-` cookie is never sent to another name.

## What else was considered

- **To compare `Origin` with the list of consoles only.** It would close the changes but not the reading: a page may read
  its own origin without sending `Origin` at all.
- **To allow every IP address.** An address cannot be pointed elsewhere, so it would be safe. But local mode listens on
  loopback only; another address in `Host` means that something in between forwards strangers' requests to a console
  without accounts. Whoever wants that writes the name down.
- **A password in local mode.** It would protect more, and every start on one's own computer would cost a sign-in. Whoever
  needs accounts uses server mode.

Others closed the same hole the same way: [Vite](https://redirect.github.com/vitejs/vite/commit/bd896fb5f312fc0ff1730166d1d142fc0d34ba6d)
with `server.allowedHosts`, the
[MCP libraries](https://ts.sdk.modelcontextprotocol.io/v2/api/@modelcontextprotocol/server/server/middleware/hostHeaderValidation.html)
with a list of the three loopback names. NCC Group names the check of `Host` as the protection for services without
accounts ([Singularity](https://github.com/nccgroup/singularity/wiki/Preventing-DNS-Rebinding-Attacks)).

## Consequences

- A console that is opened by another name on purpose, through a tunnel or a line in the hosts file, needs an entry in
  `DELORA_API_LOCAL_NAMES`. A tunnel that keeps `localhost` works as before.
- Tests that call the application without a server name themselves `testserver`; their set-up lists that name.

## Changelog

- 1.0.0 (2026-12-29): first version.
