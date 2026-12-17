---
title: Hand-over files
status: living
owner: Shahbaz, Waqar
version: 1.0.0
last_updated: 2026-12-17
applies_to: PROMPT_PACK 2.0.0
---

# Hand-over files

A phase session writes a hand-over file here when a work package (WP) needs something only a person can do: a run on the lab-PC GPU, a `sudo` install, faucet funds and keys, interviews, an outside tester or a decision. The WP is then marked `waiting-user` in [PROGRESS.md](../PROGRESS.md) and the session continues with every other WP.

## File name

`<WP id>.md`, for example `P1-01.md`. One file per WP. If a WP needs several separate steps, number them H1, H2, ... inside the file.

## Required sections

1. **WP and why you are needed.** The WP id, its row in the plan, and the one reason the agent cannot do it (for example "needs sudo" or "needs a CUDA GPU").
2. **Before you start.** Machine, branch and commit to use, time and disk needed, anything to install first.
3. **Exact commands or checklist.** Copy-and-paste commands in order, each with what you should see. Secrets are never typed on a command line: the file says which environment variable or keystore path to set and how.
4. **Files expected back.** Every file or folder the agent needs, with its expected name, and how to check it is complete (for example a sha256 manifest).
5. **Where to put them.** The exact path in the repository or on this machine (run folders go under `runs/` and are imported with `delora-admin import-run` once P1-09 exists; they are not committed).
6. **What the agent does on return.** The "Ingest <WP id>" step: the checks it runs, what it publishes, and the ledger update. Results are reported as measured, including failures.
7. **Changelog.**

## Returning the work

Put the files where section 5 says, then start a session with `Ingest <WP id>` followed by the phase prompt's Part B for that WP. Nothing produced by you is ever estimated or filled in by the agent: if a file is missing, the WP stays `waiting-user`.

## Changelog

- 1.0.0 (2026-12-17): first version (P0 closeout).
