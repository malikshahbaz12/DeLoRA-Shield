---
title: Operations console threat model
status: accepted
owner: Shahbaz
version: 1.8.0
last_updated: 2026-12-29
applies_to: v1.0.0-rc.1
---

# Operations console threat model

Scope: the operations console (`delora-dashboard`), the read and job API (`delora-api`), the
job worker (`delora-worker`) and their database, as of I-33. The firewall engine, the federated
clients and the chain tier have their own model ([THREAT_MODEL](../requirements/THREAT_MODEL.md),
chain section included) and are out of scope here, except where the
console can start work on them. Decisions: [ADR-016](../architecture/adr/ADR-016-accounts-and-sessions.md).

## System and trust boundaries

```
browser (console, same origin) ──HTTPS──> reverse proxy ──HTTP──> delora-api ──> database
                                                                     │            ▲
                                                                     └─ RUNS_DIR ─┤
                                                                         ▲        │
                                                                  delora-worker ──┘
```

- **B1, browser to proxy:** the only boundary exposed to the network. Everything crossing it is
  untrusted.
- **B2, proxy to API:** trusted network (same host or private network). The proxy terminates TLS
  and sets `Host` and the forwarded client address (uvicorn `--proxy-headers`).
- **B3, API and worker to database and RUNS_DIR:** trusted; both run as the service account.

Local mode removes B1 and B2: the API refuses to listen on anything but loopback, answers only to the names of this
computer (ADR-030), and there is one implicit Admin.

In containers ([ADR-024](../architecture/adr/ADR-024-packaging.md)) the proxy is Caddy, B2 is a private network
that no port leads into, and the database has a network of its own without a way to the internet. In local
mode the port is published on 127.0.0.1 only. People who may use Docker on the host can read everything:
they count as server operators.

## Assets

| Asset | Why it matters |
|---|---|
| A1 Run artifacts (`runs/`), firewall `audit.jsonl`, manifests | integrity of reported results (ADR-008) and audit trail |
| A2 Ground-truth labels (`runs/**/_labels`) | must reach only the evaluation endpoint (ADR-006) |
| A3 Studio database: scenarios, sessions, designated roles | scope lock 6 keeps designated roles here only |
| A4 Accounts: password hashes, sessions, CSRF tokens | console access |
| A5 User action audit (`user_actions`) | accountability for console actions |
| A6 `SECRET_KEY`, database credentials | forging or reading sessions, the whole database |
| A7 Compute (worker GPU and CPU time) | quick runs and Studio sessions are expensive |
| A8 Node keys and the updates of live runs (ADR-023) | an update that is accepted can change the shared model |

## Actors

| Actor | Access |
|---|---|
| Anonymous network user | can reach the proxy |
| Viewer, Analyst, Operator | signed in, rights per role |
| Admin | manages users, reads the user action audit and policies |
| Malicious web page | runs in a signed-in user's browser on another origin |
| Live node | a program on another computer with one node's key; may be controlled by an attacker |
| Server operator | shell on the host; creates the first Admin; trusted |

## STRIDE

