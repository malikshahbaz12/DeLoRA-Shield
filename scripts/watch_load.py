"""How live the console stays while many people watch one run (docs/ui/PERFORMANCE.md).

    python scripts/watch_load.py --pages 10 --rounds 10 --every 2

Starts an API of its own over a temporary runs folder, opens PAGES pages on one run and finishes a
round of 20 synthetic clients every EVERY seconds. A page asks for what the console's Overview asks
for, by the rules of delora-dashboard/src/api/events.ts: what an event changed at once, then at most
every 250 ms; a request under way is never interrupted, its question is asked once more after the
answer; six connections at most, as in a browser. The project's runs/ is neither read nor written.

Reported: how long an answer takes, and how long after a round's result was written its verdicts are
on a page. Pages and API share this machine, so a room of real computers does no worse.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import httpx
import websockets

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "delora-api" / "tests"))
import synth  # noqa: E402  (the API tests' round builder: real layout, real firewall)

RUN = "watched"
CLIENTS = 20
WINDOW_S = 0.25
CONNECTIONS = 6
PROCESSES = 4
OPENING_S, CLOSING_S = 6.0, 8.0


class Page:
    """One open Overview page, following the newest round of RUN."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.round: str | None = None
        self.answers_ms: list[float] = []
        self.errors = 0
        self.seen: dict[str, float] = {}
        self._under_way: set[str] = set()
        self._again: set[str] = set()
        self._windows: dict[str, bool] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def ask(self, path: str) -> None:
        if path in self._under_way:
            self._again.add(path)
            return
        self._under_way.add(path)
        task = asyncio.create_task(self._get(path))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _get(self, path: str) -> None:
        sent = time.time()
        try:
            answer = await self.client.get(f"/api/v1/{path}")
            now = time.time()
            self.answers_ms.append((now - sent) * 1000)
            if answer.status_code == 200:
                self._show(path, answer.json(), now)
            else:
                self.errors += 1
        except httpx.HTTPError:
            self.errors += 1
        self._under_way.discard(path)
        if path in self._again:
            self._again.discard(path)
            self.ask(path)

    def _show(self, path: str, data: Any, now: float) -> None:
        if path == f"experiments/{RUN}/rounds":
            finished = [r["round_id"] for r in data["items"] if r["result_available"]]
            if finished and finished[-1] != self.round:
                self.round = finished[-1]
                for of_round in self._of_round():
                    self.ask(of_round)
        elif path.endswith("/clients") and data["items"]:
            self.seen.setdefault(path.split("/")[3], now)

    def _of_round(self) -> list[str]:
        base = f"experiments/{RUN}/rounds/{self.round}"
        return [base, f"{base}/clients"] if self.round else []

    def touch(self, path: str) -> None:
        if path in self._windows:
            self._windows[path] = True
            return
        self._windows[path] = False
        self.ask(path)
        asyncio.get_running_loop().call_later(WINDOW_S, self._window_over, path)

    def _window_over(self, path: str) -> None:
        if self._windows.pop(path):
            self.touch(path)

    def event(self, event: dict[str, Any]) -> None:
        kind, ours = event["type"], event["experiment"] == RUN
        changed: list[str] = []
        if kind == "round.started":
            changed = ["experiments", *([f"experiments/{RUN}/rounds"] if ours else [])]
        elif kind in ("stage1.completed", "round.completed"):
            of_run = [f"experiments/{RUN}/rounds", *self._of_round()] if ours else []
            changed = ["experiments", "results", *of_run]
        elif kind == "round.aggregated" and ours and event["round"] == self.round:
            changed = self._of_round()[:1]
        for path in changed:
            self.touch(path)


async def _watch(port: int, until: float) -> Page:
    limits = httpx.Limits(max_connections=CONNECTIONS)
    url = f"http://127.0.0.1:{port}"
    async with httpx.AsyncClient(base_url=url, timeout=60, limits=limits) as client:
        page = Page(client)
        for path in ("experiments", f"experiments/{RUN}/rounds", "results", "system"):
            page.ask(path)
        async with websockets.connect(f"ws://127.0.0.1:{port}/api/v1/ws/events") as socket_:
            while (left := until - time.time()) > 0:
                try:
                    page.event(json.loads(await asyncio.wait_for(socket_.recv(), left)))
                except TimeoutError:
                    break
    return page


