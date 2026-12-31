"""docs/ops/PERFORMANCE.md from the record of a complete drill (P6-08):

    make drill OUT=docs/ops/server_drill.json && python scripts/drill_page.py

Every figure of the page comes from the record; the sentences around them are here.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
RECORD = REPO / "docs" / "ops" / "server_drill.json"
PAGE = REPO / "docs" / "ops" / "PERFORMANCE.md"
#: Light use for a long time: in containers (scripts/endurance.py), and with a live run on DistilBERT.
HOURS = REPO / "docs" / "ops" / "endurance.json"
HOURS_LIVE = REPO / "docs" / "ops" / "endurance_live.json"
#: The program of the first drill and the present one in turn, on one day: is a longer time the program's fault?
TWICE = REPO / "docs" / "ops" / "drills" / "2026-12-31-old-and-new.json"
FIRST = REPO / "docs" / "ops" / "drills" / "2026-12-28-all-six.json"
AIM_READERS = 50


def ms(x: float) -> str:
    return f"{x:,.0f} ms"


def seconds(x: float) -> str:
    return f"{x / 1000:.1f} s" if x >= 1000 else ms(x)


def met(yes: bool) -> str:
    return "met" if yes else "missed"


def table_of_the_load(load: list[dict[str, Any]]) -> str:
    def row(name: str, cell: Any) -> str:
        return f"| {name} | " + " | ".join(cell(x) for x in load) + " |"

    def cpu(which: str) -> Any:
        return lambda x: f"{float(x['containers_in_the_middle'][which]['cpu'].rstrip('%')):.0f}%"

    def time(kind: str, mark: str, unit: Any = ms) -> Any:
        return lambda x: unit(x["times_ms"][kind][mark])

    return "\n".join(
        (
            f"| {load[0]['listeners']} listeners and | "
            + " | ".join(f"{x['readers']} readers" for x in load)
            + " |",
            "|---|" + "---|" * len(load),
            row("An answer: median", time("read", "median")),
            row(
                "**An answer: 95% within** (aim: 300 ms)",
                lambda x: (
                    f"**{ms(x['times_ms']['read']['p95'])}**, {met(x['aims']['ms_read p(95)<300'])}"
                ),
            ),
            row("An answer: 99% within", time("read", "p99")),
            row("An answer: slowest", time("read", "max")),
            row(
                "All together, five questions each: the last answer after",
                time("together", "max", seconds),
            ),
            row("A sign-in: 95% within", time("signin", "p95")),
            row("A quick run from the click to its end: median", time("run", "median", seconds)),
            row(
                "A live event: 95% within (aim: 1 s)",
                lambda x: (
                    f"{ms(x['times_ms']['event']['p95'])}, {met(x['aims']['ms_event p(95)<1000'])}"
                ),
            ),
            row("Requests a second", lambda x: str(x["requests_per_second"])),
            row(
                "Wrong answers",
                lambda x: f"{x['wrong_answers']['share']:.0%} of {x['wrong_answers']['of']:,}",
            ),
            row("Live connections lost", lambda x: str(x["connections_lost"])),
            row("Processor of the API, in the middle (100% is one thread)", cpu("api")),
            row("Processor of the worker", cpu("worker")),
        )
    )


def table_of_the_failures(checks: list[dict[str, Any]]) -> str:
    def cell(text: str) -> str:
        return text.replace("|", "\\|")

    head = "| What was done | What should happen | What was seen | |\n|---|---|---|---|\n"
    return head + "\n".join(
        f"| {cell(c['done'])} | {cell(c['expected'])} | {cell(c['seen'])} | "
        f"{'as expected' if c['as_expected'] else '**not as expected**'} |"
        for c in checks
    )


def how_much_it_varies() -> str:
    """The same load on two days, and two versions of the program on one day."""
    first, both = (json.loads(p.read_text(encoding="utf-8")) for p in (FIRST, TWICE))
    then = next(x for x in first["load"] if x["readers"] == AIM_READERS)["times_ms"]["read"]["p95"]
    old, new = (
        " and ".join(str(r["answer_ms"]["p95"]) for r in both["runs"] if r["program"] == commit)
        for commit in dict.fromkeys(r["program"] for r in both["runs"])
    )
    return f"""**How much these times vary.** On {first["day"]} the same measurement gave {ms(then)} with {AIM_READERS} readers
