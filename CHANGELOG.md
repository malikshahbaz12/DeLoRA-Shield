# Changelog

All notable changes to this project are documented here. Format:
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow the milestone tags
(v0.1.0 = M1, v0.2.0 = M2, v0.4.0 = 40% submission).

## [Unreleased]

The bridge to the contracts, and refinement Phases 3 to 6. Which of it has been run against its tests, and which has not yet:
[RELEASE_VERIFICATION](docs/RELEASE_VERIFICATION.md).

### Security
- One node of a live round could stop the judging for all the others. A file with right metadata and an odd entry in its header was accepted, and then the firewall's first stage ended with an error in place of REJECT. The reader of update files now refuses every header that safetensors would not write: the server answers 422 when the file is sent, and Stage 0 says REJECT. The operator had one way out before: withdraw that node's key and judge the round again.
- A few sign-ins of 60 MB at once could take the memory of a server, since only a node's update had a largest size. A request holds at most 1 MiB now (413 `too-large`); a node's update keeps its own limit.
- 350 characters of a scenario file that repeat themselves stood for gigabytes. The size of a file is now measured with all its repetitions before anything is built from it (at most 256,000 characters).
- One request of 100 KB, for which nobody has to sign in, ended the API: thousands of nested brackets overflowed the stack (segmentation fault). `py_ecc`, a part of eth-account, had switched off Python's own guard against this for the whole program, since nodes and validators sign with wallets (2026-12-27). The API, the bridge, the validator and the wallet program keep the guard now, and such a request is answered with 400. Rebuild the containers to get this repair.
- Without containers, a web page on the internet could read the local console and start runs in it, by pointing its own name at 127.0.0.1 (DNS rebinding). In local mode the API now answers only to `localhost`, loopback addresses and the names in the new setting `DELORA_API_LOCAL_NAMES` ([ADR-030](docs/architecture/adr/ADR-030-own-names.md)). Installations in containers and in server mode were not affected.

### Fixed
- After a power cut, or after the container of the local chain was killed, the chain has forgotten its last seconds. A round that had been settled in them kept the word "settled", and no later round of any run was settled any more. The bridge now opens such a round again and sends what is missing, also in an installation where this has happened already.
- The local chain wrote its whole file every five seconds, also when nobody used it, and over the old one: with 60 settled rounds about 800 GB a day, and half a file after a power cut at the wrong moment. It writes only after a new block now, and puts the new file in place when it is complete.
- A quick run whose program the computer had to end said "worker exited with -9". It says that memory most likely ran out, and what helps.
- `make scan-secrets` said "no leaks found" in a second folder of the same repository (a git worktree), where it could not see any commit. It stops there now and says where to run it.
- `make scan-libraries` and the same step of CI failed on four new advisories against `ws`, a library of the tests and tools (the console never contained it). `ws` is at 8.23.4 now.
- Some requests ended in "Internal server error": very large numbers, NUL and half characters (on PostgreSQL also in filters and at the sign-in), strange scenario files, and an update that claims more samples than a database can count. Every number, text and list that comes from outside has a limit now, which the API description names, and a refusal says in one sentence which field is wrong and why. Preferences that nobody could read again were stored; they are refused.
- Names could hold characters that nobody sees and that turn the reading direction around. New names cannot; old ones can still be read, exported and deleted.
- The Studio accepted attack settings that mean nothing, such as a million local epochs. The API and the form now have a most for each. The import dialog says when a file is too long before it sends it.
- On `http://` in a local network the copy buttons did nothing and said nothing, also for the key of a new node, which is shown once. They copy on every address now. If a browser refuses, the page says so and selects the text.
- Every tab and history entry of the browser was called "DeLoRA-Shield". Each page has its own name now, and a screen reader hears it when a link opens another page.
- A new page opened half-way down, and Back did not return to the place. Pages open at their top now; Back, Forward and a reload return to where the reader was.
- With the keyboard, 18 controls got the focus while they were completely behind the top bar or the fixed part of a table. The browser now scrolls them into view.
- A notice that came up where the pointer rested never went away and covered the buttons below it, and once one notice was dismissed, all later ones stayed. Both go away by themselves after five seconds now.
- Several people who added a node to one scenario or session at the same moment were all told "created", but some of the nodes were lost. All are kept now.
- Of two people who changed one scenario, the first lost the changes without a word. The second is told now, sees what is different, and chooses: load the newest, or save anyway. The API takes `expected_revision` for this.
- Deleting a scenario opened the browser's own grey box. The console asks itself now, says what is deleted and what stays, and the focus is on Cancel.
- A link to a scenario, a session or a comparison that somebody had deleted advised to "check the run and the round in the top bar"; a link to a missing live run showed another run without a word. Both now say what is missing and lead to those there are.
- With a contrast theme of the system (Windows), the words and lines of charts were dark on black, progress bars were missing, and nothing showed which page, tab or row was chosen. The console takes the theme's own colours now, in the 3D view too.
- The forms of the Studio tried to run code made from a text, which the console's own security rule stops: harmless, but Firefox wrote a warning each time. They no longer try, and every browser test now fails for any unknown message in the browser's log.
- When the browser took the graphics memory away (a driver reset, a laptop that wakes up), the 3D view on Spectral was empty and said nothing. The page shows the same clients in the 2D view then, says why, and 3D opens the view again.
- After a dialog, a drawer or the command palette was closed, the keyboard started again at the top of the page. The focus returns to what opened it.
- A notice could lie over the control that has the focus, so that somebody who works with the keyboard did not see where they were. It stands above that control now.
- A quick run that was cancelled while it waited could still be started, and one that ended at that very moment could be reported as cancelled and stored as succeeded. Cancelling and ending are one step each now, so a run has one end.
- A Studio session whose last round was judged could stand as "Paused" for ever, when a page asked for it at the moment its work ended: it could not go on, and it was never "Finished". The API now decides under the lock that the worker uses too; pausing, stopping and continuing do the same. Sessions that this fault left behind become "Finished" when they are read.
- When a proxy answered 503 in place of the API, the whole console broke off. It says "API unreachable" now.
- The API's description (`openapi.json`) left out most of its refusals and named the wrong type for the others. Every route now names each status and reason it can answer with, and the tests look up every refusal they get.
- Every command and every script says what it does with `--help`, and then does nothing else. Before, `python -m delora_api --help` started a server, `scripts/drill_page.py --help` wrote a document again, and `deploy/new-env.sh --help` wrote a server configuration. A mistyped word ends with a message and exit code 2.
- A name that was typed but not saved was gone when a node was added.
- Lines of the audit log were counted from 0 on the screen and in the CSV file. They count from 1 now, as an editor does; links and the API keep their positions.
- Dates followed the language of the browser, in the middle of English pages. Every time has one form now: "Dec 11, 2026, 13:01:12", in the reader's own time zone.
- A session that was stopped before its first round said that its nodes were waiting. Settings showed raw words such as `not_deployed`, and an empty address behind a reverse proxy. Refusals began with "Unprocessable Entity". All of these say what they mean now.
- The baseline's attack success stood without its sample. Benchmarks names it: 499 of 500 triggered texts, 95% interval 98.9% to over 99.9%.
- A wallet that waited in vain for the chain kept the provider's error to itself. It names the last answer now, without the provider's address.
- Every page of the Studio loaded all sessions with all their nodes: 2.4 MB for 440 sessions, again and again. The lists now begin with the 50 newest, say how many there are, and show more on request. The run control and the command palette ask for the names only (82 kB, 15 ms).
- `%` and `_` in the search of the user activity stood for any text. They are letters now.
- A link to a run or a round that is not there kept Overview, Spectral, Clients and Model at "Reading the round" for ever, and so did a session before its first round. These pages, the Attack monitor and the Audit log now say what is missing and offer the way on, and they move on by themselves when the first round arrives. When the list of runs cannot be read, the run control says so in place of "Loading runs…". One Retry asks again for everything on a page that failed.
- For up to two seconds the API answered "no such run" about a run that had just been written. It now looks at the folder again before it says so.
- While a round was trained, Overview, Spectral, Clients and the Audit log showed red errors with a Python command, and the Attack monitor said that no firewall had judged it; a round that was stopped weeks ago counted as "under way" for ever. Every page of a run now says which of the three it is, how far the nodes came and where to go on, and the verdicts appear by themselves. The API tells a stopped round by the new field `abandoned`.
- A round in which too few updates were let through for a robust merge was shown as a new model whose file "was not saved", and its step Aggregate as done. It made no new model, and the pages say why. A stopped round was listed as "judged only".
- Live runs, and Studio sessions before their first verdicts, stood under their id in the run control, the command palette and on Chain and ledger. They have the name they were given.
- The Attack monitor and the Audit log, opened before a run had its first round, kept the message "no experiment with id …" until that round was judged. They now move on by themselves like the other pages.
- Who asked about a run in the moment a new round was written could leave that round out of the list of model versions and the audit log for everybody, until the round after it.
- The attack monitor, the details of a round and the polls of live nodes with own wallets went through every event of the contracts since their deployment, so they became slower with every settled round. They read the events of their own run now, and the answers are the same. After 54 settled rounds the attack monitor costs 6 ms of processor time in place of 28.
- Whoever opened the list of quick runs, one of them, or a prompt stopped the whole server for that moment: these routes read the database and the logs in the one thread that hands out all answers and events. They use worker threads now, and a test asks every route.
- The alert about three failed jobs came only with the fourth: Prometheus cannot see the first failure of a number that did not exist before it. The API now counts from zero.
- The queue for a computer without a GPU left the class references in its own working folder, so `make p3-05-stage2-fit` would have stopped after hours of training. The queue brings them back now, and the [hand-over](docs/process/handover/P3-05.md) names every command.
- A training of hours could wait for Hugging Face without end when the connection was lost, because the library sets no time limit. The queue and `run_experiment.sh` use the internet only for a model or data set that is not on the computer yet.
- After a power cut the queue did not start again: it found the mark of its former self and ended, which only the log of the service told. It starts now, makes a zip again that was cut off, and packs a run that was finished without training it a second time. What keeps it from starting is said on the screen.
- While the database is away the API answers 503 `database-unreachable` with the time to try again. It answered 500.
- The report of a Studio session said that the allowed updates were averaged. Sessions merge them with the trimmed mean, and the report says so now.
- Chain and ledger, and Overview, said of a run that waits for its turn that it "was not attached to the bridge".
- A bridge that takes new runs by itself also settled an imported old run, because it looked at the date of the file. It looks at when the rounds were judged.
- The threshold line of the spectrum ran through the words beside the largest bar.
- The console opened its live connection while an Admin still had to set up the second factor, and the server refused it. The check of the containers in CI did not know that new servers ask for that factor, so it failed.
- Deployment on Arbitrum: the address file names Arbitrum's own block, not the parent chain's. The bridge would have searched more than 300 million blocks for its first event.
- The first page after a start waited 1.4 s for one answer, because PyTorch was loaded inside that request. The API loads it in the background now, and the answer takes 16 ms.
- In server mode, the sessions of people who left without signing out stayed in the database for ever. They were refused, but never deleted. They are deleted at the start and every hour now.
- The parts of the project carried three different versions. All carry `1.0.0rc1` now (`1.0.0-rc.1` in the console). `python scripts/set_version.py` writes a version everywhere, and the release workflow stops when the tag says something else. Nothing is released yet.
- A long name without a space made a page up to 2,357 px too wide and pushed the columns of a list away. Titles break now, and lists cut a name at 32 characters and show it whole on hover.
- The handle that changes the width of a column was 6 px wide; it is 24 px now and looks as before.
- On small screens: the names of a comparison stand above their bars, "Use preset" and the buttons of warnings under their text, paths break where words end, and a number is left out where it would lie on a neighbouring bar.
- The list of scenarios shows its last column at 1400 to 1599 px again, and the two drawings of Spectral end on one line.
- The window stayed blank until all code had arrived and the account was known. The mark is drawn at once now and stays until the page is ready.
- Pages jumped while they loaded, Spectral and Live nodes the most. What arrives late has its place from the start, and the placeholders have the rows, columns and height of what follows.
- With "reduce motion" switched on, a page could be too wide for a moment. Movements are taken away now instead of shortened.