| # | Threat | Asset | Mitigation | Test |
|---|---|---|---|---|
| S1 | Password guessing or credential stuffing | A4 | 10 sign-ins per minute per address; lockout after 10 failures for 15 min; breached-password list; 12-character minimum; a second factor whose codes work once, asked of Admins on new servers (ADR-027) | `test_lockout_after_ten_failures`, `test_login_is_limited_per_address`, `test_password_policy`, `test_sign_in_needs_the_code_and_takes_it_once`, `test_guessing_codes_locks_the_account` |
| S2 | Stolen or forged session cookie | A4 | random 32-byte cookie, `HttpOnly`, `Secure`, `__Host-`; DB stores only its HMAC; 12 h idle expiry; sign-out, role change, disable and password reset delete sessions | `test_login_sets_a_hardened_cookie_and_me_reports_the_user`, `test_logout_and_idle_expiry_end_the_session`, `test_role_change_password_reset_and_disable_end_sessions` |
| S3 | Default or weak deployment secret | A6 | server mode refuses an unset, short or placeholder `SECRET_KEY` and the `CHANGE_ME` database password; no default account | `test_server_mode_refuses_default_secrets` |
| T1 | Cross-site request from a malicious page (CSRF) | A3, A7 | per-session `X-CSRF-Token` on every unsafe method; `Origin` check on requests and the WebSocket; `SameSite=Lax` | `test_csrf_token_is_required_to_change_anything`, `test_cross_origin_changes_are_refused_in_both_modes`, `test_websocket_needs_a_session` |
| T2 | Injected script in the console (XSS) | A3, A4 | React escapes output; CSP `script-src 'self'` with no inline scripts; API answers `default-src 'none'`; session report has a hash-only CSP | `e2e/security.spec.ts`, `test_security_headers`, `test_report_csp_allows_only_its_own_style` |
| T3 | Path traversal into artifacts | A1, A2 | requests name ids, never paths; index checked to stay inside RUNS_DIR (I-13) | `test_traversal_is_404` |
| T4 | Tampering with run artifacts through the API | A1 | the API never writes outside `runs/lab` and `runs/studio`; reported results are not writable | `test_traversal_is_404` and the I-13..I-32 tests |
| R1 | A user denies starting or deleting something | A5 | user action audit: sign-ins, failures, lockouts, user changes and every successful mutating and export request, with user, time, address and request id | `test_user_actions_are_audited_without_designated_roles` |
| I1 | Ground-truth labels leak to the console | A2 | only the evaluation endpoint reads `_labels` (ADR-006); a test scans every other response | `test_no_ground_truth_in_any_response`, `test_labels_reach_only_the_evaluation_route` |
| I2 | Designated roles leak into engine artifacts or the audit | A3 | scope lock 6; the user action audit records operation ids and targets, never bodies | `test_user_actions_are_audited_without_designated_roles` |
| I3 | Error bodies leak internals | all | RFC 9457 problems without stack traces or paths; `/api/docs` off in server mode | `test_unknown_ids_are_problem_json_with_request_id` |
| I4 | Username enumeration | A4 | same 401 and the same argon2 cost for unknown users, wrong passwords and disabled accounts | by design (accepted residual: 423 after lockout) |
| I5 | Operational data leaks through public probes or metrics | all | `/healthz` and `/readyz` answer short reasons without paths, addresses or credentials; `/metrics` needs `DELORA_METRICS_TOKEN` in server mode (constant-time compare; off when unset); the System page is Admin only (I-34) | `test_readyz_without_lab_needs_no_worker_but_a_writable_runs_dir`, `test_metrics_server_mode_needs_the_token` |
| I6 | Secrets in logs | A4, A6 | values of keys naming a credential are redacted by the formatter; passwords, cookies and tokens are never logged (I-34) | `test_no_secret_reaches_the_logs` |
| I7 | A backup archive leaks hashes and Studio data | A3, A4 | archives are written mode 0600 and hold no sessions or `SECRET_KEY`; restore verifies checksums and refuses a tampered archive (I-34) | `test_backup_restore_round_trip`, `test_restore_checks_runs_workers_archive_and_revision` |
| D1 | Job flooding exhausts compute | A7 | 30 job-creating requests per minute per user; Operator role needed; Studio limits on nodes and rounds | `test_job_creation_is_limited_per_user`, `test_out_of_range_nodes_are_rejected` |
| D2 | Large or strange requests exhaust memory or end in internal errors | API | a request holds at most 1 MiB; every number, text and list has a limit that the API description names; a scenario file is measured with all its repetitions before it is used; preferences 64 KiB and 32 levels | `test_every_input_has_a_limit`, `test_no_value_in_a_body_ends_in_a_server_error`, `test_preferences_are_per_user` |
| E1 | A role calls a route above it | all | one dependency checks the route table on every route; a route missing from the table is refused; a generated test calls every route with every role | `test_every_route_enforces_its_role` |
| E2 | An Admin removes the last Admin or themself | A4 | 409 `last-admin`, 409 `self-disable` | `test_role_change_password_reset_and_disable_end_sessions` |
| S4 | Somebody sends an update without a key, or in the name of another node | A8 | the key says who is speaking; only its sha256 is stored; an update whose header names another node, round or model is refused; 30 wrong keys per minute per address | `test_a_wrong_or_withdrawn_key_is_refused`, `test_an_update_in_another_nodes_name_is_refused` |
| T5 | An update is changed on the way, or sent twice | A8 | TLS; sha256 of the body compared with the announced one; one update per node and round, held by a unique index | `test_a_changed_file_is_refused`, `test_a_second_update_is_refused` |
| T6 | A node sends a poisoned update | A8 | the firewall judges every update (Stage 0, 1 and, where the policy has it, 2); no round is judged with fewer updates than Stage 1 needs; the operator can withdraw a key | `test_a_round_needs_as_many_updates_as_stage_1`, the engine's own tests |
| I8 | A node learns how near it is to a threshold, or reads another node's update | A8 | a node is told only that its update arrived; its key opens the round's adapter, the frozen head and its own upload, nothing else | `test_a_node_is_not_told_its_verdict` |
| D3 | Very large or endless uploads | API | body read in parts and cut off at `LIVE_MAX_UPDATE_BYTES`; the header of the file is bounded; nothing is kept from a refused upload | `test_a_large_update_is_refused` |
| D4 | One small request ends the program: thousands of nested brackets overflow the stack | API, bridge | every program keeps Python's limit of 1000 calls, which `py_ecc`, a part of eth-account, raises to 100,000 when it is imported (`delora_common/recursion.py`). Until 2026-12-29 the API and the bridge ran without it, and an anonymous request of 100 KB ended the API | `test_deep_nesting_is_stopped_and_does_not_end_the_program`, `test_nested_brackets_are_refused_and_the_api_goes_on` |
| D5 | One node's file stops the judging of a round for everybody | A8 | the reader of update files accepts only a header as safetensors writes it and turns everything else into the one error its callers expect: the route answers 422, Stage 0 gives REJECT. Until 2026-12-29 one odd entry in a header ended the judging with an error | `test_a_file_that_only_looks_like_an_update_is_refused_at_the_door`, `test_a_hostile_header_is_rejected_and_does_not_stop_the_round`, `test_update_reader.py` |
| S5 | A web page elsewhere points its own name at 127.0.0.1 and speaks to the console in local mode (DNS rebinding) | A1, A3, A7 | in local mode the API answers only to this computer's names, every other one gets 421 before anything else is looked at ([ADR-030](../architecture/adr/ADR-030-own-names.md)); the web server of the containers does the same. Until 2026-12-29 the API without containers did not, and such a page could read **and change** everything: its `Origin` and `Host` agree | `test_local_names.py`, `scripts/check_containers.sh local` |
| T7 | A changed or vulnerable part gets into an image | all | bases pinned by digest, libraries by the lock files; the build context is an allow-list; CI scans images, libraries and the git history; the release workflow lists the contents (SBOM) | CI jobs `containers`, `supply-chain` |
| I9 | A secret ends up in an image or in the repository | A6 | `.dockerignore` lets only named folders in; secrets come from `deploy/.env` (mode 600, never in git); gitleaks reads every commit | `make scan-secrets` |
| E4 | A program that was taken over gets out of its container | all | no root, no capabilities, no new privileges, read-only root file system, no access to Docker | `scripts/check_containers.sh` (user), `deploy/compose.yml` |
| E3 | Local mode exposed to the network | all | settings refuse a non-loopback host in local mode | `test_local_mode_is_loopback_only_and_signed_in_as_local_admin` |