([record](drills/{FIRST.name})). To see whether the program had become slower, the program of that day and
the present one were measured in turn on {both["day"]}: the old one needed {old} ms, the present one {new} ms
([record](drills/{TWICE.name})). So it is not the program: the laptop was slower that day, with other
containers and an editor running beside the test. On a busy laptop the time lies around the aim."""


PROGRAMS = {
    "api": "API",
    "worker": "worker",
    "bridge": "bridge",
    "db": "PostgreSQL",
    "web": "web server (Caddy)",
    "chain": "local chain",
}


def memory_over_time(h: dict[str, Any], live: dict[str, Any]) -> str:
    """Does a server grow until it falls over? The highest figures of each third of the time."""
    found = h["containers"]

    def row(key: str, name: str) -> str:
        x = found[key]
        first, second, last = (f"{mb:,}" for mb in x["highest_mb_of_each_third"])
        return f"| {name} | {first} | {second} | {last} | {x['limit_mb']:,} |"

    rows = "\n".join(row(k, name) for k, name in PROGRAMS.items())
    steady = all(found[k]["levels_off"] for k in ("api", "worker"))
    verdict = (
        "**The API and the worker level off:** neither needs over 10% more in the last third than in the second."
        if steady
        else "**The memory did not level off:** in the last third the API or the worker needed over 10% more than in the second."
    )
    again = [name for k, name in PROGRAMS.items() if found[k]["started_again"]]
    restarts = f"Started again: {', '.join(again)}." if again else "No container was started again."
    rounds = 2 * h["quick_runs"]
    chain = found["chain"]["highest_mb_of_each_third"]
    # From the highest of the first third to the highest of the last: two thirds of the rounds.
    each = max(0.01, (chain[-1] - chain[0]) / (rounds * 2 / 3))
    room = int(found["chain"]["limit_mb"] / each // 50 * 50)
    api, worker = live["api_mb"], live["worker_mb"]

    def rise(key: str) -> tuple[float, float]:
        """Between peaks: the middle one of the first and of the last nine minutes."""
        mb = [x[key] for x in h["memory_mb_every_minute"]]
        return statistics.median(mb[:9]), statistics.median(mb[-9:])

    bridge = rise("bridge")
    return f"""Light use for {h["minutes"]} minutes ({h["day"]}, commit `{h["computer"]["commit"][:7]}`, [record](endurance.json)): two people read whatever the API can