def _watch_together(pages: int, port: int, until: float) -> list[tuple[list[float], int, Any]]:
    async def all_pages() -> list[Page]:
        return await asyncio.gather(*(_watch(port, until) for _ in range(pages)))

    return [(p.answers_ms, p.errors, p.seen) for p in asyncio.run(all_pages())]


def _build(runs: Path, finished: int) -> None:
    """RUN with its first round, beside ``finished`` other runs of three rounds each."""
    first = synth.write_round(runs / RUN, "round-000", seed=0, simulated=True, n=CLIENTS)
    for i in range(finished):
        for r in range(3):
            to = runs / f"finished-{i:03d}" / f"round-{r:03d}"
            to.mkdir(parents=True)
            for name in ("manifest.json", "round_result.json"):
                text = (first / name).read_text().replace("round-000", to.name)
                (to / name).write_text(text)


def _start_api(runs: Path, port: int) -> subprocess.Popen[bytes]:
    env = {
        **os.environ,
        "DELORA_API_RUNS_DIR": str(runs),
        "DELORA_API_PORT": str(port),
        "DATABASE_URL": f"sqlite:///{runs.parent / 'watch.db'}",
        "DELORA_LAB_ENABLED": "0",
    }
    with (runs.parent / "api.log").open("wb") as log:
        api = subprocess.Popen(
            [sys.executable, "-m", "delora_api"], cwd=REPO, env=env, stdout=log, stderr=log
        )
    for _ in range(300):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/api/v1/health").status_code == 200:
                return api
        except httpx.HTTPError:
            time.sleep(0.1)
    api.kill()
    raise SystemExit(f"the API did not start:\n{(runs.parent / 'api.log').read_text()[-2000:]}")


def _percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[round(p / 100 * (len(ordered) - 1))]


def _line(what: str, ms: list[float]) -> str:
    middle, p95 = statistics.median(ms), _percentile(ms, 95)
    return f"{what}: median {middle:.0f} ms, 95% within {p95:.0f} ms, slowest {max(ms):.0f} ms"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--every", type=float, default=2.0, help="seconds between two rounds")
    parser.add_argument(
        "--runs", type=int, default=200, help="finished runs beside the watched one"
    )
    args = parser.parse_args()
    logging.disable(logging.WARNING)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    folder = Path(tempfile.mkdtemp(prefix="delora-watch-"))
    runs = folder / "runs"
    try:
        _build(runs, args.runs)
        api = _start_api(runs, port)
        try:
            with ProcessPoolExecutor(PROCESSES) as pool:
                until = time.time() + OPENING_S + args.rounds * args.every + CLOSING_S
                share = [len(range(i, args.pages, PROCESSES)) for i in range(PROCESSES)]
                groups = [pool.submit(_watch_together, n, port, until) for n in share if n]
                time.sleep(OPENING_S)
                written: dict[str, float] = {}
                for i in range(1, args.rounds + 1):
                    begun = time.time()
                    done = synth.write_round(
                        runs / RUN, f"round-{i:03d}", seed=i, simulated=True, n=CLIENTS
                    )
                    written[done.name] = (done / "round_result.json").stat().st_mtime
                    time.sleep(max(0.0, args.every - (time.time() - begun)))
                pages = [page for group in groups for page in group.result()]
        finally:
            api.terminate()
            api.wait(60)
    finally:
        shutil.rmtree(folder, ignore_errors=True)

    answers = [ms for page, _, _ in pages for ms in page]
    shown = [(seen[r] - at) * 1000 for r, at in written.items() for *_, seen in pages if r in seen]
    missed = len(pages) * len(written) - len(shown)
    print(
        f"{args.pages} pages, {args.rounds} rounds of {CLIENTS} clients, one every {args.every:g} s"
    )
    print(f"{len(answers)} answers, {sum(errors for _, errors, _ in pages)} errors")
    print(_line("an answer", answers))
    print(_line("verdicts on a page after the round was written", shown))
    print(f"rounds a page never showed: {missed} of {len(pages) * len(written)}")
    if missed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
