---
title: Quality plan
status: accepted
owner: Shahbaz, Waqar
version: 1.19.0
last_updated: 2026-12-31
applies_to: v1.0.0-rc.1
---

# Quality plan

For the two team members and the supervisor. On 2026-12-29 the whole system was tested as a stranger would use it and
as an attacker would misuse it. This plan lists every fault that was found, decides how each one is repaired, and says
how we prove it. The training of Stage 2 is not part of it.

The packages in [section 5](#5-packages) are numbered in the order in which they are carried out. Each ends with a
commit on `main`. Their state is kept in [section 4](#4-order-and-state).

## 1. How the system was tested

| Check | Size | Outcome |
|---|---|---|
| Stage 1 computed again by separate code | 810 rounds, 13,625 updates | same verdict every time; scores differ by at most 4e-16 |
| Answers of the API against the files on disk | 266 runs, 661 rounds, 10,645 client lines | equal, except the line numbers (F3) |
| Results page against the run files | 336 numbers | equal |
| Every route with every role, and from a foreign origin | 485 calls | as the access table says |
| Wrong, odd and huge input | 35,378 requests, on SQLite and PostgreSQL | four ways to a 500 answer (F2) |
| A live round under attack: wrong hash, another node's file, a cut connection, eight files at once | about 340 requests | nothing false was accepted; NaN and missing layers rejected, copied updates quarantined, the real one allowed; one way to a 500 answer (F28) |
| Requests that no program expects: nested brackets, NUL characters, 60 MB for a sign-in, a scenario file that repeats itself | about 60 requests | one request ended the API (F47); no limit on the size (F48); internal errors (F49, F50) |
| Update files that no program writes: damaged bytes, odd headers and metadata; then whole rounds with numbers at the edge of what a file can hold | 21,376 files; 6,140 rounds | one file in seven stopped the judging of its round (F51); no number did, and nothing that is not finite was merged |
| Every control of a page pressed once | 16 pages; 21 visits more with the four roles of a signed-in server; six pages in Firefox | none dead, none without a name |
| Every page while the API is slow, failing or empty | 20 pages | four wait for ever (F19); three jump too much while loading, six a little (F9) |
| Pages at 390, 768, 1440 and 1920 px | 16 pages | as designed, except F16, F25 to F27, F39 |
| Keyboard, WCAG 2.2 AA rules new since 2.1, high contrast | all pages | F23, F24, F36 |
| Security scan (OWASP ZAP baseline), signed in | 68 rules | 63 passed, 5 notes, none high |
| Names of 120 characters, 440 sessions, 160 scenarios | | F33, F35 |
| 45 minutes of steady use, with a quick run every 45 s | about 360 requests a minute, 59 quick runs | 15,215 good answers, 994 refusals as expected, no failure; memory in F37 |

What the tests of the [release verification](../RELEASE_VERIFICATION.md) say still holds; this plan adds to it.

### The console against the approved design

Compared with the [redesign plan](REDESIGN_PLAN.md), task by task, on the pictures of all pages.

| Part of the design | State |
|---|---|
| Palette, display, surfaces, the threshold line in every drawing (tasks 1, 2) | as planned; the line and the words vanish in high contrast (F36) |
| Frame and Overview (3) | as planned; the frame appears late, after a blank window (F7) |
| Spectral, Clients, drawer (4) | as planned; an empty strip under the spectrum (F16) |
| Model, Attack monitor, wall of a session (5 to 7) | as planned |
| Comparison (8) | as planned; the names run into the words beside them at tablet size (F39) |
| Benchmarks, Policy, Live nodes, sign-in, Studio lists (9) | as planned; the page of live nodes jumps while loading (F9) |
| Chain and ledger (10), one display per page (11) | as planned |
| "Loading keeps the final layout; an error says what to do next" ([development plan](DEVELOPMENT_PLAN.md)) | not yet: F9, F17, F18, F19 |

## 2. What was found

Weight **A**: can do harm or stops somebody's work. **B**: wrong or confusing. **C**: finish.

| # | What a person meets | Cause | Weight | Package |
|---|---|---|---|---|
| F40 | Without containers, a web page on the internet can read the local console **and start runs in it**, by pointing its own name at 127.0.0.1 (DNS rebinding) | local mode does not look at the name it is asked by; the `Origin` check compares two values the page controls | A | Q-1 |
| F47 | One anonymous request of 100 KB ends the API: `[[[[…` overflows the stack | `py_ecc`, a part of eth-account, raises Python's limit for nested calls from 1000 to 100,000 for the whole process | A | Q-2b |
| F51 | One node of a live round can stop the judging for all the others: a file with right metadata and one odd entry in its header is accepted, and then the first stage ends with an error in place of REJECT | the reader of update files knew two ways in which a header can be wrong; the others came out as errors that nobody expects | A | Q-2c |
| F19 | An old, mistyped or not yet started run in the address: "Reading the round" for ever on Overview, Spectral, Clients, Model | the pages know "no runs at all", not "not this run" | A | Q-2 |
| F18 | "Loading runs…" for ever when the list of runs fails | no failed state in the run control | A | Q-2 |
| F17 | One failure shows up to four errors, each with its own Retry | each panel asks for itself | B | Q-2 |
| F42 | While a round is trained, Overview, Spectral, Clients and Audit log show red errors with a Python command, and the Attack monitor says "No firewall judged this round". A round that was stopped weeks ago is "under way" for ever | the pages know one kind of "no result"; the API takes every folder without a manifest for work in progress | A | Q-2a |
| F43 | The run control shows a live run, and a session in its first round, by their id instead of their name | the name is asked for only once the run has a manifest, and never for live runs | B | Q-2a |
| F44 | A round that let too few updates through for a robust merge is shown as a new model whose "file was not saved"; a stopped round is listed as "judged only" | the API called every record of a merge a merge, and the list of versions knew no round without verdicts | B | Q-2a |
| F45 | When a round is written while somebody asks about its run, it can be missing from the model versions and the audit log for everybody until the round after it | answers are shared between readers, and one of them was made from the list of rounds of a moment earlier | B | Q-2a |
| F46 | Whoever has the Attack monitor or the Audit log open before a run's first round is written reads "Not Found: no experiment with id …" until the round is judged | an answer that failed is never asked for again, and only the list of rounds noticed that the run is there by now | B | Q-2a |
| F2 | Four kinds of too large numbers give "Internal server error" (offset, cursor, rounds of a node, case number) | no upper limit | B | Q-3 |
| F48 | A sign-in of 60 MB is read into memory as a whole (180 MB more for each such request); a few at once take a server down | only a node's update has a largest size; in front, the web server lets 70 MB through | A | Q-3 |
| F49 | A NUL character in a name, an id or a filter gives "Internal server error" at eleven places on PostgreSQL, also at the sign-in | PostgreSQL cannot store it, and nobody looks | B | Q-3 |
| F50 | A scenario file of 350 characters that repeats itself gives an answer of 52 MB; one of 2 MB is read for 8.5 s; deep nesting in a file or in the preferences gives "Internal server error" | the file may say everything ten times over, and its size is limited thirty times above what 60 nodes need | B | Q-3 |
| F28 | The same when a node claims a number of samples beyond 64 bits | no limit on what a file says about itself | A | Q-3 |
| F34 | A name may hold invisible characters that turn the reading direction around | only the length is checked | B | Q-3 |
| F32 | On `http://` in a local network, copy buttons do nothing and say nothing; a new node's key is shown once and copied that way | browsers offer the clipboard on HTTPS and localhost only | A | Q-4 |
| F35 | With 440 sessions every page of the Studio loads 2.4 MB again and again and grows to 16,000 px | lists without a limit, each session with its whole roster; one query per scenario | A | Q-5 |
| F29 | Every browser tab and every history entry has the same name | the title is never set | B | Q-6 |
| F30 | A new page opens half-way down; Back does not return to the place | nobody keeps the scroll position | B | Q-6 |
| F31 | A screen reader is not told that the page changed | no announcement | B | Q-6 |
| F23 | Going backwards with the keyboard, the focused control can be hidden behind the top bar (WCAG 2.4.11) | the browser does not know that the bar covers the top | A | Q-6 |
| F3 | "Line 0" is the first line of the audit log on the screen; every editor calls it line 1 | the API's position is shown as it is | B | Q-7 |
| F13 | Two ways to write a time on one page; dates follow the browser's language | two formats | C | Q-7 |
| F14, F15 | Settings: an empty address of the API, raw words such as `not_deployed`, holes in the layout | | C | Q-7 |
| F20, F22 | A stopped session "waits for its first round"; quick runs say `synthetic`, `backdoor` | | C | Q-7 |
| F21 | Deleting a scenario opens the browser's own grey box | `window.confirm` | C | Q-8 |
| F41 | Two people change one scenario: the first one's changes are lost without a word | the last save wins | B | Q-8 |
| F4 | The API's own description names the wrong type for errors and leaves out most of them | only the good answers are described | B | Q-9 |
| F5 | `python -m delora_api --help`, or a typing mistake, starts a server; `drill_page.py --help` overwrites a document | no argument parser | B | Q-10 |
| F1 | The first page after a start waits about 2 s | PyTorch is loaded inside the first request | C | Q-11 |
| F6 | Sessions that ended stay in the database for ever | the cleaning exists, nobody calls it | C | Q-11 |
| F12 | The parts call themselves 0.4.0, 0.5.0 and 1.0.0-rc.1 | eight files with a version each | B | Q-12 |
| F7 | A blank window at the first load, and again until the account is known | nothing is drawn before the code arrives | B | Q-13 |
| F9 | Pages jump while loading: Spectral 0.24, Live nodes 0.24, Clients 0.12, six others 0.05 to 0.10 (layout shift; good is at most 0.1) | banners and lists that push the page down; grey placeholders of another shape | B | Q-13 |
| F10 | With "reduce motion" on, a page is too wide for a moment | the rule shortens movements instead of removing them | C | Q-13 |
| F24 | The handle that makes a column wider is 6 px wide (WCAG 2.5.8 asks for 24) | | B | Q-14 |
| F52 | At 1440 px the list of scenarios cuts its last column, the date | | B | Q-14 |
| F53 | A notice that comes up under a resting pointer stays for good and covers what lies below, such as "Next" in the audit log. Once one was dismissed with its button, every later one stays | | B | Q-6 |
| F54 | Several people who add a node at the same moment are all told "created", but only some of the nodes are kept, in scenarios and in running sessions | each change wrote the whole list as it had read it before | A | Q-8 |
| F55 | Whoever closes a dialog, a drawer or the command palette with the keyboard starts again at the top of the page: the focus is lost | Radix gives it back only to a trigger of its own | B | Q-8 |
| F56 | A notice can lie over the control that has the focus, for as long as it stands there: who works with the keyboard does not see where they are | found by the browser tests on a complete server, where somebody else's session finished at that moment | B | Q-8 |
| F57 | A quick run that is cancelled while it waits can still be started. A run that ends at the moment it is cancelled is stored with one end and reported with the other (22 of 40 tries) | the queue read a job first and changed it in a second step | B | Q-8 |
| F58 | When a proxy answers 503 in place of the API, the whole console breaks off ("Cannot read properties of undefined") | `/readyz` was told apart by its status alone; found by the more exact types of Q-9 | B | Q-9 |
| F60 | A Studio session whose last round is judged can stand as "Paused" for ever: it cannot go on and is never "Finished". A session that is paused, stopped or continued at the moment its work ends can keep the wrong word too | the API read the session first and its job afterwards, and wrote its own conclusion over what the worker had written in between; found by the first run in Firefox | B | Q-8 |
| F59 | In the forms of the Studio the browser reports that the page tried to run code made from a text (Firefox writes it, Chromium does not) | the library that checks the forms looks whether it may; our security rule stops it | C | Q-16 |
| F61 | When the browser takes the graphics memory away (driver reset, a laptop that wakes up), the 3D view is empty and stays empty, without a word, until somebody drags in it | nothing listened to that event; found while the messages of the 3D library were listed | B | Q-16 |
| F62 | A link to a scenario, a session or a comparison that somebody deleted gives the wrong advice ("Check the run and the round in the top bar") and no way on; a link to a live run that is not there shows another one without a word, and one with an endless name made the page three times too wide | one sentence for every "not found"; the page took the first run of the list instead | B | Q-8 |
| F63 | `make scan-libraries` and the same step of CI fail since the middle of December, although nothing of ours changed | four new advisories against `ws`, which `viem` brings along in one exact version. The console never contained it (a browser has its own WebSocket); only the tests and tools use it | C | Q-19 |
| F64 | A quick run whose program was ended because memory ran out fails with "worker exited with -9" | the number of the signal was passed on as the reason; found by giving a worker 300 MB | C | Q-17 |
| F65 | The local chain writes its whole file every 5 seconds, also when nobody uses it: at 48 MB that is about 800 GB a day. It writes over the old file, so a power cut can leave half of one | Anvil's own `--state-interval`. It also kept the balances of every old block, a good part of its memory | B | Q-17 |
| F66 | After the local chain lost its last seconds (killed, power cut), a round that was settled in them stays "settled" in the console, and no later round of any run is ever settled | the bridge removed the lost events, but opened only unsettled rounds again; so the operator's transactions kept a gap in their numbers. Found by letting the chain reach its new limit | A | Q-17 |
| F33 | A long name without spaces makes a page three times too wide and covers the sort buttons | no limit for name columns, no break in titles | B | Q-14 |
| F16, F25 to F27, F39 | Smaller faults of layout at 390, 768 and 1440 px | see the package | C | Q-14 |
| F36 | In high contrast, words, axes and lines in charts are dark on black | our colours are not replaced inside drawings | A | Q-15 |
| F8, F11 | A type is imported from a library we do not name; a warning of a library in the browser's log | | C | Q-16 |
| F37 | The API grows from 190 MB to between 500 and 1,000 MB. In the endurance test it reached 903 MB after 10 minutes, fell to about 505 MB and ended at 470 MB; the worker fell from 773 to 563 MB | to be decided by measurement; it did not go on growing | C | Q-17 |

## 3. Global constraints

These hold for every package.

- **Nothing that works is removed or renamed.** New fields, options and routes are added; old addresses, keys and
  answers stay. `tests/baseline/surface.json` guards it.
- **Locked:** the firewall's maths, thresholds, policies and verdict meanings; attack, partition, training and
  aggregation code; recorded configs and results; the contracts in `delora-contracts/src`. A fault there is reported,
  not repaired. The golden verdict test stays byte-identical.
- **The firewall never sees ground truth** (ADR-006), and every number on a screen comes from a run file through the API
  (ADR-008).
- **Test first.** Each repair starts with a test that fails for the reason given above.
- **No new library.** The technologies are those of the [requirements](../requirements/REQUIREMENTS.md).
- **The approved look stays:** flat token colours, the midnight frame, one display per page, no gradients, glow, purple,
  dark mode, emoji or marketing words. Digits never stand directly in a page's text.
- **Honest labels stay:** Simulated, Fast preview, `SINGLE_HOST_SEQUENTIAL_SIMULATION`.
- Everything is written in simple English and changes its document in the same commit.

## 4. Order and state

| Package | Repairs | State |
|---|---|---|
| **First: what can hurt** | | |
| Q-1 Only this computer's own names in local mode | F40 | done |
| Q-2 A run that is not there | F17, F18, F19 | done |
| Q-2a A round without verdicts | F42 to F46 | done |
| Q-2b No request ends the API | F47 | done |
| Q-2c No update file stops a round | F51 | done |
| Q-3 A limit for every input | F2, F28, F34, F48, F49, F50 | done |
| Q-4 Copying without HTTPS | F32 | done |
| Q-5 Lists that stay quick | F35 | done |
| **Second: what is wrong or unclear** | | |
| Q-6 Name, position and focus of a page | F23, F29, F30, F31, F53 | done |
| Q-7 Lines, times and words | F3, F13, F14, F15, F20, F22 | done |
| Q-8 Changing and deleting a scenario | F21, F41, F54, F55, F56, F57, F60, F62 | done |
| Q-9 The API describes its errors | F4, F58 | done |
| Q-10 Every command explains itself | F5 | done |
| Q-11 Start and housekeeping | F1, F6 | done |
| Q-12 One version | F12 | done |
| **Third: finish** | | |
| Q-13 Loading without jumps | F7, F9, F10 | done |
| Q-14 Small windows and long names | F16, F24 to F27, F33, F39, F52; on a phone the button of a warning squeezes its text, and a run id breaks at its hyphens | done |
| Q-15 High contrast | F36; in the same mode the words of disabled buttons and every mark of what is chosen | done |
| Q-16 A quiet browser log | F8, F11; F59: the forms tried `eval`, which our own security rule stops; F61: a lost 3D view | done |
| **Fourth: proof** | | |
| Q-17 Memory over hours | F37, F64, F65, F66 | done |
| Q-18 Firefox in the browser tests | its first runs found F59 and F60 | done |
| Q-19 Everything again | F63 | done |

A package is done when its tests passed, the suites of the parts it touched passed, its documents are changed and the
commit is on GitHub.

## 5. Packages

### Q-1 Only this computer's own names in local mode

Local mode has no accounts, because nobody but the person at the computer can reach it. A browser breaks that rule: a
page of `evil.example` whose name is pointed at 127.0.0.1 speaks to the API as if it were its own server. The containers
already refuse it (421). Vite and the MCP libraries closed the same hole in the same way.

**Decision ([ADR-030](../architecture/adr/ADR-030-own-names.md)).** In local mode the API answers only if it was asked
by `localhost`, a loopback address, or a name in the new setting `DELORA_API_LOCAL_NAMES` (empty by default). Every other
name gets 421 `unknown-name`, a sentence that names the setting, and nothing else. A WebSocket is refused before it
opens. The check stands in front of everything, the shared answers of ADR-029 too. Server mode is not touched: there the
web server knows its name and the cookie belongs to the host.

- Files: new `delora-api/src/delora_api/names.py`; `settings.py`, `app.py`; `THREAT_MODEL_CONSOLE.md` (S5 was wrong: it
  said changes are refused), `CONFIGURATION.md`, `API.md`.
- Interfaces: `is_own_name(host: str, names: Collection[str]) -> bool`; `class LocalNames` (ASGI, outermost).
- [x] `test_a_foreign_name_reads_nothing`, `…changes_nothing`, `…hears_no_events`, `…gets_no_answer_from_memory`: GET,
  POST and WebSocket with `Host: evil.example:8000` and the matching
  `Origin`: 421 (WebSocket closed), no row written, also for an address that is answered from memory
- [x] `test_this_computers_names_are_answered`: `localhost`, `LOCALHOST`, `127.0.0.1`, `[::1]`, each with and without port
- [x] `test_a_name_from_the_settings_is_answered`; `test_server_mode_does_not_ask_for_the_name`

Done when the three requests that worked on 2026-12-29 get 421, and `make dev`, `make up` and the load tools still work.

### Q-2 A run that is not there

**Decision.** One gate for the six pages of a run (Overview, Spectral, Clients, Model, Attack monitor, Audit). It looks at
the address, the list of runs and the list of rounds, and shows exactly one of these in place of the page's content:

| State | Words | Way on |
|---|---|---|
| no runs at all | as today | as today |
| the list of runs or rounds failed | the error, once | Retry |
| a Studio session without a round | This session has not run a round yet. | Open the session |
| a live run without a judged round | This live run has no judged round yet. | Open the live run |
| the run is not known | No run is named "…". It may have been removed, or the link is incomplete. | Show the newest run |
| the run has no round | This run has no round yet; the first one appears here by itself. | |
| the round is not known | This run has no round named "…". | Show its newest round |

- A run that was written a moment ago was not in the API's list for up to 2 s. The API now looks at the folder again
  before it answers 404, at most four times a second (8 ms for 266 runs), so the console can say "not known" at once.
  This replaces the first idea, to ask twice more. The page keeps asking for the list for 30 s, as before, and asks for
  the rounds again when a newer list names the run.
- A page whose address names the round is not hidden when only the list of rounds fails.
- A Studio session or a live run that is gone was asked for three times before the page said so: these questions had a
  rule of their own for retries. They follow the common rule now (only answers of 500 and more are asked again).
- Retry repeats **everything** on the page that failed, so one press is enough.
- The run control says "Runs not loaded" and offers Retry in its list.
- Files: new `src/app/missingRun.ts` (what is missing, a pure function and its hook) and
  `src/components/round/MissingRun.tsx` (what is shown); `useRunSelection.ts`, `QueryState.tsx`, `api/queries.ts`
  (`useRetryFailed`), `ExperimentRoundPicker.tsx`, `RunPicker.tsx`, the six pages.
- Interfaces: `missingRun(sel): MissingRun | null` with `kind` one of `none`, `failed`, `session`, `live`, `unknown`,
  `no-rounds`, `unknown-round`; `useRetryFailed(): () => void`.
- [x] `missingRun.test.ts`: one test per line of the table; a run that appears later, or whose first round is written
  while the page is open, is shown by itself (`MissingRunPage.test.tsx`)
- [x] `test_index_looks_again.py`: a run and a round that were just written are known; many questions share one look
- [x] each of the six pages with an unknown run: the sentence, one heading, no "Reading the round"
- [x] `test one Retry asks again for everything that failed`
- [x] browser test `links.spec.ts`: an old link leads to the newest run in one press

Done when no page waits longer than 6 s without saying why, for each state in the table. Measured in the browser: every
state is on the screen 0.3 to 1.0 s after the page was asked for.

### Q-2a A round without verdicts

Found while Q-2 was tried with a session that trains the real model: a round exists for minutes before it is judged.

**Decision.** There are three reasons why a round has no verdicts, and each gets its own words, on all pages of a run:

| Reason | Words | Way on |
|---|---|---|
| its nodes are still training, or the firewall is at work | This round is under way. 4 of 20 nodes have trained. The firewall judges the updates when all of them are in. | Watch its nodes: on the page Model, or on Live nodes for a live run |
| no firewall ran (the measurements without protection) | No firewall judged this round: all 10 updates were merged, whatever they held. | See how its model was made |
| it was stopped before | This round ended before the firewall judged it. 8 of 20 nodes had trained. | its newest judged round; without one its nodes; without a node the newest run |

- **API.** `under_way` in the answer about a round's model is true only while somebody works on it: the session, the
  live run or the quick run of the round says so in the database. A run from the command line has no such record; there
  an hour without a new file counts as "stopped". New field `abandoned` for the third reason. The answer 404
  `round-result-missing` stays as it is.
- **Console.** Overview, Spectral, Clients and Audit log show the table's line in place of errors. The Attack monitor
  says which of the three it is, once: a run without any verdict, rate or known attacker is one sentence there too. The
  Model page speaks of a stopped round in the past tense. "Not scored yet" in the header becomes "No verdicts". The six
  pages of a run share one frame, so the header and the keyboard's place stay when a round without verdicts is chosen.
- **Names.** Live runs form a group "Live runs" in the run control, with the names they were given. A session is known
  by its name from its first round on.
- **Nothing merged** (F44). `merge` is `none` when a merge let nobody in; the pages say "This round made no new model"
  with the reason the run recorded, and the step Aggregate is crossed, not done.
- **Shared answers** (F45) are made from the newest list of rounds, not from the one the asker found.
- **An old "not there"** (F46). The list of a run's rounds has the last word on what there is. When a newer list
  contradicts an answer that failed before the run, the round or its verdicts were written, the page asks again, at most
  once per list, and says meanwhile that it reads (`src/app/askAgain.ts`). A new round reaches the Attack monitor with
  its first event.
- [x] `test_at_work.py`: a session at work, a stopped one, one whose worker died, a live run, a quick run, a run from
  the command line before and after an hour; `test_lineage.py`: a merge that let nobody in;
  `test_index_looks_again.py`: a question that waited while a round was written
- [x] each page for each of the reasons: the sentence, no error, no Python command, the way on
- [x] each page, open before its run is written: it moves on by itself, and no error is on screen even for a moment
- [x] browser: an open live round, a stopped session, recorded runs that were stopped or never judged; a small session
  that trains the real model, watched from the first node to the verdicts

### Q-2b No request ends the API

**Decision.** Python stops code that calls itself more than 1000 times deep; every program of ours keeps that guard. The
library that raises it is imported once, first, and the limit is put back (`delora_common/recursion.py`). It is called
where a program begins: the packages of the API, the bridge and the worker, and the wallet program of a node.

- [x] `test_deep_nesting_is_stopped_and_does_not_end_the_program`: six programs, each in a process of its own
- [x] `test_nested_brackets_are_refused_and_the_api_goes_on`: 200,000 brackets at the sign-in give 400

### Q-2c No update file stops a round

**Decision.** The reader of update files (`delora_common/artifacts.py`) hands on only a header as safetensors writes it:
every entry an object, every tensor with a type and a shape of whole numbers, at most 1,024 tensors with names of at most
256 characters. Everything else is the one error that its callers expect. So the live route refuses such a file when it is
sent (422 `not-an-update`), and the first stage gives REJECT with `S0-03:PARSE_ERROR`. The firewall's own files are not
changed, and the golden verdicts stay as they were.

- [x] `delora-common/tests/test_update_reader.py`: 43 wrong headers, each refused in fewer than 400 characters
- [x] `test_a_hostile_header_is_rejected_and_does_not_stop_the_round`
- [x] `test_a_file_that_only_looks_like_an_update_is_refused_at_the_door`

Before, 2,938 of 21,376 random files stopped the round; afterwards none of 48,275.

### Q-3 A limit for every input

**Decision.** Every number that comes from outside has a smallest and a largest value, every text a longest length, every
list a most. The limits live in one file, `delora-api/src/delora_api/inputs.py`, and are part of the API's description. A
test reads that description and fails for any input without a limit; the few exceptions (free-form preferences, attack
parameters) are named in the test with their reason and have limits of their own.

- Row numbers, offsets, cursors, case numbers: 0 to 2,147,483,647 (what both databases hold). Rounds of a node: 0 to the
  most rounds of a session. Names of runs, rounds and clients in an address: at most 255 characters, as long as a folder's
  name can be.
- A request holds at most 1 MiB, whether it says so before or not; more is 413 `too-large`. A node's update keeps its own
  limit. A page can send 4 KiB through the event socket, which it only listens to.
- A scenario file has at most 256,000 characters, and at most as many when everything it repeats is written out. This is
  measured before anything is built from the file. Every other fault of a file is 422 with a short sentence.
- Preferences: at most 64 KiB, 32 levels deep, no NaN and no half characters, since they could not be read again.
- Attack parameters: each has a most, for example 20 local epochs and 64 characters for a trigger. The capabilities name
  them, and the console's form keeps to them.
- What an update says about itself: at most 1,000,000,000 samples; more is 422 `wrong-update`. The training time that a
  node reports keeps its limit of one year: it is only shown.
- Names typed by people (scenario, live run): no control characters and no characters that change the reading direction;
  422 with a sentence that names the character and its place. Names of accounts follow one rule at the console and at
  `delora-admin`. Old names stay readable, and an old account can still sign in.
- `%` and `_` in the filter of the user activity are letters, not wildcards.
- A refusal names the field and the reason, five faults at most, and never repeats what was sent.
- [x] `test_every_input_has_a_limit` over the OpenAPI description: 103 inputs had none
- [x] `test_no_value_in_a_body_ends_in_a_server_error`, `test_no_value_in_an_address_ends_in_a_server_error`: every field
      of all 99 operations with strange values, on SQLite and PostgreSQL
- [x] `test_numbers_beyond_the_limit_are_refused`
- [x] names that hide something are refused; names in Urdu, Arabic, Chinese and with accents stay allowed
- [x] old names can still be read, exported and deleted
- [x] `test_a_file_cannot_claim_more_samples_than_exist`
- [x] the console does not send a name, a number or a file that is too long

Done when 5,000 random requests on each database give no 500. Measured on the final code: 6,494 on SQLite and 5,805 on
PostgreSQL, none.

### Q-4 Copying without HTTPS

This matters for a round between two computers in one network: the page is then `http://192.168…`, and the key of a new
node is shown once.

**Decision.** One function copies, everywhere. It uses the clipboard of the browser where there is one, otherwise the old
way (a hidden text field and `execCommand`), which works on every address after a press. The hidden field is placed inside
the open dialog, because a dialog takes the focus back. If both fail, the page says so: "Not copied. The text is selected:
copy it with the keyboard.", and the full text is selected; a shortened hash is then shown in full.

- Files: new `src/lib/copyText.ts` and `src/components/shared/useCopy.ts`; the six places that call the clipboard today.
- Interfaces: `copyText(text: string): Promise<boolean>`; `useCopy(): { copied, failed, copy(text, done), ref }`, where the
  text in `ref` is the one to select.
- [x] `copyText.test.ts`: with a clipboard, without one, refused by the browser, inside a dialog
- [x] a rule of the linter: `navigator.clipboard` only in `copyText.ts`
- [x] browser test: without `navigator.clipboard`, the key in the "Add node" dialog is copied and can be pasted

Measured in Chromium at `http://lan.test:4190`, where the browser has no clipboard: the pasted text is the key shown.

### Q-5 Lists that stay quick

**Decision.**

- `GET /studio/scenarios`, `/studio/sessions` and `/studio/comparisons` take `limit` (1 to 1000) and say `total`. Without
  `limit` they answer as today, so nothing that uses them breaks. The number of questions to the database no longer
  depends on the length of the list.
- `GET /studio/session-names` is new: id, name, state, run and times of every session, no roster. The run control, the
  command palette and the chain page need only that. The database takes the names out of the stored settings, so the
  rosters are not even read.
- The Studio shows the 50 newest of each list, says how many there are, and has two buttons: "Show 50 more" and "Show all
  440". The address keeps the length, so that Back from a session finds its row again.
- Each step asks for "the newest 100" in one request, not for "the next 50". A session that starts in between is therefore
  the first row, and no row comes twice.
- [x] `test_long_lists.py`: the number of questions, the newest and the total, the names without a roster, a session whose
  job died, and names with characters that JSON writes differently; on SQLite and PostgreSQL
- [x] `StudioPage.test.tsx`: 50 rows, then 100, then all; the total is said; a session that starts in between; wrong lengths
  in the address; the focus after the last press. `events.test.ts`: a session started elsewhere reaches every list

Done when 440 sessions cost under 100 kB and 100 ms on this laptop for a page that shows names only. **Measured:** 82 kB
and 12 to 15 ms (before: 2,365 kB and 150 to 450 ms). The list of sessions costs 282 kB in place of 2.4 MB.

Found on the way: the program that records the API's answers for the console's tests named no mode for its scenarios. Since
"real" became the default it would have trained models for hours. It now asks for the preview.

### Q-6 Name, position and focus of a page

**Decision.**

- The browser's title is "Clients | DeLoRA-Shield": what the page is called, then the project. What people named says what
  it is: "Session Late ring", "Scenario Late ring". `PageHeader` and `PageNotice` set it; the sign-in and second-factor
  pages set their own.
- A page opened from a link starts at the top. Back, Forward and a reload return to where the reader was. The place is held
  while the page still grows, and let go at once when the reader scrolls, presses or types. A change of the query
  (another round, an open client) leaves the position alone.
- A hidden line tells screen readers the name of the new page. The focus stays on the link, so the keyboard user can go on
  in the menu.
- `scroll-padding` tells the browser how much the top bar, the fixed heads of tables and their fixed first column cover
  (technique C43).
- Files: new `src/app/usePageTitle.ts`, `src/app/useScrollMemory.ts`, `src/components/shell/PageAnnouncer.tsx`;
  `Layout.tsx`, `PageHeader.tsx`, `PageNotice.tsx`, `tokens.css`, `DataTable.tsx`, `ChartTable.tsx`, `StrandTable.tsx`.
- [x] `keyboard.spec.ts`: Tab and Shift+Tab through twelve pages at 1440 and 1024 px: no focused control is completely
  covered (before: 18 at 1024 px and 7 at 1440 px)
- [x] `frame.spec.ts`: title, start at the top, Back returns to within 40 px, also after the whole console was loaded again;
  a reader who scrolls is not pulled back; an open client does not move the page
- [x] `usePageTitle.test.tsx` and `router.test.tsx`: every route has its own title; the new page is said once

- [x] `frame.spec.ts` and `table.test.tsx`: a notice that comes up under a resting pointer goes away by itself, and a
  dismissed notice does not make the next one stay (F53, found by the browser tests of this package: `Toaster.tsx`)

Found on the way: 20 test files took one constant from `router.test.tsx`, and so each of them ran its 19 tests again. They
take it from `src/test/run.ts` now. The console's suite counts 380 tests less, and none is lost.

### Q-7 Lines, times and words

**Decision.**

- People count lines from 1: on the screen, in the CSV file and in sentences. The API and the address keep counting from
  0, and the API's description says so. One function, `lineNumber(position)`, makes the difference.
- One way to write a time: "Dec 11, 2026, 13:01" in lists and "Dec 11, 2026, 13:01:12" where seconds matter, 24 hours, in
  the reader's time zone, with UTC in the tooltip, in every browser language.
- Settings: the address is the one the page really uses; "Not deployed" and "On" in place of raw words; two columns
  without holes.
- A stopped session without a round says "This session was stopped before its first round". Quick runs use the words of
  the form.
- Error messages begin with words for people: "Not accepted" or "Too large" in place of "Unprocessable Entity" or
  "Content Too Large". The API's answers stay as they are.
- Small truths: the size of the sample behind the baseline's attack success where the run's own config names it; the date
  of a generated report in UTC; a wallet that waits for the chain says what the provider answered last.
- [x] `format.test.ts` with the browser languages `en-US`, `de-DE`, `ur-PK` and `ar-EG`: same text
- [x] `AuditPage.test.tsx`, `I22Pages.test.tsx`, `test_audit_scorings.py`: the first record is line 1, and the link still
  opens position 0
- [x] `SettingsPage.test.tsx`, `displays.test.tsx`, `LabPage.test.tsx`, `client.test.ts`: the words above
- [x] `test_rate_counts.py`: the baseline is 499 of 500 triggered texts, interval 98.9% to over 99.9%; `test_wallet_waits.py`

Changed on the way: an end of an interval that is nearly all or nearly none is no longer rounded to 100.0% or 0.0%.

### Q-8 Changing and deleting a scenario

**Decision.** The console asks with its own dialog, names the scenario, says what is deleted and what stays (its
sessions), and puts the focus on Cancel. When a scenario is saved, the console sends the `revision` that it read
(`expected_revision`, optional in the API). If somebody saved in between, the API answers 409 `scenario-changed`, and the
page says what is different now and offers "Load the newest" and "Save mine anyway".

The first idea was to compare `updated_utc`. The API writes it to the second, so two changes within one second would look
the same. `revision` is exact and needs no new column.

- Every change of a scenario, its nodes or a session's nodes holds that scenario or session until it is stored. Whoever
  changes it at the same time waits, and then reads what the first one left (F54).
- What is typed and not saved stays in the form when a node is added or the scenario is read again.
- `useReturnFocus` gives the focus back to what opened a dialog, a drawer or the palette (F55).
- [x] `test_same_time.py` on SQLite and PostgreSQL: a stale save is refused; without the revision the last save wins (as
  before); of six saves at once one is taken; nodes that six people add at once are all kept, also while a round is ordered
- [x] `StudioPage.test.tsx`, `pieces.test.tsx`: the dialog, the two ways out of the conflict; the linter forbids
  `window.confirm` (`no-alert`)
- [x] `studio.spec.ts`: two windows on one scenario; `returnFocus.test.tsx`; `keyboard.spec.ts`: the drawer gives the focus
  back to its row

Found on the way: a control that showed a few pixels beside the fixed first column of a table was left there by the browser.
The table moves it clear now.

Q-8 was first published (`0a19f06`) before its browser tests on a complete server had ended: the result that was read
belonged to an earlier run. The real one had two failures. One was the test's own (it expected a single notice, and another
session's was there too). The other was F56: the notices now move above the control that has the focus.
- [x] `keyboard.spec.ts`: a notice does not lie over the control that has the focus
- [x] `test_same_time.py`: a run cancelled while it waits is not started; a run that ends while it is cancelled has one end
  (F57, SQLite and PostgreSQL)
- [x] `test_session_state.py`: a session that ends, is paused, stopped or continued at the moment its work changes keeps the
  right word (F60, SQLite and PostgreSQL). The tests put the worker's step exactly between the two steps of the API; nine of
  the eleven failed before the repair. A load test of 363 sessions on the old code did not meet the fault once: it is rare,
  and only the ordered tests show that it is gone
- [x] `gone.test.tsx`: a missing scenario, session, comparison or live run is named, and the button leads to those there are
  (F62); `fit.spec.ts`: a name of 200 characters in the address keeps six pages in their window

### Q-9 The API describes its errors

**Decision.** One function finishes the OpenAPI description: every answer from 400 up is `application/problem+json`
(RFC 9457), and each route also names what the shared checks can say: 401 and 403 where a role is needed, 403 for a
foreign origin on a change, 422 where there is input, 429 for jobs and sign-in, 503 where the database is needed, and 500.

- Files: `delora-api/src/delora_api/describe.py`, which existed for 413 and does it for all of them now; the routers name
  the slug of each reason; `openapi.json`, `API_REFERENCE.md` and the console's `schema.d.ts` are generated again.
- What every route shares is described once (`components/responses`) and referred to. 400 (a body that cannot be read) and
  421 (local mode: a foreign name) came to the list on the way.
- [x] `conftest.py` of the API: every refusal that any test gets is looked up in the description, by status, type and slug.
  Before, 262 of them were missing or described wrongly.
- [x] `test_description.py`: `test_errors_are_problem_json_in_the_description`,
  `test_every_reason_stands_in_the_description` (read from the code), `test_an_error_that_happens_is_described` (one real
  refusal of each of the eleven statuses), and the check itself finds what is missing
- [x] `SystemPage.test.tsx`: a proxy that answers in place of the API is "API unreachable" (F58)

### Q-10 Every command explains itself

**Decision.** `argparse` in each command. `--help` prints what the command does and changes nothing. An unknown word ends
with a message and exit code 2. `python -m delora_api` alone still serves; `openapi` and `db` stay as they are.

The complete list had more than F5 named: 11 of 53 Python commands and all 10 shell scripts. `deploy/new-env.sh --help`
wrote a server configuration for the address "--help". The help of a shell script is the comment at its top.
- [x] `test_commands.py`: `test_every_command_has_help` and `test_a_typing_mistake_starts_nothing` start each of the 53 in an
  empty folder; a guard stops whoever writes a file or opens a port. `test_a_shell_script_says_what_it_does` does the same
  for the shell scripts, in a copy where `docker`, `git`, `uv` and the like only say that they were called
- [x] `test_a_typing_mistake_does_not_start_a_server`

### Q-11 Start and housekeeping

**Decision.** After the start, a background thread loads what the first page needs; `/healthz` does not wait for it. Sessions
that ended are deleted at the start and once an hour. Two functions that nothing calls are removed.

- [x] `test_the_first_answer_does_not_import_torch`: the import happens in the background thread
- [x] `test_old_sessions_are_deleted_at_the_start`
- [x] `test_a_fault_while_loading_does_not_stop_the_api`, `test_the_clearing_up_waits_for_the_database_and_comes_again`

Done when the first `/capabilities` ten seconds after a start takes under 100 ms. Measured once before and after on the same
laptop: 1,407 ms before, 16 ms after; `/healthz` answers 3.8 s after the start, as before.

### Q-12 One version

**Decision.** All parts carry the version that will be released: `1.0.0rc1` in Python (PEP 440) and `1.0.0-rc.1` in the
console and in tags. `python scripts/set_version.py 1.0.0-rc.1` writes it to every place, `--check` compares them. The
release workflow stops when the tag differs. A backup of another version can still be restored. Nobody sets a tag here;
that stays the team's step.

- [x] `test_all_parts_have_one_version`; `test_set_version_writes_every_place` in a copy
- [x] `actionlint` on the workflow; a restore of a backup made by the old version: 27 tables, every row

A round keeps the version of the firewall it was settled with, so evidence that is already on a chain stays as it is. Results
and recorded answers keep the version that made them.

### Q-13 Loading without jumps

**Decision.**

- The page itself holds the mark on the canvas colour, so something is drawn before the first code arrives. The same
  picture stays until the account is known. The console never flashes before the sign-in page.
- What pushes a page down today has its place from the start: the line about the kind of run, the sentence under a
  headline, the list of live runs.
- A placeholder has the columns, the row height and the number of rows of what it stands for, in a grey that can be seen
  (at least 1.2 to 1 against the surface).
- "Reduce motion" removes movements; it does not shorten them.
- [x] new `e2e/loading.spec.ts`: every page with answers 0.6 s late: layout shift at most 0.05, never wider than the
  window, with and without "reduce motion"; something is drawn before the script has run
- [x] `design/tokens.test.ts`: the contrast of the placeholder

Of the 33 tests 20 failed before the change. Twelve more addresses (a session, a scenario, a comparison, runs of other kinds)
were measured by hand: 0.003 to 0.032. The placeholder of a live run has a place for each of its nodes, because the list of
runs knows their number.

### Q-14 Small windows and long names

| What | Decision |
|---|---|
| F33 long names | titles break anywhere; name columns are at most 32 characters wide, cut with "…", the whole name in the tooltip |
| F24 column handle | 24 px to grab, 2 px to see, centred on the border, without making the table wider |
| F39 comparison at 768 px | the name stands above its two bars wherever it would run into them (also in a 1024 px window) |
| F25 "Use preset" at 390 px | the button goes under the text |
| F26 long words at 390 px | labels in capitals and paths break after `_` and `/` |
| F27 number over a bar at 390 px | a number is left out when it would touch its neighbour |
| F16 empty strip on Spectral | both drawings end at the same height (from 1440 px; at 1280 px the spectrum ends 28 px lower) |
| F52 date of a scenario at 1440 px | the column "Updated" fits beside the presets without sideways scrolling |

- [x] new `e2e/fit.spec.ts` at 390, 768, 1024 and 1440 px, with names of 120 characters and nodes of 48: no page wider
  than the window, no text over another
- [x] in the same test: every target is 24 px or has that much room. The bars and points of a drawing are left out: they
  stand where their values put them, which the rule allows, and a table holds the same

Before: `/live` up to 1,087 px and the Studio's pages up to 2,357 px too wide, and 372 lines about column handles. The names
of nodes found one more fault: in the verdict log on Spectral a long one lay over the verdict beside it.
The full browser run found two more places, repaired here: the button of a notice was 20 px high, and `flows.spec.ts` still
expected movements that are shortened (Q-13 takes them away; Q-13 was published before that file had been run).
Also done: on a phone the button of a warning stands under its text, and a value of Settings under its name. A run id that
is longer than its line still breaks at a hyphen: its parts are easier to read there than anywhere else.

### Q-15 High contrast

**Decision.** In the browser's high-contrast mode (`forced-colors: active`) our colour names take the system's colours:
words and lines `CanvasText`, surfaces `Canvas`, links `LinkText`, the chosen `Highlight`. Marks of verdicts keep their
shapes, which already tell them apart; the empty part of a progress bar is hollow. Nothing opts out of the reader's
colours except drawings that use system colours themselves. The 3D view reads the same colours, also when the setting
changes while the page is open.

- [x] new `e2e/contrast.spec.ts`: everything that can be seen on ten pages in ordinary colours (words, axes, the
  threshold line, bars, marks) is still seen in a dark and in a light theme, at least 4.5 to 1 (words) and 3 to 1 (lines)
- [x] in the same test: the open page, the chosen segment, tab, switch and row can be told from the others, a disabled
  button keeps its words and has the system's grey, a link has the system's colour for links; axe finds nothing

Before: axis words, the threshold line and the rings of roles were dark on black, every bar made of a page element was
missing, and nothing showed which page, segment, tab or row was chosen. The browser replaces the colours of words and
frames, but not those of drawings, and it takes grounds and shadows away. Looking at the pictures found two faults that
the first version of the test had missed: the empty frame of a disabled main button, and the mark of a chosen row under
the fixed first column.

### Q-16 A quiet browser log

**Decision.** The type comes from the library we name. A warning that a library writes itself is not hidden; it is listed
in [PERFORMANCE](../ui/PERFORMANCE.md) with the version that causes it. A browser test fails for every other message.

- [x] `src/app/imports.test.ts`: every library that the code names is in `package.json`
- [x] every browser test that watches the log now fails for any message of any kind, and for whatever the console's
  security rule stops, except for the three messages that are listed; the list fails when the library's version changes

Found on the way (F59, seen in the first run in Firefox): the library that checks the forms (zod) tried to make code out
of a text. The rule `script-src 'self'` stops that, the library goes on without it, and Firefox writes a line about it;
Chromium says nothing. The forms use the library's switch for strict pages now. Nothing was unsafe: the rule did its work.

Also on the way (F61): the 3D library writes "Context Lost" when its view closes, which is right, and the same words when
the browser takes the graphics memory away, which is not. The page now shows the same clients in the 2D view then, says
why, and "3D" opens the view again; if the graphics do not come back, it says that 3D is unavailable.

- [x] `scoring.test.ts`, `AuditPage.test.tsx`: the column Run of the audit log has its last form at once. It was cut short
  when the list of runs arrived, and moved the columns beside it: 0.053 in one of many runs, where 0.05 is the most (Q-13)
- [x] `flows.spec.ts`: the graphics memory is taken away twice; the second time it does not come back

### Q-17 Memory over hours

**Decision after the measurement.** The endurance test runs again with the final code. If memory levels off, the need is
written down (server: 2 GB for the API, 1.5 GB for the worker) and the containers get limits that leave room. If it does
not level off, the cause is found first; the number of memory pools (`MALLOC_ARENA_MAX`) is only changed if a measurement
shows that it helps.

- [x] memory of minutes 30 to 45 is not more than 10% above minutes 15 to 30. `make endurance` (new, `test_endurance.py`),
  the highest of each third of 45 minutes in containers: API 357, 367, 372 MB; worker 143, 115, 118 MB; 16,720 right
  answers, none wrong. With a live run on DistilBERT at the beginning: API 510, 511, 474 MB; worker 1,531, 753, 693 MB
- [x] what still rises a little is not a leak: a trace (`tracemalloc`) of the three programs under load found one thing that grows,
  the files of the rounds that the API and the bridge have read, about 0.1 MB a round and at most 32,768 files
- [x] so `MALLOC_ARENA_MAX` stays as it is
- [x] every container has a most of memory (`test_containers.py`): API and bridge 3 GB, worker 6 GB, both can be set
- [x] F64: `test_worker.py`; a worker with 300 MB says why its run ended, and takes the next one
- [x] F65: `test_local_chain.py` on a real chain: no writing while nothing happens, a complete file after `kill -9`
- [x] F66: `test_bridge_indexer.py`, and `test_bridge_anvil.py` on a real chain. With a limit of 80 MB a chain
  was ended 20 times; the bridge went on after each until the chain itself no longer fitted, with 16 of 19 rounds settled.
  How to begin a new chain then: [BRIDGE_RUNBOOK](../ops/BRIDGE_RUNBOOK.md#5-the-chain-does-not-answer), tried once

### Q-18 Firefox in the browser tests

**Decision.** A project `firefox` runs the specs that show a reader the way (pages, links, frame, keyboard, Studio); the
pictures stay with Chromium. CI installs both.

- [x] `playwright.config.ts`: project `firefox` with `routes`, `pages`, `links`, `frame`, `keyboard`, `studio`, `auth` and
  `security`; CI runs the sign-in and the security rule in one browser after the other, because both use one account
- [x] the first complete runs found two faults that Chromium had not shown: F59 and F60
- [x] the focus test is one test for each page and width now: twelve pages in one took Firefox more than its two minutes

### Q-19 Everything again

- [x] All suites as in the [release verification](../RELEASE_VERIFICATION.md): Python, slow tests, console, browser,
  PostgreSQL, contracts, scans, linters, documents. They found F63; five pictures had to be taken again, because the design
  had changed on purpose
- [x] The faults of section 2 were looked for again: those of the console by the browser suite (358 tests on the real API,
  in Chromium and Firefox), those of the API by a program that sends the harmful requests to the containers. None was back
- [x] Containers of the final code, from nothing, beside the running ones: the first round, the bridge, tasks 5, 6 and 8 of
  the [user guide](../ops/USER_GUIDE.md#how-this-guide-was-tried); both appeals once more after F66 was repaired
- [x] The load and the eight failures on purpose again ([PERFORMANCE](../ops/PERFORMANCE.md))
- [x] Changelog, limits, accessibility statement, interface guide, release verification

## 6. Requirements after this plan

| Requirement | Before | What this plan adds |
|---|---|---|
| FR-5, FR-6, FR-8 firewall and merge | verified again, equal | nothing: locked |
| FR-7 memory and BLOCK | waits for Stage 2 | nothing here |
| FR-9 to FR-11 stake, commitments, bridge | passed on local chains | run once more in containers (Q-19); a chain that forgot its last seconds (Q-17) |
| FR-12 live console | works, with the faults above | Q-2, Q-4 to Q-8, Q-13 to Q-16 |
| FR-15 one command, an outsider installs it | passed; the outsider waits | Q-1, Q-10, Q-12 |
| NFR-1 under 2 s for 20 clients | at most 0.80 s | nothing: locked |
| NFR-2 raw data stays with the client | passed | Q-3 also limits what a node can claim |
| NFR-3 no cost | met | no new library, no service |
| NFR-4 only hashes on chain | passed | nothing |

## 7. Looked at and left as it is

- `Sec-Fetch-Site` as a second check of the origin: every current browser sends `Origin` with a change, and Q-1 closes the
  case in which it could not be trusted.
- The style rule `unsafe-inline` in the security policy: the 3D view and the menus set positions that way. Scripts are not
  allowed inline.
- `/readyz` answers 503 without a worker: that is its purpose.
- Stage 1 finds a lone attacker, noise and reversed updates badly. That is a result, not a fault of the program
  ([LIMITATIONS](../LIMITATIONS.md)).

## 8. What waits for the team

Not part of this plan and not started by it: the training runs for Stage 2 (P3-05) and with it the first real BLOCK and
slash; TinyLlama on the lab PC; the public test network; Pinata; a round between two computers; the paused runs of P2-07;
an installation by somebody from outside; the licence; the release tag; a look at the Actions page on GitHub. The
[production guide](../ops/PRODUCTION_GUIDE.md) has the steps.

## 9. Review focus

Conditions that the packages could miss. Each has its test in the package that owns the code.

1. A run that is being written while its page is open: the page must change from "no round yet" to the round by itself
   (Q-2).
2. A console opened by another name on purpose, for example through an SSH tunnel or a name in the hosts file: refused
   with a sentence that says what to set (Q-1).
3. Old data with names that the new rules would refuse: it can still be read, exported and deleted (Q-3).
4. A list that changes while "Show 50 more" is pressed: no row twice, none missing (Q-5).
5. Back into a page whose data is gone from memory: the position is restored after loading or left at the top, never in
   between (Q-6).

## Sources

- Host names: [Vite, `server.allowedHosts`](https://redirect.github.com/vitejs/vite/commit/bd896fb5f312fc0ff1730166d1d142fc0d34ba6d),
  [MCP SDK, host header validation](https://ts.sdk.modelcontextprotocol.io/v2/api/@modelcontextprotocol/server/server/middleware/hostHeaderValidation.html),
  [NCC Group, preventing DNS rebinding](https://github.com/nccgroup/singularity/wiki/Preventing-DNS-Rebinding-Attacks)
- Limits: [OWASP API4:2023](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/),
  [OWASP input validation checklist](https://owasp.org/www-project-secure-coding-practices-quick-reference-guide/stable-en/02-checklist/05-checklist)
- Errors: [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html)
- Clipboard: [MDN, Clipboard](https://developer.mozilla.org/en-US/docs/Web/API/Clipboard)
- Loading: [web.dev, layout shift](https://web.dev/articles/optimize-cls),
  [Nielsen Norman Group, skeleton screens](https://www.nngroup.com/articles/skeleton-screens/),
  [React Router, hydrate fallback](https://reactrouter.com/v6/route/hydrate-fallback-element)
- Accessibility: [WCAG 2.2](https://www.w3.org/TR/WCAG22/),
  [technique C43](https://www.w3.org/WAI/WCAG22/Techniques/css/C43),
  [target size](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html),
  [Helsinki accessibility model, single-page applications](https://saavutettavuusmalli.hel.fi/toteutus-ja-ohjelmistotestaus/single-page-applications-spas-notes-on-accessibility/),
  [MDN, forced colours](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/forced-colors)
- Empty and failed states: [Carbon design system](https://carbondesignsystem.com/patterns/empty-states-pattern/)
- Versions: [PEP 440](https://peps.python.org/pep-0440/)
- Memory: [Red Hat, malloc internals](https://developers.redhat.com/index%2Ephp/blog/2017/03/02/malloc-internals-and-you),
  [Heroku, tuning glibc](https://devcenter.heroku.com/articles/tuning-glibc-memory-behavior)

## Changelog

- 1.19.0 (2026-12-31): Q-17 and Q-19 done, and with them the plan.
- 1.19.0 (2026-12-31): findings F63 to F66.
- 1.18.0 (2026-12-30): Q-16 done: a quiet browser log; Q-18 done: Firefox. F61 and F62 found and repaired with them.
- 1.17.1 (2026-12-30): F60, found by the first run of the browser tests in Firefox, and repaired.
- 1.17.0 (2026-12-30): Q-15 done: high contrast.
- 1.16.0 (2026-12-30): Q-14 done: small windows and long names.
- 1.15.0 (2026-12-30): Q-13 done: a start screen, and pages that do not jump while they load.
- 1.14.0 (2026-12-30): Q-12 done: one version in every part, and a command that writes and compares it.
- 1.13.0 (2026-12-30): Q-11 done: the first page does not wait for PyTorch, ended sessions are deleted.
- 1.12.0 (2026-12-30): Q-10 done.
- 1.11.0 (2026-12-30): Q-9 done; F58 found and repaired with it.
- 1.10.2 (2026-12-30): F57, found while the tests of Q-9 were written, and repaired.
- 1.10.1 (2026-12-30): F56, found by the browser tests of Q-8 after it was published, and repaired.
- 1.10.0 (2026-12-30): Q-8 done; F54 and F55 found and repaired with it
- 1.9.0 (2026-12-29): Q-7 done
- 1.8.0 (2026-12-29): Q-6 done; F53 found and repaired with it
- 1.7.0 (2026-12-29): Q-5 done; F52 found
- 1.6.0 (2026-12-29): Q-4 done: copying works on every address.
- 1.5.0 (2026-12-29): Q-3 done; its text says what was decided while it was carried out (one limit of 1 MiB for a
  request, 255 characters for names in an address, files measured with their repetitions).
- 1.4.0 (2026-12-29): F51 and Q-2c: an update file that stopped the judging of a round; repaired.
- 1.3.0 (2026-12-29): Q-2b done; findings F47 to F50 from requests that no program expects.
- 1.2.0 (2026-12-29): Q-2a done; new findings F44 to F46, repaired with it.
- 1.1.0 (2026-12-29): Q-2 done; the endurance test's result; new findings F42 and F43 with package Q-2a.
- 1.0.1 (2026-12-29): Q-1 done.
- 1.0.0 (2026-12-29): the tests of this day, their findings and the packages.