answer, three pages keep their live connection, a quick run of 20 clients starts every 45 seconds, and the bridge
settles its rounds. The highest memory of each container in each third of that time, in MB, and the most it may take
([CONFIGURATION](CONFIGURATION.md#containers)):

| Container | first third | second | last | limit |
|---|---:|---:|---:|---:|
{rows}

{verdict} {h["right_answers"]:,} answers were right, {h["wrong_answers"]} wrong; {h["live_connections_lost"]} of {h["live_connections"]} live connections were lost. {restarts}

- **What still rises a little is no leak.** The API and the bridge keep the files of the rounds they have read, at most
  32,768 of them. The bridge went from {bridge[0]:.0f} to {bridge[1]:.0f} MB in {rounds} rounds that way. A trace of what each program
  holds showed nothing else that grows. The bridge's highest figures are its health check, a second Python every 30 seconds.
- **With a real model the worker needs more.** The same use for {live["minutes"]} minutes, the programs without containers, began with
  a live run on DistilBERT ([record](endurance_live.json)): the worker took {max(worker):,} MB while it prepared the model, {worker[-1]:,} MB at the end;
  the API took {max(api):,} MB at most. Real training of a quick run needs about 1.7 GB for itself
  ([RELEASE_VERIFICATION](../RELEASE_VERIFICATION.md)).
- **The local chain grows with every round,** because Anvil keeps the whole chain in memory: about {each:.0f} MB for a round of
  20 clients, so its limit is reached after about {room:,} rounds. Its container then starts again from the chain's file, which takes about half
  of the memory, and the bridge sends the last seconds once more. When that no longer helps, begin
  [a new local chain](BRIDGE_RUNBOOK.md#5-the-chain-does-not-answer). A public network has no such limit."""


def page(
    d: dict[str, Any],
    version: str,
    history: str,
    hours: tuple[dict[str, Any], dict[str, Any]] | None = None,
) -> str:
    load, checks, bridge, c = d["load"], d["checks"], d["bridge_after_the_load"], d["computer"]
    day = d["day"]
    of = {x["readers"]: x for x in load}
    answers = {k: ms(x["times_ms"]["read"]["p95"]) for k, x in of.items()}
    within = ", ".join(f"{t} with {k} readers" for k, t in answers.items())
    last = ", ".join(
        f"{seconds(x['times_ms']['together']['max'])} with {k} readers" for k, x in of.items()
    )
    aim = (
        f"**The aim, 300 ms with {AIM_READERS} readers, is "
        f"{met(of[AIM_READERS]['aims']['ms_read p(95)<300'])}**"
    )
    wrong = sum(round(x["wrong_answers"]["share"] * x["wrong_answers"]["of"]) for x in load)
    asked = sum(x["wrong_answers"]["of"] for x in load)
    lost = sum(x["connections_lost"] for x in load)
    slowest_event = seconds(max(x["times_ms"]["event"]["p95"] for x in load))
    good = sum(x["as_expected"] for x in checks)
    ended = "all ended as expected" if good == len(checks) else f"{good} ended as expected"
    power = (
        "**its battery**, which slows the processor down to about a third. With the charger the "
        "times are shorter"
        if c["on_battery"]
        else "mains. On its battery a laptop is several times slower"
    )
    system = c["system"].split("-x86")[0].replace("Linux-", "Linux ")
    busiest = load[-1]
    long, live = hours or [json.loads(p.read_text(encoding="utf-8")) for p in (HOURS, HOURS_LIVE)]
    api = float(busiest["containers_in_the_middle"]["api"]["cpu"].rstrip("%"))
    return f"""---
title: Load, and failures on purpose
status: living
owner: Shahbaz
version: {version}
last_updated: {day}
applies_to: v1.0.0-rc.1
---

# Load, and failures on purpose

How many people a server of DeLoRA-Shield stands, and what happens when something breaks (P6-08). Measured on
{day} at commit `{c["commit"][:7]}`; every figure is from [the record of that run](server_drill.json). How fast the
console itself is (size, first page, 3D) is in [ui/PERFORMANCE](../ui/PERFORMANCE.md).

| Question | Answer |
|---|---|
| How many can read at the same time? | 95% of the answers come within {within}. {aim} |
| And when all of them click in the same moment? | The last of all answers comes after {last} |
| Are the answers right under load? | {f"{wrong} wrong answers" if wrong else "yes: no wrong answer"} in {asked:,} requests, {f"{lost} live connections lost" if lost else "no live connection lost"} |
| Do open pages stay live? | yes: an event reaches {load[0]["listeners"]} open pages within {slowest_event} (95%), also beside {busiest["readers"]} readers |
| What if something breaks? | {len(checks)} kinds of failure were caused on purpose; {ended} |
| Does it grow over time? | {"no" if all(long["containers"][k]["levels_off"] for k in ("api", "worker")) else "**yes**"}: {long["minutes"]} minutes of light use; the API and the worker then need no more than before ([below](#memory-over-time)) |
| How fast is the bridge? | about {bridge["rounds_a_minute"]} rounds of 20 clients a minute on the local chain |

**All of it on one computer**, which ran the server, its database, the chain and the program that made the load, all at
once. A server of its own should be faster. Measure there before you promise anything.

## The computer

| | |
|---|---|
| Processor | {c["processor"]}, {c["cores_seen"]} threads |
| Memory | {c["memory_gb"]} GB |
| Power | {power} |
| System | {system}, Docker {c["docker"]} |
| Server | the set-up of [INSTALL](../../INSTALL.md) with HTTPS: Caddy, one API process, one worker, the bridge, PostgreSQL 16, a local chain with a block every second |

## Many people at once

`deploy/k6/load.js` does four things for {load[0]["seconds"]} seconds, with k6 (a test tool, no part of the product):

- **readers** open one page of the console after the other and look at each for 1 to 3 seconds. They do not all begin
  in the same moment;
- **{load[0]["listeners"]} listeners** only keep the live connection open, as a page on a wall does;
- a **quick run** of 20 clients and two rounds starts every 5 seconds;
- somebody **signs in** every 10 seconds.

When that is over, all readers open the first page **together**, in the same millisecond, as open consoles do when a
server is back.

{table_of_the_load(load)}

{how_much_it_varies()}

**What limits it.** The API is one process, and its threads stay on one core of the processor
([ADR-029](../architecture/adr/ADR-029-many-open-pages.md)); at {busiest["readers"]} readers it used {api:.0f}% of one. Several API
processes are not supported yet: the limit on sign-ins and the numbers of the live events live in the process
([THREAT_MODEL_CONSOLE](../security/THREAT_MODEL_CONSOLE.md#accepted-risks)). The worker and k6 took their share of the
same processor.

What was slow in earlier drills, their figures and records, and what was tried without effect are in ADR-029.

**The bridge.** The load made rounds faster than the bridge settles them: {bridge["settled_during_the_load"]} rounds were settled during the
load, and the other {bridge["settled_afterwards"]} in the {bridge["seconds_until_none_waited"]} seconds after it, {bridge["rounds_a_minute"]} a minute. Every update needs two
transactions of its own (commit and reveal), and the bridge takes one round after the other. A round with real training
takes minutes (about 14 for 20 clients on the development laptop), so nothing waits there. If quick runs should not go on the chain,
set `DELORA_BRIDGE_AUTO_ATTACH=live` ([CONFIGURATION](CONFIGURATION.md#bridge-to-the-contracts-fr-11)).

## Memory over time

{memory_over_time(long, live)}

## Failures on purpose

What should happen was written down before (`scripts/server_drill.py`).

{table_of_the_failures(checks)}

**What the drill found while it was written**

- While the database was away the API answered 500, as if it were broken itself. It answers 503 `database-unreachable`
  now, with the time to try again.
- Whoever opened the list of quick runs stopped the whole server for that moment, because its route waited for the
  database in the thread that hands out all answers. It no longer does, and a test asks every route.
- The threads of the API got in each other's way: half of its time went into changing between them. ADR-029 says what
  changed.
- The attack monitor became slower with every round that was settled on the chain: it went through every event of the
  contracts since their deployment. It reads the events of its own run now, and a test counts them.
- Three runs failed on a full disk, and the alert about failed jobs stayed silent. Prometheus counts from the first
  number it sees, so the first failure was never counted as one. The API now shows 0 for every kind of job from the
  start, and the alert comes with the third failure.
- The check of the bridge failed twice: the bridge was still busy with rounds from before, first those of the load, then
  those of the check of the worker. It had lost nothing. The drill now waits until it has caught up.

## How to repeat it

```bash
make images
make drill OUT=docs/ops/server_drill.json     # about 20 minutes; keep the computer quiet, and a laptop plugged in
python scripts/drill_page.py                  # writes this page again from that record
make drill ONLY=database,alerts               # single checks
make endurance OUT=docs/ops/endurance.json    # memory over time: 45 minutes; the computer can be used meanwhile
```

Each starts a server of its own (compose project `delora-drill`, ports 18080 and 18443), with new secrets and a small disk,
and removes it at the end; so only one of them at a time. Another server on the same computer is not touched. How to run only the load against a
server of yours is written at the top of `deploy/k6/load.js`; it starts quick runs there.

## Not measured

A server of its own; more than {busiest["readers"]} readers; days without a break (the longest run took {long["minutes"]} minutes); nodes that send their updates while others
read; real training beside the load.

## Changelog

{history}"""


def main() -> int:
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    if not record.get("load") or not record.get("checks"):
        print("the record is of a part only; the page needs a complete drill", file=sys.stderr)
        return 1
    day = record["day"]
    version, history = "1.0.0", f"- 1.0.0 ({day}): first version (P6-08).\n"
    if PAGE.exists():
        head, _, older = PAGE.read_text(encoding="utf-8").partition("## Changelog\n\n")
        major, minor, _ = head.split("version: ", 1)[1].split("\n", 1)[0].split(".")
        version = f"{major}.{int(minor) + 1}.0"
        history = f"- {version} ({day}): measured again.\n{older}"
    PAGE.write_text(page(record, version, history), encoding="utf-8")
    print(f"{PAGE.relative_to(REPO)} {version}")
    return 0


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    raise SystemExit(main())
