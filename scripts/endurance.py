"""Does the memory of a server level off (F37)? Light use for a long time, and a look every minute.

    make images
    .venv/bin/python scripts/endurance.py [--minutes 45] [--out docs/ops/endurance.json]

It starts a server of its own as scripts/server_drill.py does (compose project "delora-drill", ports 18080
and 18443), with the memory limits of deploy/compose.yml, and removes it at the end. Another server on this
computer is not touched. Meanwhile two people read whatever the API can answer, three pages keep their live
connection and open it again from time to time, and a quick run starts every 45 seconds.

It ends with 1 when the API or the worker needs over 10% more in the last third of the time than in the
second, when an answer was wrong, or when a container was started again. The first third does not count: a
program is largest while it loads its libraries. The local chain is only written down: it keeps every round in
memory, so it has to grow.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import httpx
from server_drill import PROJECT, REPO, DrillError, Server, computer, live_socket, say, wait

#: How much more than in the second third the last one may need.
MORE = 1.10
WATCHED = ("api", "worker")
UNITS = {"KiB": 1 / 1024, "MiB": 1.0, "GiB": 1024.0}


def megabytes(said: str) -> int:
    """The first size in what ``docker stats`` says, such as "221.9MiB / 3GiB"."""
    m = re.match(r"([\d.]+)([KMG]iB)", said)
    if m is None:
        raise ValueError(f"not a size: {said!r}")
    return max(1, round(float(m[1]) * UNITS[m[2]]))


def thirds(values: Sequence[int]) -> tuple[int, int, int]:
    """The highest figure of each third of the time."""
    n = len(values) // 3
    if n < 1:
        raise ValueError("at least three figures are needed")
    return max(values[:n]), max(values[n : 2 * n]), max(values[2 * n :])


def levels_off(values: Sequence[int]) -> bool:
    _, second, last = thirds(values)
    return last <= MORE * second


class Endured(Server):
    """The server of the drill, without its small disk: files in memory would be counted as memory."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        (folder / "override.yml").write_text(
            "services:\n  chain:\n    ports: !reset []\n", encoding="utf-8"
        )

    def memory(self) -> dict[str, int]:
        """What each container of this server uses now, in MB."""
        out = subprocess.run(
            ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        lines = [json.loads(line) for line in out.splitlines()]
        return {
            x["Name"].removeprefix(f"{PROJECT}-").removesuffix("-1"): megabytes(x["MemUsage"])
            for x in lines
            if x["Name"].startswith(f"{PROJECT}-")
        }

    def limit(self, service: str) -> int:
        return round(self.container(service)["HostConfig"]["Memory"] / 2**20)


def addresses(s: Server) -> list[str]:
    """Every GET of the API that this server can answer now, with ids of its first runs."""
    run = s.quick_run()["experiment_id"]
    scenario = s.post(
        "/studio/presets/sybil-40/instantiate", {"name": "endurance", "mode": "synthetic"}
    )["id"]
    session = s.post("/studio/sessions", {"scenario_id": scenario})["id"]
    s.post(f"/studio/sessions/{session}/step")
    wait("the first round", lambda: s.get(f"/studio/sessions/{session}")["current_round"] >= 1, 60)
    round_id = s.get(f"/experiments/{run}/rounds")["items"][0]["round_id"]
    known = {
        "experiment_id": run,
        "run_id": run,
        "round_id": round_id,
        "client_id": s.get(f"/experiments/{run}/rounds/{round_id}/clients")["items"][0][
            "client_id"
        ],
        "scenario_id": scenario,
        "session_id": session,
        "node_id": s.get(f"/studio/scenarios/{scenario}/nodes")["items"][0]["node_id"],
        "version": s.get("/policies")["items"][0]["version"],
    }
    paths = json.loads((REPO / "delora-api" / "openapi.json").read_text("utf-8"))["paths"]
    found = []
    for path, operations in paths.items():
        names = re.findall(r"\{(\w+)\}", path)
        if "get" not in operations or not path.startswith("/api/v1/") or set(names) - set(known):
            continue
        address = path.removeprefix("/api/v1").format(**known)
        if s.http.get(address).status_code < 400:
            found.append(address)
    return found


def endure(s: Endured, minutes: float) -> dict[str, Any]:
    paths = addresses(s)
    say(f"{len(paths)} addresses to read")
    seen: Counter[str] = Counter()
    over = threading.Event()

    def reader() -> None:
        while not over.wait(random.uniform(0.1, 0.5)):
            try:
                good = s.http.get(random.choice(paths)).status_code < 400
            except httpx.HTTPError:
                good = False
            seen["right" if good else "wrong"] += 1

    def page() -> None:
        while not over.is_set():
            try:
                with live_socket(s) as sock:
                    sock.settimeout(1)
                    end = time.monotonic() + random.uniform(5, 40)
                    while time.monotonic() < end and not over.is_set():
                        try:
                            if not sock.recv(65536):
                                seen["lost"] += 1
                                break
                        except TimeoutError:
                            pass
                seen["opened"] += 1
            except (DrillError, OSError):
                seen["lost"] += 1
                over.wait(1)

    def runner() -> None:
        while not over.is_set():
            try:
                seen["runs"] += s.quick_run()["status"] == "succeeded"
            except (DrillError, httpx.HTTPError):
                seen["wrong"] += 1
            over.wait(45)

    jobs = [threading.Thread(target=f, daemon=True) for f in (reader, reader, page, page, page)]
    jobs.append(threading.Thread(target=runner, daemon=True))
    for job in jobs:
        job.start()
    samples: list[dict[str, int]] = []
    began = time.monotonic()
    while time.monotonic() - began < minutes * 60:
        over.wait(max(0.0, began + (len(samples) + 1) * 60 - time.monotonic()))
        samples.append(s.memory())
        say(f"minute {len(samples)}: " + ", ".join(f"{k} {v}" for k, v in samples[-1].items()))
    over.set()
    for job in jobs:
        job.join(90)
    containers = {
        name: {
            "highest_mb_of_each_third": thirds([x[name] for x in samples]),
            "limit_mb": s.limit(name),
            "levels_off": levels_off([x[name] for x in samples]),
            "started_again": s.container(name)["RestartCount"],
        }
        for name in sorted(samples[0])
    }
    return {
        "minutes": round(minutes),
        "addresses": len(paths),
        "right_answers": seen["right"],
        "wrong_answers": seen["wrong"],
        "live_connections": seen["opened"],
        "live_connections_lost": seen["lost"],
        "quick_runs": seen["runs"],
        "containers": containers,
        "memory_mb_every_minute": samples,
    }


def as_it_should(found: dict[str, Any]) -> bool:
    containers = found["containers"]
    steady = all(containers[name]["levels_off"] for name in WATCHED)
    started_again = any(x["started_again"] for x in containers.values())
    lost = found["wrong_answers"] or found["live_connections_lost"]
    return steady and not started_again and not lost


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--minutes", type=int, default=45, help="at least 3 (default: 45)")
    ap.add_argument("--out", type=Path, help="write the record as JSON")
    args = ap.parse_args()
    if args.minutes < 3:
        ap.error("three minutes are the least: the last third is compared with the second")
    record: dict[str, Any] = {
        "made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "day": time.strftime("%Y-%m-%d"),
        "computer": computer(),
    }
    with tempfile.TemporaryDirectory(prefix="delora-endurance-") as folder:
        server = Endured(Path(folder))
        try:
            say("starting a server")
            server.start()
            record |= endure(server, args.minutes)
        finally:
            server.remove()
            say("removed")
    if args.out:
        args.out.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    good = as_it_should(record)
    shown = {k: v for k, v in record.items() if k not in ("memory_mb_every_minute", "computer")}
    print(json.dumps(shown, indent=2))
    print("memory levels off, no wrong answer" if good else "NOT as it should be")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