## OWASP ASVS 4.0.3 Level 1 mapping

Only the chapters that apply to the console. "n/a" means the feature does not exist.

| ASVS | Requirement (short) | Status |
|---|---|---|
| V2.1.1 | passwords at least 12 characters | met (12) |
| V2.1.2 | at least 64 characters allowed | met (128) |
| V2.1.3, V2.1.4 | no truncation; any printable Unicode | met |
| V2.1.7 | checked against breached passwords | met (bundled list, offline) |
| V2.1.9 | no composition rules | met |
| V2.1.5, V2.1.6 | users can change their password, current one required | met (`POST /auth/password`) |
| V2.2.1 | anti-automation against credential attacks | met (rate limit and lockout) |
| V2.2.2, V2.3.x, V2.5.x, V2.8.x | weak authenticators, recovery flows, OTP | n/a (no recovery flow; an Admin resets) |
| V2.4.1 | passwords stored with an approved KDF | met (argon2id) |
| V2.10.x | no default service credentials | met (no default account; default secrets refused) |
| V3.1.1 | session token never in the URL | met |
| V3.2.1, V3.2.3 | new token on sign-in; stored in a cookie | met |
| V3.3.1, V3.3.2 | sign-out and idle timeout end the session | met (12 h idle) |
| V3.4.1..V3.4.5 | `Secure`, `HttpOnly`, `SameSite`, `__Host-`, path | met |
| V3.5.x | token-based sessions | n/a |
| V3.7.1 | re-authentication for sensitive changes | met for password change; Admin actions rely on the session (accepted) |
| V4.1.1..V4.1.3 | access control enforced server-side, least privilege, deny by default | met (route table, fail closed) |
| V4.2.1 | no IDOR on sensitive data | met (ids are looked up in indexes; users can only read their own preferences) |
| V4.2.2 | CSRF protection | met (token and origin check) |
| V4.3.1 | admin interfaces protected | met (Admin role) |
| V5.1.x, V5.3.x | input validation, output encoding | met (Pydantic models, React escaping, problem bodies) |
| V5.2.x, V5.5.x | sanitisation, deserialisation | met (YAML scenario import uses `safe_load` and a schema) |
| V7.1.1, V7.1.2 | no credentials or session tokens in logs | met (logs carry ids, never passwords or cookies) |
| V7.4.1 | generic error message | met (RFC 9457 without internals) |
| V8.2.1 | no caching of sensitive data | met (`Cache-Control: no-store`) |
| V9.1.x | TLS for all client connections | met in the server set-up of INSTALL (Caddy, HTTP is sent to HTTPS, HSTS); with another proxy it is the operator's task |
| V12.x | file upload | scenario import: size limit and schema; updates of live nodes: key, size limit, sha256, safetensors header only (never pickle), own file name |
| V13.1.x, V13.2.x | API: method and content-type checks, CSRF | met |
| V14.4.x | security headers (CSP, `nosniff`, HSTS, frame, referrer) | met (see API.md conventions) |

