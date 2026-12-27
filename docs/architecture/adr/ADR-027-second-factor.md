---
title: "ADR-027: A second factor at sign-in"
status: accepted
owner: Shahbaz
version: 1.0.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# ADR-027: A second factor at sign-in

**Status:** Accepted (asked for by the team on 2026-12-27). Adds to the accounts of server mode; local mode has none.

## Context

A stolen password opened the console. An Admin can create accounts and start live runs, so a password alone is
too little on a server that others can reach.

## Decision

1. **Codes of an authenticator app** (TOTP, RFC 6238: SHA-1, 6 digits, 30 seconds). Every common app takes them. The
   code is about 100 lines on Python's standard library, checked against the RFC's test values, so no
   library is added.
2. **A code works once**, and for its own step and the one before and after it. The last step used is kept.
3. **Ten recovery codes**, each for one sign-in, shown once and stored as keyed hashes.
4. **Wrong codes count as failed sign-ins**, so ten of them lock the account for 15 minutes. That a second factor
   exists is said only after the right password.
5. **The secret is stored masked** with a key made from `DELORA_SECRET_KEY`. A copy of the database alone does not
   give it away. A new `DELORA_SECRET_KEY` therefore makes every second factor useless.
6. **Everybody may set one up; `DELORA_REQUIRE_SECOND_FACTOR`** (`none`, `admin`, `all`) says who must. Until then the
   API refuses such a user everything but the account itself. The default stays `none`, so no
   installation locks its users out by an update. `deploy/new-env.sh` writes `admin` for a new server.
7. **Lost phone and lost codes:** an Admin removes the factor on the Users page, or somebody with a shell on the
   server types `delora-admin reset-second-factor`. Both are in the user action audit.
8. **No QR picture.** It would need a library. The key is typed in, or the link opens the app on the phone.

A code can still be given away on a false sign-in page. Security keys (WebAuthn) would prevent that; they need a
library and are left out.

## Changelog

- 1.0.0 (2026-12-27): first version.