### Added
- `make endurance`: a server of its own in light use for 45 minutes, with a look at the memory of every container each minute.
- `make matrix` (P7-01): nine methods over the same 39 trained rounds, which are without an attack, or with a backdoor, noise or reversed updates from 20, 40 and 60% of the clients. The plan was written down before, and [its five expectations held](docs/results/RESULTS.md). The full profile is prepared for the lab PC ([hand-over](docs/process/handover/P7-01.md)).
- `make thesis` (P7-07): the published tables with lasting numbers and an index of the run behind each figure. `make docs-check` fails when a figure or table has no manifest.
- `delora_client.screen()` (P7-03): the firewall in a training program of your own, with [an example](examples/screen_updates/README.md). A plug-in for Flower was left out: the proposal does not name that library.
- `python -m delora_lab.replay`: a recorded round shown in the console as another policy judged it, for example with the suspected attacks of policy 0.5.0.
- `make drill` (P6-08): a server of its own under the load of 10, 50 and 100 readers, then eight kinds of failure caused on purpose; one of them raises all ten alerts on the running server. Figures: [PERFORMANCE](docs/ops/PERFORMANCE.md).
- [USER_GUIDE](docs/ops/USER_GUIDE.md): eight tasks step by step, each tried once. The Settings page names the guides.
- For the defence: [CLAIMS_LEDGER](docs/process/CLAIMS_LEDGER.md), [VIVA_PACK](docs/process/VIVA_PACK.md) and [INTERVIEW_GUIDE](docs/process/INTERVIEW_GUIDE.md).
- For the steps that only the team can take: [the slash on the public test network](docs/process/handover/P6-01.md), [the outside installer](docs/process/handover/P6-09.md) and [the licence](docs/process/handover/P6-11.md).
- Nodes with their own wallets (ADR-025): the owner stakes, commits before the upload and reveals before the round is judged; a Blocked owner loses the own stake. `python -m delora_client.wallet`, `delora-bridge fund`.
- Every round is sealed on the chain (ADR-028): the new contract `RoundSeals` takes the hash of a round's verdicts once, before anything else happens with them. Whoever changes a verdict later, the operator included, is found out by `delora-bridge verify` and by the page Chain and ledger, and the bridge reports nobody on a changed table. Contracts that are on a chain already go on without seals.
- Validators (ADR-026): the contract `ReportCouncil` takes a report only with the signatures of more than half of them, and `python -m delora_worker.validator` judges the round again before it signs.
- Second factor at sign-in (ADR-027): codes of an authenticator app that work once, recovery codes, and `DELORA_REQUIRE_SECOND_FACTOR`. New servers ask it of Admins.
- `deploy/observability/alerts_test.yml` fires each alert once; CI runs it.
- The release workflow has two statements signed for each image it publishes (P6-05): from which commit it was built, and what is inside. It has not run on GitHub yet.
- [STANDARDS_MAPPING](docs/security/STANDARDS_MAPPING.md): what supports OWASP LLM03 and LLM04, the NIST AI RMF and Article 15 of the EU AI Act, with the evidence and the gaps.
- [PRODUCTION_GUIDE](docs/ops/PRODUCTION_GUIDE.md): what is missing for a real network, how to do it, and the way to a slash of a real client.