## Accepted risks

| Risk | Why accepted |
|---|---|
| A node's key is a bearer secret: whoever has it is that node | one key per node, shown once, withdrawn with one click; its updates still pass the firewall |
| A node can lie about how many examples it used and how long it trained | both are shown as the node's own words and change neither the verdict nor the weight in the merge |
| Console CSP allows `style-src 'unsafe-inline'` (ZAP 10055 is a WARN) | the component library sets inline styles; scripts remain `'self'`, so an injected style cannot run code |
| Rate limits per API process, in memory | the supported deployment runs one API process; lockout itself is in the database |
| 423 after lockout reveals that a username exists | only after ten failures, which are audited; the lockout protects the account |
| The second factor does not stop a false sign-in page that passes the code on at once | security keys (WebAuthn) would; they need a library that the proposal does not name. An older installation asks nobody for a second factor until `DELORA_REQUIRE_SECOND_FACTOR` is set |
| Admin actions without re-authentication | sessions are short-lived (12 h idle), audited and protected by CSRF |
| Pillow 13.0.0, CVE-2026-137940 (medium): a crash in `ImageMath` with a hostile TIFF | it comes with matplotlib, which only writes our own figures; no program here opens an image file or calls `ImageMath`. The scan ignores this number only |
| Eight known faults in the libraries inside Caddy 2.11.9 | none is in a part that is used here; each has its reason and a last day (2027-03-31) in `.trivyignore.yaml`. They go with the next Caddy release |
| Faults in Debian's and Ubuntu's packages that have no fix yet | nothing to install; the images take the updates of the day they are built, so build them again regularly. The scan reports a fault as soon as a fix exists |
| Everyone who may use Docker on the host is a server operator | that is how Docker works; INSTALL says whom to add |

## Verification

- `delora-api/tests/test_auth_i33.py` (roles generated from the route table, CSRF, origin,
  lockout, rate limits, secrets, headers, audit, CLI).
- `delora-dashboard/e2e/security.spec.ts` (an injected inline script and inline handler are
  blocked by the CSP) and `e2e/auth.spec.ts` (sign-in, cookie flags, admin pages, sign-out).
- CI job `security`: the two E2E specs against a server-mode API behind the preview proxy, then
  the OWASP ZAP baseline scan; `scripts/zap_no_high.py` fails the job on any High alert.
- CI job `containers`: both set-ups of [INSTALL](../../INSTALL.md) started from nothing and looked at from
  outside (`scripts/check_containers.sh`), the sign-in E2E over HTTPS, a trial restore, and Trivy on the images.
- CI job `supply-chain`: gitleaks over the whole history, pip-audit, npm audit, licences, alert rules.

State on 2026-12-24, run by hand: images without an unhandled high or critical fault that has a fix; npm audit 0;
pip-audit 1, accepted above; gitleaks 24 findings in 144 commits, all looked at: Anvil's published keys, public
addresses and one file name, no secret (`.gitleaksignore`). On 2026-12-27 the browser and API tests of this document
passed, and the scans found nothing new (167 commits).

## Changelog

- 1.8.0 (2026-12-29): row D2: every input has a limit, and which tests prove it. Before, the row claimed limits that
  some models did not have.
- 1.7.0 (2026-12-29): D5: an update file that stopped the judging of a round.
- 1.6.0 (2026-12-29): D4: a request of nested brackets.
- 1.5.0 (2026-12-29): S5 was wrong for a start without containers, and is closed now (ADR-030).
- 1.4.0 (2026-12-27): second factor at sign-in (ADR-027) and the keys of validators (ADR-026).
- 1.3.0 (2026-12-24): containers: S5, T7, I9, E4, accepted findings of the scans, two CI jobs (P6-04).
- 1.2.0 (2026-12-23): nodes on other computers (ADR-023): A8, S4, T5, T6, I8, D3.
- 1.1.1 (2026-12-22): link to the chain threats (P4-08).
- 1.1.0 (2026-12-13): I5 to I7: probes, metrics, logs and backups (I-34).
- 1.0.0 (2026-12-12): first version (I-33).