### Changed
- Every container has a most of memory, so that none can take the whole computer: 3 GB for the API and the bridge (`DELORA_API_MEMORY`), 6 GB for the worker (`DELORA_WORKER_MEMORY`), less for the others. What they need was [measured](docs/ops/PERFORMANCE.md#memory-over-time). An installation gets the limits with the next `make up`.
- The browser tests that show a reader the way (pages, links, keyboard, Studio, sign-in, security rule) also run in Firefox. For them: `npx playwright install chromium firefox`.
- Many open pages are served several times faster (ADR-029): requests that wait at the same moment ask the database for their sessions together, and the threads of the API stay on one processor core (`DELORA_API_ONE_CORE`). On the laptop 95% of the answers of a server in containers came within 56, 110 and 341 ms for 10, 50 and 100 readers, in place of 356, 792 and 2,474 ms. The aim, 300 ms with 50, is met. Signing out still counts for the very next request.
- The look for new files, which comes every second, rests longer when there are several thousand rounds, so that it never takes more than a fifth of the API's processor core.
- `deploy/k6/load.js`: the readers do not all begin in the same millisecond, as people do not. What happens when they do is measured by itself.
- Open pages that ask the same thing get one answer until the runs change: with 50 pages on one run, 95% of the answers came within 360 ms instead of 980 ms by this change alone. This holds for the 3D view and the audit log too, and the attack monitor is worked out once: what four pages ask for costs the API 27 ms of processor time instead of 67 ms.
- `make up WITH=chain`: the bridge runs beside the chain, and the chain keeps its contracts, rounds and stakes in a volume. It was empty after each start before.
- Chain and ledger: with a bridge the page shows the rounds it settles. Without one it shows what it did before. The contracts' own numbers are still read in the browser, from the address that the status names.
- The phases Commit, Reveal and Settle on Overview say how far the round is on the chain, instead of "not deployed".
- More kinds of secrets are cut out of the logs: tokens (JWT), private keys and recovery words.
- Refinement Phase 3, the pages: Overview, Spectral, Clients, Attack monitor, Benchmarks, Audit log, Policy, Chain and ledger, Users, User activity, System and Settings rebuilt around the question each one answers. Every rate shows how many cases it stands on and its 95% interval; every threshold is drawn on the scale of its score; every verdict says why in a sentence. Same links and numbers as before.
- An installation without runs sends an Operator to the Studio. Where the Studio is off, the page still names `make demo`.
- `make demo` names the planted files that were rejected and no longer says "rejected 0" about them.
- `make openapi` also writes the API reference; `make docs-check` also checks it.
- Refinement Phase 2, the frame of the console: the top bar stands on the page's grid and no longer needs a window of 903 px (from 320 px everything stays reachable); the navigation is grouped by job (Round, Experiment, Evidence, Console) and opens as a drawer below 1024 px; every page header says what the page answers and names the clients, the time and the policy of the round on screen. Same pages, names and links.
- Refinement Phase 1, design system: every page of the console restyled from one set of components (mark, readings on one surface, round trace, score scale, own axes and tooltips). No feature, link or number removed. The visual baselines are new.
- All charts are our own SVG components. Recharts and react-is are removed, because the proposal does not name them.
- The console follows new rounds by itself while the newest round is on screen; an older round stays and the new one is offered. Pause holds every page still.
- Quick runs in real mode: training is the first half of the progress bar and the rounds are the second.
- The first page load is 26 kB smaller (gzip): the form checking library loads with the Studio.
- The API works out what all open pages ask for once per scan of the runs folder (run list, results, run mode, ground truth) and reads a policy or gate file once per change. A repeated request takes 3 to 9 ms; the run list took 60, the results 27 and the policies 61. Every answer is the same as before.
- P4-02 to P4-04 (ADR-020 Part B): contracts rewritten to the specification. The commitment includes the chain id; participants per round are capped; the honest set is computed on chain; all confiscated stake is pooled and split once; a separate arbiter decides appeals and an unanswered appeal cancels the report; stake stays locked until the round is settled. `withdrawStake`, `proposeAnomalyReport` and all constructors have new signatures, and several events changed; the console's event list follows.
- P2-01 (ADR-003 1.1.0): Stage 1 computes the product-representation Gram from factor cross-products with two matrix products per layer (about 30 times faster, same values to rounding) and the median-centred product Gram with a threaded, bit-identical median and reused buffers; `product_singular_values` gives per-layer singular values of dW from a 2r x 2r core. E-4 re-run under pre-registration `p2-01-e4-exact-spectrum`: NFR-1 met by every variant (product/median 1.89 s, was 19.3 s), decisions and AUROC unchanged. RESULTS.md 0.5.0 adds the P2-01 section.
- Real LoRA training is the default mode in the Detection Lab, the Studio (new scenarios and presets) and the palette's quick run; synthetic stays as a labelled "Fast preview" and is the default only where the host cannot train the configured model. Lab labels name the real model instead of "tiny model". The run selector no longer cancels a navigation that starts in the same tick, and refetches the run list while a linked run is not yet indexed.

### Removed
- `legacy/` (pre-plan prototype: two old dashboards, old engines, first contracts, old docs and notes; unmaintained, untested, and holding unmeasured claims); still in git history. `experiments/configs/ci_tiny.yaml` (referenced nowhere).

### Fixed
- **Quick runs with real training started each next round from the average of all updates**, also those that the firewall had taken out. They start from the allowed ones now. Quick runs are never part of a reported result; Studio sessions and the experiments were always right.
- A name typed at the sign-in page could put a spreadsheet formula into the Admin's CSV file of the activity log.
- On a new computer the System, Users and User activity pages answered 500 until another page had been opened.
- One round judged by the measuring policy 0.6.0 stopped the list of all runs from loading. Measured rounds were drawn by the wrong score.
- `round_result.json` was not written in one step, so a page could read half of it.
- Attack monitor: wrong answers for a run without a firewall and for a round under way. Chain page: events of one block in the wrong order, amounts in wei, a command that could not run as copied. Policy: the link of a fast preview ended in a 404. 3D view: words covered each other.
- A link to a Studio tab or to a quick run opened the tab the reader had last.
- A run that was copied without its update files showed a red error on Spectral; it says what is missing now.
- A node program ended when the server was away for a moment. It tries again, and it explains a data file it cannot read.
- A package or image of the node program would have lacked its data module, because `.gitignore` hides every folder named `data`.
- On a machine with the GPU build of PyTorch, any `make` command, also `make dev`, put the CPU build back, even under a running training. `make` now leaves that environment alone.
- An old Detection Lab link opened the wrong Studio tab now and then, and a new round could take back a click on another page. What the console does to the address by itself now waits for the reader's own navigation.
- Typing in an open list also ran the console's single-key shortcuts. Quick presses of `[`, `]` or the round buttons lost steps.
- No page needs a window wider than 320 px any more; tables, tabs, toolbars and the Studio builder wrap or scroll inside themselves.
- Studio pages: the run control, the round keys `[` and `]` and the links of the navigation spoke of an unrelated run. They now name the session, scenario or comparison on screen and step through the session's own rounds.
- The collapsed navigation had lost its styles: every icon stood in the link colour and the page on screen was not marked.
- "Page not found", a page that the role may not open and a page that failed have the page header and lead back to the run on screen. `/login` opens the Overview.
- The events socket did not notice a closed browser until the next event: connections were over-counted and the API needed 30 s to stop. A client that read too slowly was dropped without being told and kept showing "Live".
- Live pages fell behind when rounds finished quickly: each event interrupted the requests under way and started them again. With 50 pages on one run no page ever received a round. A request under way is now left alone and repeated after its answer. An event that arrived during a page's first request is no longer lost, and an event is sent only when the run list can name its round.
- With more than about 2,000 rounds in the runs folder, every run list read all files again and became six times slower. Old versions of a growing audit log stayed in memory. A page that asked while a file was being written could get an error; the API now looks again a moment later.
- The console called its run environment "MIXED" after a kernel update of the same laptop. The kernel version is no longer compared; an imported run counts as made on another host.
- A run folder with a dot in its name (`p2_07_v3_fw_r0.2-s14`, as most P2-07 and P3-05 training runs are called) was refused by `delora-admin import-run` and left out of the run list. It is imported under its own name now and gets an id with `_`; two names with the same id are refused.
- With reduced motion switched on, placeholders and spinners flickered and the 3D view kept gliding after a drag. Nothing moves now.
- Quick-run progress fell back from 70% to 25% when training ended, and could step back for a moment when a progress file was read while the simulator wrote it. "Start run" stayed disabled after a run. Overview lost its readings when one refresh failed.
- The contrast figures of the design reference were missing in the production build.
- The behaviour-probe test for a model that is not cached passed only in a shell with `HF_HUB_OFFLINE=1`, so it failed in a clean clone. It now sets the variable itself.
- The API tests' run records (`delora-api/tests/fixtures/runs`) were caught by the `runs/` ignore rule and never committed, so 12 API tests failed in a fresh clone.
- Contracts: an attacker could withdraw its stake right after committing by passing its own round number, and so avoid every slash (audit A17). The testnet deploy script signed with Anvil's published private key (A18).

### Added
- **Bridge from the verdicts to the contracts (FR-11, ADR-020)**: `delora-bridge`, written with Web3.py. It takes every finished round of an attached run, pays in the stakes, commits and reveals the declared hashes, reports the Blocked clients with the hash of the verdict table, waits for appeals and carries out the slash. Only Blocked clients are ever reported. A crash, a second start or a lost database sends nothing twice. Keys are encrypted files or the public accounts of a local chain, never in the repository or a log. Tried on local chains only. Until Stage 2 has its thresholds no real client can be Blocked, so real rounds close without a slash.
- `make chain`, `make bridge` and `make rehearse`: a chain on this computer, the bridge, and generated rounds in which four attackers lose their stake, judged by the real firewall and marked Simulated.
- The rounds on the chain in the API: `GET /chain/rounds`, `/chain/rounds/{run_id}/{round_id}` and `/chain/slashes`, more fields in `/chain/status`, the stake in the answer of the Attack monitor, events `chain.round.updated` and `chain.slash.executed` (IF-API-25, migration 0005).
- **Chain and ledger** shows each round on the chain with each client's way from its commitment to its stake, the evidence behind a report with its hash worked out in the browser, the rules and roles of the contracts and the recent events, all live. The **Attack monitor** shows what each attacker lost.
- [BRIDGE_RUNBOOK](docs/ops/BRIDGE_RUNBOOK.md): rounds that are stuck, transactions that do not move, appeals, change of every key, the test network, a lost database, and what was tried. Alerts `DeloraBridgeDown`, `DeloraChainDown` and `DeloraBridgeStuck`.
- Pinata IPFS (P5-16): the bridge can publish revealed updates and merged adapters under their hash. Off by default, and not tried yet, because it needs the team's account.
- **Containers (FR-15, ADR-024)**: `make up` starts everything on one computer; `make up-server` starts PostgreSQL, the API, a worker and the console behind HTTPS with accounts; `WITH="chain observability"` adds a local chain with the contracts and Prometheus with Grafana. [INSTALL](INSTALL.md) goes from an empty computer to a working console, and through upgrade and return. `make down`, `logs`, `images`, `server-env`.
- Scans: `make scan-images`, `scan-libraries` and `scan-secrets`, with every accepted finding explained; CI jobs `containers` and `supply-chain`; a release workflow with lists of what is inside each image. Alert rules for Prometheus, sizes of the runs' disk in `/metrics`, `delora-worker --check`.
- Documents: [LIMITATIONS](docs/LIMITATIONS.md), [model card](docs/ai/MODEL_CARD.md), [third-party notices](THIRD_PARTY_NOTICES.md) (`make notices`), [admin guide](docs/ops/ADMIN_GUIDE.md), [API reference](docs/architecture/API_REFERENCE.md), pictures in the [user guide](docs/ui/UI_GUIDE.md), a new [demo runbook](docs/process/DEMO_RUNBOOK.md).
- **Live nodes (ADR-023)**: people on other computers join a run with a key, train DistilBERT or TinyLlama on their own data and send only their update; the firewall judges it before it is merged. Page **Live nodes** with the last verdict of every node, program `python -m delora_client.node`, guide [LIVE_NODES](docs/ops/LIVE_NODES.md). Off unless `DELORA_LIVE_ENABLED=1`.
- Page **Model** and a panel on Overview: from the open-source model, with its exact version and the hash of its weights, through every node and the firewall to the new model (`GET .../lineage`). Runs record the exact model and data set they used.
- A round under way shows its nodes one by one: waiting, training, done, with times.
- Exports of the Clients table (CSV) and of the audit log (CSV and JSON lines), equal to what the table shows. Filters by reason and flag; saved views.
- Studio: one round on view across all panels, 95% intervals on the scoreboard, and a report that prints like the console.
- Browser tests: every page shows the same counts for a round; the console catches up after a cut connection, a restart of the API and missed events.
- Command palette: a client shows its verdict, a round how its clients were judged, a run what it is, a page its keys; the matching letters are underlined; "Recent" leads back to the last runs, clients and Studio sessions of this tab; new command "Choose a run". A run that arrives while the palette is open no longer changes what Enter opens.
- Browser tests for the frame, 27 old links and the path from a recorded run to a live attack without a mouse (`frame.spec.ts`, `links.spec.ts`, `demo.spec.ts`).
- Run picker (`r`): every run by experiment with its settings side by side, a search that understands "backdoor 40 seed 3", and a small trace and the rounds of the run before it is opened.
- Status panel in the top bar: how the run was made and scored, every service with its reason, the environment with the evidence for its name, the active policy and the chain.
- `make watch-load`: many pages on one run, and how fast answers and new rounds reach them ([PERFORMANCE](docs/ui/PERFORMANCE.md)).
- Live data: events `round.aggregated` and `results.updated`, the audit log newest first (`order=desc`), reconnection as soon as the API answers, and `e2e/live.spec.ts`, which writes rounds to disk and times them on screen.
- `tests/test_technologies.py`: fails when a library appears that neither the proposal nor a requirement names. Work package P5-16 for Pinata IPFS.
- Refinement Phase 0: feature inventory and requirements baseline (`docs/refinement/`), golden verdict test, a recorded answer of every endpoint, and `scripts/surface.py`, which fails when a route, endpoint, event, command, make target or config key disappears. Tests for the commands, keys and events that had none. `npm run refinement-screens` photographs every page. No product code changed.
- Benchmarks shows the held-out aggregator comparison (P2-08): the firewall next to six other methods, by attack and attacker ratio (`Results.comparisons`). P5-11: a verdict log on the Spectral page.
- P5-08, P5-10 (started before the P2 and P3 gates): Attack monitor. `GET /runs/{run_id}/attacks` (IF-API-21) joins verdicts, attribution and ground truth on the API side; the `/attacks` page shows every client in every round with the round's measured rates, suspected against actual attacks, and updates live. Slashed stake joins with the bridge.
- P5-12 (FR-14, started before the P2 and P3 gates): the Clients table and the client drawer show a flagged client's suspected attack, coordination, confidence and first flagged round when the round's policy has attribution rules; `ClientRow.attribution` in the API. Plain sentences for `S1:NORM_BOUND`, `S1:REF_ALIGNMENT` and `S1:COHORT_ALIGNMENT`, labels for their scores, and Stage 2 in the stage filter. No verdict changes.
- Training runs without Colab: `scripts/lab_pc/run_queue.sh` with `make p2-07-local` and `make p3-05-dev-local` run real experiment configs on this computer at a pinned commit, on an NVIDIA GPU if present and otherwise on the CPU; `run_experiment.sh` no longer stops without a GPU; the P2-07 section states which seeds ran on which hardware.
- P2-08, P2-09, P2-10: held-out results of the aggregator comparison, the product-mean arm and the Stage 1 score ablation in RESULTS.md, with conclusions in ADR-015 1.3.0 and ADR-021 1.2.0. No default changed.
- P2-08, P2-10: the generated sections mark every pre-registered expectation as held, not held or not judged (`delora_lab.expectations`); `make p2-08-trust` recomputes FLTrust's trust scores and FoolsGold's weights from the stored updates; timing and restart disclosures next to the tables.
- P4-01, P4-05 to P4-08: contract specification (`docs/architecture/CONTRACTS.md`) with gas and Slither triage; unit, fuzz and invariant tests; deploy scripts that write `deployments/<chainId>.json`; `make contracts-test`, `contracts-lint`, `contracts-gas`, `contracts-coverage`; CI job `contracts`; chain and bridge threat model; audit findings A5, A7 and A11 closed.
- P3-01, P3-02 (ADR-019 1.1.0): Stage 2 temporal memory. Per client a momentum of its unit label-skew residual, keyed by client id. BLOCK only when Stage 1 quarantined the client and its persistence exceeded `tau_persist` for `k` rounds. Identities that join after the founding cohort are on probation for `k` rounds. History is kept per run in `<run>/_stage2/` and survives a restart. The policy `stage2` block is omitted from the hash while absent, so published policies and verdicts are unchanged. Capabilities now report Stage 2 available.
- P3-03: Studio sessions merge the ALLOWed updates with the trimmed mean (FR-8). The federated lab runner already did.
- P3-06: with Stage 2 on, attribution takes `first_flagged_round` from the Stage 2 history and adds `rounds_in_ring` and `persistent_partners`. The console explains the `S2:` reasons and the Persistence score, and shows the Temporal flag as flagged, clear or "not run by this record's policy".
- P3-04 (ADR-022): adaptive Sybil attack `adaptive_sybil`. A colluding ring that lowers its members' similarity, matches the honest update norm, spreads or weakens its attack, or sleeps first, within a relative-norm budget (0 is the plain backdoor). Available in the lab simulator and the Studio.
- P3-05 (preparation): adaptive-attacker configs (`experiments/configs/p3/adaptive/`), `delora_lab.adaptive_eval` with a guarded RESULTS section, target `p3-05-adaptive-collect`, Colab notebook `colab_p3_adaptive.ipynb` and hand-over P3-05-adaptive.
- API: `temporal_flag` comes from Stage 2 records. `spectral_flag` comes from `S1:` reasons, so a Stage 2 BLOCK still shows its Stage 1 flag. The identity-rotation preset needs an active policy with Stage 2.
- P3-05 (preparation): draft pre-registration `p3-05-stage2`, 12 development configs (`experiments/configs/p3/stage2_dev/`), `delora_lab.stage2_fit` (ADR-019 decision 6), `delora_lab.stage2_eval` and the guarded RESULTS section, targets `p3-05-stage2-fit` and `p3-05-stage2-heldout`, Colab notebook `colab_p3_stage2_dev.ipynb` and hand-over P3-05.
- P2-03 (ADR-021): optional Stage 1 norm bound (robust z of the update norm) and alignment checks (cosine to the coordinator's mean class direction and to the leave-one-out trimmed mean of the other clients), QUARANTINE only; policy schema fields off by default with unchanged hashes; `policies/norm_alignment.yaml` 0.4.0 with thresholds from `python -m delora_lab.calibrate --norm-alignment` (E-1 seeds 0-2); pre-registration `p2-03-norm-alignment`; configs and targets `untargeted-dev`, `calibrate-norm-alignment`, `p2-03-heldout`.
- P2-04 (ADR-017, in progress): attack attribution in `extra["attribution"]` (schema 1) for QUARANTINE and BLOCK records, rules in an optional policy `attribution` section, `python -m delora_lab.attribution_fit` (Youden fit on development seeds); verdicts byte-identical with attribution on and off.
- P2-07: Colab path for hand-over H5 (`notebooks/colab_v3_distilbert.ipynb`: T0 first, seed-by-seed order, resumes from Drive, packs the class references).
- P2-11: generated TinyLlama sections for the P1-11 and P2-06 pre-registrations (render from the imported runs, list incomplete ones); the federated runner records peak GPU memory per round.
- Tests: the I-14 projection-cache test compares hit and miss time instead of a fixed 50 ms bound, which failed on a loaded machine.
- P2-11: `make attribution`, `make llm-run` (`LLM_CONFIG`, `LLM_OUT`) and the P2 targets documented in CONFIGURATION.md and the README.
- P2-05: held-out attribution matrix published: backdoor and noise hold, sign-flip fails (never output); no honest client given a payload label.
- P2-11: generated P2-07 section (`delora_lab.v3_protocol`): final-round CTA/ASR with bootstrap intervals over seeds, paired ASR effect, C1-C4, per-round table and curves, unfinished runs listed; `make p2-07-rescore` for the 0.4.0 detection re-score.
- P2-07: v3 protocol pre-registered (40 federated DistilBERT runs, seeds 10-14, 5 rounds, firewall vs Stage 1 off); configs, lab-only policy `experiments/lab/distilbert_stage1_off.yaml` 0.8.0 and lab-PC hand-over H5.
- P2-03: held-out result for the norm bound and alignment checks (policy 0.4.0): noise detected at minority ratios only, sign-flip not detected, FPR 3.0%; the default policy stays 0.3.0 (ADR-021 1.1.0).
- P2-04: attribution rules fitted on development seeds and frozen in `policies/attribution.yaml` 0.5.0 (`attribution_fit --write-policy`); ADR-017 accepted. The sign-flip rule did not survive the fit and is never output.
- P2-11: generated RESULTS sections for P2-05, P2-08, P2-09 and P2-10 behind their pre-registrations (`delora_lab.report_p2`), `make attribution` and `make llm-run`.
- P2-10: `delora_lab.ablation` (each Stage 1 score alone, all together, each removed, shipped rules as reference) over stored reports; frozen pre-registration `p2-10-ablation`, config and `make p2-10-ablation`.
- P2-09: `product_mean_svd` aggregator (rank-r SVD of the mean product; not FedEx-LoRA) with lab and Studio arms with and without the firewall; `factor_averaging_error` and `delora_lab.aggregation_audit` (`make aggregation-audit`); frozen pre-registration `p2-09-product-arm` and `make p2-09-product`.
- P2-08: Multi-Krum, FoolsGold and FLTrust (class-reference server update) in `delora_engine.aggregation.baselines` with `aggregate_round`, replacing the `planned.py` stubs; Studio arms `krum`, `foolsgold`, `fltrust` (opt-in; FLTrust real mode only); runner sweep mode `comparison`; frozen pre-registration `p2-08-baselines` and `make p2-08-compare`.
- P2-02: optional Stage 1 random projection sketch (`stage1.sketch_dim`, `sketch_seed`; seeded random sign matrix, Johnson-Lindenstrauss cosine bound, measured on TinyLlama-size adapters); exact stays the default.
- P2-05: attribution evaluation (confusion matrix with unknown, per-class precision and recall with Wilson intervals, ring-vs-lone and exact-group accuracy, time to first flag), `delora_lab.attribution_eval`, draft pre-registration `p2-05-attribution`, held-out scoring configs and `make attribution-fit` / `make p2-05-heldout`; the runner trains class references when a policy has attribution rules.
- P2-06 Part A: TinyLlama measurement policy 0.6.0 for the clean calibration run, `calibrate --write-policy` (refuses a version another policy file uses), held-out noise and sign-flip configs, draft pre-registration `p2-tinyllama-untargeted`, hand-over H4.
- P2-05 item 1: `delora_engine.evaluation.stats` (Wilson interval, seeded percentile bootstrap).
- P1-10 (ADR-018 accepted): behaviour probe: worker job `probe`, `POST/GET /experiments/{id}/probes` and `GET /probes/{id}` (IF-API-20), fixed versioned prompt set with the run's own trigger and target, `ExperimentSummary.probe_available`, console Probe panel on Overview.
- P1-12, P1-08, P1-11 Part A (ADR-018): lab-PC GPU scripts `scripts/lab_pc/` (environment check, pinned setup with CUDA torch, P1-01 step measurement, resumable federated run, bundle packing; all with `--cpu-smoke`), Colab notebooks calling the same scripts, P1 TinyLlama configs, `delora_lab.calibrate --federated-run`, draft pre-registration `p1-tinyllama-backdoor`, hand-overs P1-01, P1-08, P1-11.
- P1-09 (ADR-018, ADR-004): `delora-admin import-run` (safe extraction: paths, links, file types, size and ratio limits, per-file sha256, safetensors headers; atomic and idempotent), `python -m delora_lab.bundle` packer, `source`/`imported_utc` on experiments, Replay tag and banner in the console; llama-tiny CPU smoke config.
- P1-07 (ADR-018): `python -m delora_lab.federated` resumable federated runner (simulate, firewall, merge ALLOWed only, evaluate, per-round checkpoint); host rule `delora_common.hosts` (`ModelSpec.gpu_required`); Lab and Studio real runs return `422 model-needs-gpu` on hosts without CUDA; `GET /capabilities` gains `models` and `lab.real_model`/`lab.real_available`.
- P1-02..P1-06 (ADR-018): federated causal-LM path on the AG News prompt task (label-token loss, 4-bit QLoRA on CUDA), rank-classification evaluation (CTA, ASR, false trigger rate, held-out loss), class references per label word, attack tests on llama-tiny; DistilBERT golden fingerprint.
- Implementation plan and prompt pack (`docs/process/IMPLEMENTATION_PLAN.md`, `PROMPT_PACK.md`); ADR-017 (attack attribution), ADR-018 (federated causal-LM lab), ADR-019 (Stage 2), ADR-020 (bridge and contract changes), all proposed; FR-14 and FR-15 in REQUIREMENTS.
- P0 closeout: progress ledger (`docs/process/PROGRESS.md`, all 76 WPs) and hand-over files (`docs/process/handover/`, with P0-02 Docker install); prompt pack 2.0.0 (one prompt per phase); plan 3.3.1.
- P0-04: pre-registration protocol (`docs/results/prereg/TEMPLATE.md`) and the `delora_lab.prereg` guard wired into the results generator; ADR-008 extended.
- I-01: uv workspace (`delora-common`, `delora-client`, `delora-engine`, `delora-lab`), Python 3.11,
  `uv.lock` with CPU-only torch, Makefile, pre-commit, GitHub Actions CI.
- I-02: documentation set (requirements, threat model, architecture, interfaces, ADR-000..011,
  audit findings register, roadmap, contributing, related work, master context).
- I-03: typed experiment config, versioned firewall policy with hashing, model registry
  (DistilBERT `q_lin/v_lin`, TinyLlama `q_proj/v_proj`), safetensors artifact schema,
  generated CONFIG_REFERENCE with a drift test.
- I-04: coordinator-trained frozen head (ADR-009), CPU LoRA trainer, `delora_client.train` CLI.
- I-05: Colab QLoRA notebook for TinyLlama and `training/causal_lm.py`.
- I-06: Dirichlet partitioner with skew report and heatmaps.
- I-07: attack library: backdoor, Gaussian noise, sign-flip, adaptive-Sybil stub; CTA/ASR metrics.
- I-08: round simulator with isolated ground truth, manifests and resume.
- I-09: FedAvg, coordinate median, trimmed mean; Krum and FoolsGold stubs; global CTA/ASR evaluation.
- I-10: Stage 0 validator (12 rules with reason codes), verdict records with evidence hashes,
  append-only audit log, firewall CLI.
- I-11: Stage 1 spectral engine (factors/product, none/mean/median centring, per-client
  spectral/peer/combined scores, decision v1), Stage 2 stub.
- I-12: experiment runner, null calibration, detection metrics, figures, RESULTS generator, demo script.
- Threshold-free AUROC of the Stage 1 scores in every detection table (`evaluation.detection.auroc`).
- Post-hoc (not adopted) round-relative peer z-score analysis, `docs/results/posthoc_peer_z.py`.
- Stage 1 decision rule v2 (ADR-012): coordinator class references
  (`delora_client.training.reference`, CLI and cache), label-skew projection and
  `projected_peer` / `class_energy` scores, projected-space PCA, `reference_dir` in the
  pipeline and firewall CLI, `tau_projected_peer` calibration.
- Pre-registered held-out experiments `e1_null_holdout`, `e2_holdout`, `e3_holdout`
  (`make holdout`) and their RESULTS section, which checks the ADR-012 criteria.
- `policy=<path>` engine variants, so v1 and v2 are scored side by side on the same rounds.
- Demo: coordinator reference step, scree and projected scatter figures; E-2 client profile.
- I-13: `delora-api` package (FastAPI, read only): `create_app(settings)`, `DELORA_API_*` settings,
  request ids, JSON request logs, RFC 9457 problem+json errors; `/api/v1` health, system (derived
  run mode), experiments, rounds, round detail and clients over an index of run ids; committed
  `delora-api/openapi.json`; `make api`, `make openapi`, `make backfill` (docs/architecture/API.md).
- I-13: `round_result.json` (IF-ENGINE-4), written by the pipeline for every firewall run and at
  round level for the primary run only; backfill for existing runs; simulator manifests carry
  `simulated: true`.
- I-14: read API endpoints for projection (3-D PCA via the engine's `client_matrix()`, cached
  per input hash), client history, cursor-paginated audit log, policies with first-use time,
  results with benchmark gates (`experiments/gates.yaml`), and the simulation ground-truth
  overlay (simulated rounds only, through `evaluation/detection.py`).
- `stage1_spectral.client_matrix()`: Stage 1's normalisation and centring as a public function;
  `analyse()` calls it. Bit-identical to the previous engine (golden test).
- I-15: event broadcaster (500-event replay buffer, resync) with an artifact tailer and
  `WS /api/v1/ws/events` (docs/architecture/TELEMETRY_EVENTS.md); Detection Lab job queue
  (one worker process; synthetic and real modes; 409 when busy; cancel removes partial output;
  403 unless `DELORA_LAB_ENABLED=1`); `GET /chain/status` (configuration only).
- The I-11 synthetic round generator moved unchanged to `delora_engine.evaluation.synthetic`
  (DR-002 testbed); the synthetic lab policy calibrated on it
  (`experiments/lab/synthetic_policy.yaml`).
- I-16: new `delora-dashboard` (Vite, React 18.3, strict TypeScript, Tailwind v4 via
  `@tailwindcss/vite`), nine lazy routes each with an error boundary, an openapi-fetch client with
  the generated `schema.d.ts` (`make api-types`), one TanStack Query hook per endpoint, problem+json
  parsed into `ApiError` with the request id, fixtures recorded from the real API and served by MSW,
  a rendered-literal check (ADR-008), Playwright, `make dev`, and a CI `dashboard` job
  (docs/ui/README.md).
- I-17: design system: tokens (light and dark), verdict colours with a shape per verdict, Radix
  primitives, app shell with live-connection indicator, provenance tooltips naming the endpoint and artifact behind a number.
- I-18: Overview page: run and round pickers in the URL, stat tiles, round phase stepper (M4/M5
  phases shown as not yet available), highest-risk clients, scree preview, client drawer.
- I-19: Spectral page: scree with the lambda threshold, per-client statistic with its threshold,
  3D cluster view (three.js, instanced, keyboard orbit, lazy) with a 2D fallback and a table view,
  and the "Simulation ground truth" overlay for simulated runs only (ADR-006).
- I-20: Clients page: filters in the URL, compact rows, virtualised table, client history and
  audit records in the drawer.
- I-21: Detection Lab page: form with the API's limits, job progress over the event stream,
  verdict summary, cancel, links into Overview and Spectral; disabled and busy states.
- I-22: Benchmarks (gates as Pass / Missed / Not measured beside their targets, detection and
  E-5 charts, V-1 baseline), Audit log (filters, cursor paging), Policy (versions, parameter
  diff) pages.
- I-23: Chain and ledger page: not deployed, simulated (watermarked) and Anvil/Sepolia modes;
  read-only viem reads of code, round id and events.
- I-24: Playwright suites for routes (axe, both themes), flows, keyboard, visual baselines and
  performance budgets; UI guide, design tokens, accessibility, chain view, performance docs;
  demo runbook; screenshots of real runs.
- E-5 timing-only scaling experiment (`experiments/configs/e5_scaling.yaml`, `make scaling`,
  `delora_lab.scaling`): Stage 1 time at 5, 10, 20, 40 and 60 clients, no attack.
- API: `lab_mode` on experiments, `aggregate` on round detail.
- E-5 section in RESULTS (`delora_lab.report`).

- I-25: one light theme with the PRODUCTION ADDENDUM tokens: dark theme, theme switch and the
  purple simulated colour removed; neutral Simulated tag; page header with breadcrumb; 32/36 px
  controls; edge-to-edge tables; EmptyState with icon, one sentence and one action; flat 3D marks;
  chart palette ink/accent/slate; dev-only Shift+G grid overlay; `check-single-theme.ts` in lint;
  single-theme contrast test; visual baselines for every page at 1440×900 and 1920×1080;
  docs/ui/POLISH_CHECKLIST.md.
- I-26: console command palette (Ctrl/Cmd+K: pages, experiments, rounds, clients by id, quick
  run, shortcuts; fuzzy search; ARIA combobox), keyboard shortcuts with a help dialog (g o/s/c/t/
  b/a, [ ], /, ?, Esc; silent in text fields), toasts (bottom right, at most 3, 5 s, pause on
  hover or focus, polite live region) for lab jobs, copies and saved views; table refinements
  (saved views of filters and columns per page in localStorage, Columns menu, column resize by
  mouse or keyboard, sticky first column, density toggle, keyboard multi-select with a selection
  bar); run breadcrumbs; per-page last-viewed memory. Tests for every shortcut and command, axe
  with the palette open, and a keyboard-only demo-path E2E.
- I-27: database and job queue. `delora_api.db` (SQLAlchemy 2, Alembic migration `0001` with
  `jobs`, `job_events`, `workers`, `scenarios`, `nodes`, `sessions`, `session_rounds`, `users`,
  `user_actions`); `DATABASE_URL` (SQLite by default, PostgreSQL supported and tested in CI) and
  `DELORA_MODE` (`local` migrates at start, `server` requires `python -m delora_api db upgrade`).
  New `delora-worker` package (`make worker`; `make dev` runs API, worker and dashboard): row-lock
  claims (SKIP LOCKED on PostgreSQL, claim token on SQLite), heartbeats every 5 s, cancellation,
  stale jobs become `interrupted` and can be retried (`POST /api/v1/lab/jobs/{id}/retry`,
  `attempt`), configurable concurrency. Detection Lab jobs run on the queue with the same public
  API and event types and survive API restarts (ADR-013). `GET /api/v1/capabilities`: firewall
  stages (Stage 2 only when the engine reports it), registry attacks with parameter schemas,
  aggregators, run modes, lab limits and worker liveness, studio, auth, chain. The console reads
  it: Lab form choices and limits, Temporal flags and phase, a no-worker notice, Interrupted
  status with Retry. `.env.example` and `docs/ops/CONFIGURATION.md` list every variable.
- I-28: roster-based rounds (ADR-014). `delora_client.simulate_round_from_roster` runs a round
  from an explicit list of nodes (designated role, join and leave rounds, sample count, IID or
  Dirichlet data, registry attack with parameters, ring, sleeper start round, identity rotation)
  in synthetic or real (LoRA training) mode; `simulate_round` is unchanged and pinned by a
  regression test. The DR-002 testbed moved to `delora_common.synthetic` (the engine re-exports
  it) and gained per-node rows. `delora_api.studio.rounds.run_round` runs a roster round as a
  normal run (`runs/studio/<session>`, run id `studio--<session>`); the engine gets only the
  round folder, and no role, ring or profile is written to any file (tested).
- I-29: Studio API under `/api/v1/studio` (IF-API-17): scenarios (CRUD, duplicate), nodes (one,
  bulk, change, remove), nine presets with instantiate, sessions (start, step, run n, pause,
  resume, stop) over frozen scenario snapshots with live roster edits from the next round,
  per-round results, a scoreboard (designated role × merged/excluded, precision, recall, honest
  false-positive rate, time per round) and a timeline. Limits: 60 synthetic nodes, 20 real
  nodes, 20 rounds. Rounds run in the worker (job kind `studio`). Six `studio.*` WebSocket events.
  `capabilities.studio` reports the switch (`DELORA_LAB_ENABLED`), limits and presets.
- I-30: Studio console page (`/studio`, between Clients and Benchmarks; `g t`): Scenarios,
  Sessions and Quick run tabs (`/lab` redirects to the Quick run tab, which is the former Detection
  Lab page). Presets gallery; a three-column scenario builder (settings, nodes, composition with
  the API's warnings); a node drawer and "Add honest nodes" / "Add Sybil ring" dialogs built from
  the capabilities schemas (registry attacks only; nullable attack parameters left blank are not
  sent). Palette command "Open the latest Studio session". Designated roles are drawn as rings
  (solid honest, dashed malicious) and labelled "Designated role (you assigned)". Timed E2E: a
  20-node, 40% Sybil scenario built through the UI in under 60 s.
- I-31: live run console (`/studio/sessions/:id`): control bar (Run round, Run 5, Run to end,
  Pause, Stop, speed, round counter, Simulated), a network view of tiles grouped by verdict with
  role ring, verdict history strip and a 150 ms move, node detail, roster edits between rounds,
  and Spectral (role overlay), Scoreboard and Timeline (scrubbing) tabs. E2E acceptance: an
  8-node ring added at round 3 of a 12-node network is quarantined, from the UI, in under 2 min.
- I-32: aggregator comparison (ADR-015): one frozen scenario, seed and roster run as one session
  per arm (FedAvg, coordinate median, trimmed mean, DeLoRA-Shield firewall + trimmed mean);
  identical inputs are asserted by the API and before every round by the worker; arms without the
  firewall record no verdicts and write under `runs/studio/_baseline`. Comparison page with small
  multiples on shared axes (detection only in synthetic mode, also CTA and ASR in real mode).
  Scenario files: schema-versioned YAML export, validated import, re-import with a field-level
  diff and a dry run. `GET /studio/sessions/{id}/report`: printable HTML report with every
  manifest, result, aggregate and policy hash and an A4 print stylesheet; CSV/JSONL exports of the
  scoreboard and verdicts. Migration 0002 (`comparisons` table); `capabilities.studio.comparison_arms`;
  optional `studio` key in `experiments/gates.yaml`.
- I-33: accounts and security (ADR-016). Server mode: local accounts (argon2id; 12 to 128
  characters, a bundled list of 46,887 breached passwords, no composition rules), server-side
  sessions in an `HttpOnly`/`Secure`/`SameSite=Lax` cookie (only its HMAC is stored; 12 h idle
  expiry), a per-session CSRF token and an origin check on every change and on the WebSocket,
  lockout after 10 failures for 15 min, 10 sign-ins per minute per address and 30 job-creating
  requests per minute per user. Viewer, Analyst, Operator and Admin roles enforced on every route
  by one dependency from a route table (fail closed; a generated test covers every route and
  role). User action audit with an admin page and CSV/JSONL export; per-user saved views. Security
  headers and CSP on the API, the session report and the console (`script-src 'self'`); HSTS in
  server mode. Server mode refuses a missing, short or placeholder `DELORA_SECRET_KEY` and the
  `CHANGE_ME` database password; local mode refuses a non-loopback host and shows a Local mode
  badge. `delora-admin` CLI (create-user, reset-password, unlock, list-users). Console: sign-in
  page, Account menu, role-aware navigation, buttons and command palette, Users and User activity
  pages. Migration 0003 (`auth_sessions`, `user_actions.request_id`); new settings
  `DELORA_SECRET_KEY`, `DELORA_SESSION_IDLE_S`, `DELORA_COOKIE_SECURE`; `capabilities.auth` gains
  `roles` and `idle_timeout_s` and reports `password` in server mode. CI `security` job: server-mode
  E2E (sign-in, CSP blocks an injected inline script) and the OWASP ZAP baseline scan, failing on
  High alerts. `SECURITY.md`, `docs/security/THREAT_MODEL_CONSOLE.md` (STRIDE, ASVS L1).
- I-34: operations. `GET /api/v1/healthz` (liveness, no database) and `GET /api/v1/readyz`
  (database at the migration head, a worker heartbeat younger than `JOB_STALE_S` when the lab is
  on, `RUNS_DIR` writable; 503 with the failing checks). Prometheus `GET /metrics`: requests and
  latency by route template, queue depth, running jobs, job duration by kind and status, worker
  heartbeat age, Stage 1 time per round, verdict counts, WebSocket connections (server mode:
  bearer `DELORA_METRICS_TOKEN`). JSON logs carry `request_id`, `user_id` and `job_id`, credential
  values are redacted, level from `DELORA_LOG_LEVEL`. `delora-admin backup` (timestamped, mode
  0600 archive of every table plus an index of `runs/` manifests; portable between SQLite and
  PostgreSQL) and `delora-admin restore` (`--dry-run` or `--yes`; checksums, revision and worker
  checks, one transaction). Graceful shutdown: the API drains for `DELORA_SHUTDOWN_GRACE_S`; the
  worker lets a Studio session finish its round and pause, and marks jobs still running after the
  grace `interrupted`. Console: API and Worker status in the top bar, an Admin **System** page
  (versions, uptime, readiness, queue, workers, disk use, recent errors, failed jobs). Optional
  Prometheus and Grafana files in `deploy/observability/` (one dashboard). `docs/ops/RUNBOOK.md`,
  `docs/ops/BACKUP.md`. No migration; `capabilities` unchanged.

### Fixed
- API: the run index is refreshed before each Detection Lab event, so a client that refetches
  `/experiments` on `lab.job.finished` sees the new run (it was cached for up to 2 s and the
  console's "Open in Overview" could show a run it did not know yet).
- Console: `Panel bodyClassName` now replaces the default padding (it was appended and never took
  effect); icon-only buttons are square, so their icons are no longer squeezed to a few pixels;
  stacked charts keep their spacing (I-25).
- Console: fast typing in the Clients id search no longer drops characters (the box waited for
  the URL); a page opened with no run in its URL keeps its restored last view (I-26).
- Console: a dialog taller than the window now scrolls its body, so its buttons stay reachable
  (found by the I-30 E2E on a 720 px high window) (I-30).
- Console: opening a page whose remembered last view adds nothing to its URL (for example
  `/studio?mode=quick`) no longer redirects to itself in a loop and shows a blank page (I-33).
- API: in server mode with an outdated schema, the job event relay stopped for good at start
  (and the error resurfaced at shutdown); it now waits for `db upgrade`, so the console's live
  job events work without a restart (I-34).
- Console: a slow answer could lose the step after creating something (opening the new
  scenario's builder, for one): mutations waited for the list refetch before their own success
  handlers ran, and the default run selection could replace a navigation still loading its page.
  Both are fixed; found by the E2E suite under load (I-34).

### Moved
- The prototype dashboard moved unchanged to `legacy/delora-dashboard-v0/` (I-16).

### Changed
- CI now also runs on pushes to `feat/**` branches (it ran only on pull requests and on `develop` and `main`).
- Policy 0.2.0: thresholds calibrated on E-1 seeds 0-2; client rule is peer AND spectral (ADR-010).
- Policy 0.3.0 (default): decision rule v2, `tau_projected_peer` 0.2849 (E-1 seeds 0-2).
  v1 frozen in `policies/v1.yaml`; the policy hash omits new fields at their legacy defaults, so
  published hashes are unchanged.
- E-4 runs on the v1 policy (v2 requires the factors representation).
- Pre-plan code, data and documents moved to `legacy/` (audit findings A1-A16).

### Known issues
- Decision rule v1 detects no Sybil in E-2/E-3 (recall 0, FPR 0) although the peer score ranks
  attackers above honest clients (AUROC 1.0 in 7/9 E-2 rounds). See ADR-010 Outcome;
  superseded by v2 (ADR-012).
- Stage 1 collusion scores do not catch untargeted noise/sign-flip attackers (by design;
  measured recall 0 under v1 and v2).
- Colab QLoRA notebook not yet executed on a T4.
- Held-out evaluation of decision rule v2 (ADR-012, pre-registered): honest FPR 0 (pass); recall
  0.667 at 20% attackers misses the 0.8 target (0.875 at 40%, 0.944 at 60%).
- Backdoor ASR with the firewall in the loop is not measured yet (needs the M4 aggregation path).
