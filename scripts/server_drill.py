"""What a server stands (P6-08): many people at once, then eight things that go wrong on purpose.

    make images
    .venv/bin/python scripts/server_drill.py [--only load,database] [--readers 50] [--out drill.json]

It starts a server of its own: the server set-up of INSTALL.md with the local chain and the bridge, as
compose project "delora-drill", on the ports 18080 and 18443, with new secrets and a small disk for the
runs. Another server on this computer is not touched, and everything it made is removed at the end.

Each check says first what should happen. What was seen goes to standard output as a Markdown table and,
with --out, to a JSON file. The figures are in docs/ops/PERFORMANCE.md. Needs Docker; k6 runs in a container.
"""

from __future__ import annotations

import argparse
import base64
import collections
import json
import os
import platform
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

REPO = Path(__file__).resolve().parents[1]
PROJECT = "delora-drill"
K6 = "grafana/k6:2.4.0@sha256:d41bb79cd8de5a7ad619b53570e3712633e8bff0937010a5c6c57a4747e7a276"
HTTP_PORT, HTTPS_PORT = 18080, 18443
BASE = f"https://localhost:{HTTPS_PORT}"
DISK_MB = 160
RULES = REPO / "deploy" / "observability"
#: The runs get a disk of their own that can be filled; the chain's port stays closed, because another
#: chain may use it. Prometheus starts only for the check of the alerts.
OVERRIDE = f"""\
services:
  chain:
    ports: !reset []
  prometheus:
    volumes:
      - FOLDER/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - FOLDER/alerts.yml:/etc/prometheus/alerts.yml:ro
volumes:
  runs:
    driver: local
    driver_opts:
      type: tmpfs
      device: tmpfs
      o: size={DISK_MB}m,uid=10001,gid=0,mode=0775
"""
#: Ends the program itself, not its container: as after a crash, Docker has to start it again.
KILL = """
import os, signal, sys
for pid in filter(str.isdigit, os.listdir("/proc")):
    try:
        words = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\\0")
        parent = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1]
    except OSError:
        continue
    if parent == "1" and sys.argv[1].encode() in words:
        os.kill(int(pid), signal.SIGKILL)
        print(pid)
"""
FILL = """
import os, shutil, sys
fs = shutil.disk_usage("runs")
left = int(float(sys.argv[1]) * fs.total)
with open("runs/_drill_filler", "ab", buffering=0) as f:
    try:
        for _ in range(max(0, fs.free - left) // 65536):
            f.write(b"0" * 65536)
        while left == 0:
            f.write(b"0" * 512)
    except OSError as exc:
        print(exc)
"""
METRICS = """
import os, urllib.request as u
ask = u.Request("http://127.0.0.1:8000/metrics", headers={"Authorization": "Bearer " + os.environ["DELORA_METRICS_TOKEN"]})
print(u.urlopen(ask, timeout=10).read().decode())
"""


class DrillError(Exception):
    """Something was not as expected; the text says what was seen."""


def say(text: str) -> None:
    print(f"[{time.monotonic() - START:5.0f} s] {text}", file=sys.stderr, flush=True)


def wait(what: str, ready: Callable[[], Any], timeout: float, every: float = 0.2) -> float:
    """Seconds until ``ready()`` is true. A refused or broken connection means: not yet."""
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            if ready():
                return time.monotonic() - start
        except (httpx.HTTPError, KeyError, ValueError):
            pass
        time.sleep(every)
    raise DrillError(f"{what}: not within {timeout:.0f} s")


class Server:
    """A server in a compose project of its own, and one Admin signed in to it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        env = folder / ".env"
        shutil.copy(REPO / "deploy" / "new-env.sh", folder)
        subprocess.run(
            ["sh", "new-env.sh", "localhost", "internal"],
            cwd=folder,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        text = env.read_text().replace("REQUIRE_SECOND_FACTOR=admin", "REQUIRE_SECOND_FACTOR=none")
        env.write_text(
            text + f"DELORA_HTTP_PORT={HTTP_PORT}\nDELORA_HTTPS_PORT={HTTPS_PORT}\n"
            "DELORA_CHAIN_FILE=/srv/delora/chain/31337.json\nDELORA_BRIDGE_FAST_FORWARD_HOLD_S=3\n"
        )
        (folder / "override.yml").write_text(OVERRIDE.replace("FOLDER", str(folder)))
        # the real rules, without the minutes that a fault has to last: alerts_test.yml has those
        rules = re.sub(r"(?m)^(\s+for:) \w+$", r"\1 4s", (RULES / "alerts.yml").read_text())
        (folder / "alerts.yml").write_text(rules)
        scrape = (RULES / "prometheus.yml").read_text().replace("15s", "2s")
        (folder / "prometheus.yml").write_text(scrape)
        self.user, self.password = "drill", secrets.token_urlsafe(18)
        self.http: httpx.Client

    def compose(self, *args: str, input: str | None = None, check: bool = True) -> str:
        done = subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                PROJECT,
                "--env-file",
                str(self.folder / ".env"),
                "-f",
                "deploy/compose.yml",
                "-f",
                str(self.folder / "override.yml"),
                "--profile",
                "server",
                "--profile",
                "chain",
                "--profile",
                "server-chain",
                *args,
            ],
            cwd=REPO,
            input=input,
            capture_output=True,
            text=True,
            check=False,
        )
        if check and done.returncode:
            raise DrillError(f"docker compose {args[0]}: {(done.stderr or done.stdout)[-400:]}")
        return done.stdout

    def run_python(self, service: str, code: str, *args: str) -> str:
        return self.compose("exec", "-T", service, "python", "-c", code, *args)

    def container(self, service: str) -> dict[str, Any]:
        out = subprocess.run(
            ["docker", "inspect", f"{PROJECT}-{service}-1"],
            capture_output=True,
            text=True,
            check=True,
        )
        found: dict[str, Any] = json.loads(out.stdout)[0]
        return found

    def start(self) -> None:
        self.compose("up", "--build", "--detach", "--wait")  # what is measured is the code here
        self.compose(
            "exec",
            "-T",
            "api",
            "delora-admin",
            "create-user",
            "--username",
            self.user,
            "--role",
            "admin",
            "--password-stdin",
            input=self.password + "\n",
        )
        self.compose(
            "cp", "web:/data/caddy/pki/authorities/local/root.crt", str(self.folder / "root.crt")
        )
        self.trust = ssl.create_default_context(cafile=str(self.folder / "root.crt"))
        self.http = httpx.Client(
            base_url=BASE + "/api/v1", verify=self.trust, timeout=15, headers={"Origin": BASE}
        )
        answer = self.http.post(
            "/auth/login", json={"username": self.user, "password": self.password}
        )
        answer.raise_for_status()
        self.http.headers["X-CSRF-Token"] = answer.json()["csrf_token"]

    def remove(self) -> None:
        self.compose("--profile", "observability", "down", "--volumes", check=False)

    def get(self, path: str) -> Any:
        return self.http.get(path).raise_for_status().json()

    def post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        return self.http.post(path, json=body or {}).raise_for_status().json()

    def quick_run(self, timeout: float = 60) -> dict[str, Any]:
        """Queue a fast preview and wait for its end; the finished job."""
        body = {
            "mode": "synthetic",
            "n_clients": 20,
            "attacker_ratio": 0.4,
            "dirichlet_alpha": 0.5,
            "attack": "backdoor",
            "rounds": 2,
            "seed": 1,
        }
        job = self.post("/lab/jobs", body)
        ended = {"succeeded", "failed", "cancelled", "interrupted"}
        wait(
            "the quick run", lambda: self.get(f"/lab/jobs/{job['id']}")["status"] in ended, timeout
        )
        done: dict[str, Any] = self.get(f"/lab/jobs/{job['id']}")
        return done

    def sql(self, text: str) -> str:
        """What the database answers; for what nobody should be able to do."""
        db = ("psql", "-qAt", "-U", "delora", "-d", "delora", "-c")
        return self.compose("exec", "-T", "db", *db, text).strip()

    def alerts(self) -> set[str]:
        """The alerts that fire now."""
        ask = ("wget", "-qO-", "http://127.0.0.1:9090/api/v1/alerts")
        done = subprocess.run(
            ["docker", "exec", f"{PROJECT}-prometheus-1", *ask],
            capture_output=True,
            text=True,
            check=False,
        )
        found = json.loads(done.stdout)["data"]["alerts"]
        return {a["labels"]["alertname"] for a in found if a["state"] == "firing"}


@dataclass
class Check:
    name: str
    done: str
    expected: str
    run: Callable[[Server], str]
    seen: str = ""
    ok: bool = False
    figures: dict[str, Any] = field(default_factory=dict)


CHECKS: list[Check] = []


def check(name: str, done: str, expected: str) -> Callable[[Callable[[Server], str]], None]:
    def add(run: Callable[[Server], str]) -> None:
        CHECKS.append(Check(name, done, expected, run))

    return add


@check(
    "worker",
    "The worker's program is killed in the middle of a Studio session of 20 rounds.",
    "Docker starts it again. The session stops at its last finished round within about 30 s, keeps no half round, and Resume runs only what is missing.",
)
def worker_killed(s: Server) -> str:
    scenario = s.post(
        "/studio/presets/sybil-40/instantiate", {"name": "drill", "mode": "synthetic"}
    )
    s.http.patch(f"/studio/scenarios/{scenario['id']}", json={"rounds": 20}).raise_for_status()
    session = s.post("/studio/sessions", {"scenario_id": scenario["id"]})["id"]

    def now() -> dict[str, Any]:
        found: dict[str, Any] = s.get(f"/studio/sessions/{session}")
        return found

    s.post(f"/studio/sessions/{session}/resume")
    wait("the third round", lambda: now()["current_round"] >= 3, 60, 0.05)
    if not s.run_python("worker", KILL, "delora_worker").strip():
        raise DrillError("the worker's program was not found")
    stopped = wait("the session stops", lambda: now()["status"] not in ("running", "queued"), 90)
    at = now()
    fresh = wait(
        "a worker is back", lambda: any(w["online"] for w in s.get("/admin/system")["workers"]), 60
    )
    s.post(f"/studio/sessions/{session}/resume")
    wait("the rest of the rounds", lambda: now()["status"] == "finished", 90)
    rounds = [r["round_index"] for r in s.get(f"/studio/sessions/{session}/rounds")["items"]]
    if sorted(rounds) != list(range(20)):
        raise DrillError(f"rounds after Resume: {rounds}")
    if s.container("worker")["RestartCount"] != 1:
        raise DrillError("Docker did not start the worker again")
    return (
        f"{at['status']} after {stopped:.0f} s with {at['current_round']} of 20 rounds; a worker was there again {fresh:.0f} s later; "
        "after Resume each of the 20 rounds is there once"
    )


@check(
    "database",
    "The database is stopped for 8 s while somebody reads twenty times a second, then started again.",
    "While it is away the API answers with an error at once and does not end. When it is back, answers come again without a restart, and nothing is lost.",
)
def database_restarted(s: Server) -> str:
    before = s.get("/experiments")["items"]
    began = s.container("api")["State"]["StartedAt"]
    seen: list[tuple[float, int, float]] = []
    over = threading.Event()

    def read() -> None:
        with httpx.Client(
            base_url=BASE + "/api/v1", verify=s.trust, timeout=30, cookies=s.http.cookies
        ) as reader:
            while not over.is_set():
                start = time.monotonic()
                try:
                    status = reader.get("/experiments").status_code
                except httpx.HTTPError:
                    status = 0
                seen.append((start, status, time.monotonic() - start))
                time.sleep(0.05)

    thread = threading.Thread(target=read)
    thread.start()
    time.sleep(1)
    away = time.monotonic()
    s.compose("stop", "db")
    time.sleep(8)
    ready = s.http.get("/readyz")
    back = time.monotonic()
    s.compose("start", "db")
    wait("answers again", lambda: s.http.get("/experiments").status_code == 200, 60)
    again = time.monotonic()
    time.sleep(1)
    over.set()
    thread.join()
    during = collections.Counter(status for start, status, _ in seen if away + 1 < start < back)
    slowest = max(took for start, _, took in seen if start > away)
    late = [status for start, status, _ in seen if start > again and status != 200]
    if s.container("api")["State"]["StartedAt"] != began:
        raise DrillError("the API was restarted")
    if s.get("/experiments")["items"] != before:
        raise DrillError("the list of runs changed")
    if 200 in during or late or ready.status_code != 503:
        raise DrillError(
            f"answers while it was away: {dict(during)}; readyz {ready.status_code}; errors afterwards: {len(late)}"
        )
    job = s.quick_run()
    if job["status"] != "succeeded":
        raise DrillError(f"a quick run afterwards: {job['status']}")
    codes = ", ".join(f"{n} times {code or 'no answer'}" for code, n in during.most_common())
    return (
        f"answers while it was away: {codes}, the slowest after {slowest:.1f} s; `/readyz` 503, `{ready.json()['checks']['database']['detail']}`; "
        f"answers again {again - back:.1f} s after the start; the API was not restarted, all runs are there, a quick run works"
    )


@check(
    "bridge",
    "The bridge is killed after the first commitments of a round, and started 5 s later; three generated rounds with four attackers.",
    "It goes on where the chain is. Every step is on the chain once, all three rounds are settled, and the third ends in a slash of the four attackers.",
)
def bridge_killed(s: Server) -> str:
    def rounds() -> list[dict[str, Any]]:
        """The rehearsal's own rounds: those of the Studio sessions go to the chain as well."""
        found = s.get("/chain/rounds?limit=200")["items"]
        return [r for r in found if r["run_id"].startswith("lab--rehearsal-")]

    catch_up(s)  # it settles the oldest first, and the check of the worker left it 20 rounds
    s.compose("exec", "-T", "bridge", "python", "-m", "delora_bridge", "rehearse", "--rounds", "3")
    wait("the first commitments", lambda: any(r["committed"] > 0 for r in rounds()), 90, 0.05)
    s.compose("kill", "bridge")
    at = next(r for r in rounds() if r["committed"])
    time.sleep(5)
    s.compose("start", "bridge")
    took = wait(
        "all rounds are settled",
        lambda: len(rounds()) == 3 and all(r["status"] == "settled" for r in rounds()),
        240,
        1,
    )
    outcomes = [r["outcome"] for r in reversed(rounds())]
    for r in rounds():
        detail = s.get(f"/chain/rounds/{r['run_id']}/{r['round_id']}")
        twice = [
            k
            for k, n in collections.Counter(
                (e["name"], e["client_id"], json.dumps(e["args"], sort_keys=True))
                for e in detail["events"]
            ).items()
            if n > 1
        ]
        if twice or r["committed"] > r["clients"]:
            raise DrillError(
                f"{r['round_id']}: twice on the chain: {twice}, {r['committed']} commitments of {r['clients']}"
            )
    slashed = sum(r["slashed"] for r in rounds())
    if outcomes != ["clean", "clean", "slashed"] or slashed != 4:
        raise DrillError(f"outcomes {outcomes}, {slashed} slashed")
    return (
        f"killed with {at['committed']} of {at['clients']} commitments on the chain; {took:.0f} s after its start all three rounds were settled "
        f"({', '.join(outcomes)}); 4 clients slashed; no event twice"
    )


@check(
    "alerts",
    "Prometheus watches the server with the project's rules; only the minutes that a fault has to last are cut to 4 s. Then the faults: "
    "the worker stops while eleven sessions wait; three runs fail on a full disk; the database stops; the API stops; the chain stops; "
    "the bridge is killed with a round open; the hash of a sealed verdict table is changed in the database.",
    "The healthy server raises no alert. Each fault raises its own alerts and no other, and they go out when it is repaired; only the one about failed jobs stays for its hour.",
)
def every_alert(s: Server) -> str:
    took: dict[str, float] = {}
    stay: set[str] = set()

    def become(*names: str, meanwhile: Callable[[], Any] = lambda: None) -> None:
        """Wait until exactly these alerts fire, beside those that stay."""
        start, now = time.monotonic(), set[str]()

        def look() -> bool:
            meanwhile()
            now.clear()
            now.update(s.alerts() - stay)
            for name in now & set(names):
                took.setdefault(name, time.monotonic() - start)
            return now == set(names)

        try:
            wait("", look, 150, 0.5)
        except DrillError:
            wanted = ", ".join(names) or "none"
            raise DrillError(f"alerts wanted: {wanted}; fired: {sorted(now)}") from None

    def read(times: int) -> None:
        for _ in range(times):
            s.http.get("/experiments")

    def sealed_and_open() -> dict[str, Any] | None:
        for r in s.get("/chain/rounds?limit=50")["items"]:
            path = f"/chain/rounds/{r['run_id']}/{r['round_id']}"
            if r["status"] == "open" and s.get(path)["evidence"]["sealed_hash"]:
                return {"path": path, **r}
        return None

    s.compose("up", "--detach", "--wait", "prometheus")
    try:
        time.sleep(20)
        become()

        s.compose("stop", "worker")
        preset = {"name": "alerts", "mode": "synthetic"}
        scenario = s.post("/studio/presets/sybil-40/instantiate", preset)["id"]
        waiting = [s.post("/studio/sessions", {"scenario_id": scenario})["id"] for _ in range(11)]
        for one in waiting:
            s.post(f"/studio/sessions/{one}/resume")
        become("DeloraNoWorker", "DeloraQueueBacklog")
        for one in waiting:
            s.post(f"/studio/sessions/{one}/stop")
        s.compose("start", "worker")
        become()

        s.run_python("worker", FILL, "0")
        failed = [s.quick_run()["status"] for _ in range(3)]
        if failed != ["failed"] * 3:
            raise DrillError(f"three runs on a full disk: {failed}")
        become("DeloraDiskNearlyFull", "DeloraJobsFail")
        stay.add("DeloraJobsFail")
        s.run_python("worker", "import os; os.remove('runs/_drill_filler')")
        become()

        s.compose("stop", "db")
        become("DeloraDatabaseDown", "DeloraErrorRate", meanwhile=lambda: read(5))
        s.compose("start", "db")
        become(meanwhile=lambda: read(100))

        s.compose("stop", "api")
        become("DeloraApiDown")
        s.compose("start", "api")
        become()

        s.compose("stop", "chain")
        become("DeloraChainDown")
        s.compose("start", "chain")
        become()

        s.quick_run()
        found: dict[str, Any] = {}
        wait("a sealed round", lambda: found.update(sealed_and_open() or {}) or found, 120, 0.05)
        s.compose("kill", "bridge")
        become("DeloraBridgeDown")
        this = f"run_id = '{found['run_id']}' AND round_id = '{found['round_id']}'"
        right = s.sql(f"SELECT table_hash FROM chain_rounds WHERE {this}")
        s.sql(f"UPDATE chain_rounds SET table_hash = '0x' || repeat('ab', 32) WHERE {this}")
        s.compose("start", "bridge")
        become("DeloraBridgeStuck")
        why = s.get(found["path"])["error"]
        s.sql(f"UPDATE chain_rounds SET table_hash = '{right}' WHERE {this}")
        again = ("python", "-m", "delora_bridge", "retry", "--run", found["run_id"])
        s.compose("exec", "-T", "bridge", *again)
        become()
        wait("it is settled", lambda: s.get(found["path"])["status"] == "settled", 120)
    finally:
        s.compose("start", "db", "api", "worker", "chain", "bridge", check=False)
        s.compose("rm", "--stop", "--force", "prometheus", check=False)
    if missing := set(re.findall(r"- alert: (\w+)", (RULES / "alerts.yml").read_text())) - set(
        took
    ):
        raise DrillError(f"no fault for {sorted(missing)}")
    times = ", ".join(f"{name.removeprefix('Delora')} after {t:.0f} s" for name, t in took.items())
    return (
        f"none on the healthy server; then {times}; each went out after the repair. "
        f"The bridge stopped the changed round with “{why}”, and settled it once the right hash was back"
    )


@check(
    "disk",
    f"The disk with the runs ({DISK_MB} MB here) is filled to 93% and then to the last byte; then the space is freed.",
    "From 90% on, the figure behind the alert DeloraDiskNearlyFull is below its limit of 10%. On a full disk a new run fails and says why, and reading goes on. With space again, a new run works without a restart.",
)
def disk_full(s: Server) -> str:
    def free() -> float:
        lines = dict(
            line.rsplit(" ", 1)
            for line in s.run_python("api", METRICS).splitlines()
            if line.startswith("delora_runs_disk")
        )
        return float(lines["delora_runs_disk_free_bytes"]) / float(
            lines["delora_runs_disk_size_bytes"]
        )

    s.run_python("worker", FILL, "0.07")
    nearly = free()
    s.run_python("worker", FILL, "0")
    job = s.quick_run()
    reading = s.http.get("/experiments").status_code
    s.run_python("worker", "import os; os.remove('runs/_drill_filler')")
    after = s.quick_run()
    if (
        nearly >= 0.10
        or job["status"] != "failed"
        or reading != 200
        or after["status"] != "succeeded"
    ):
        raise DrillError(
            f"{nearly:.1%} free at first; a run on the full disk: {job['status']}; reading: {reading}; a run afterwards: {after['status']}"
        )
    return f"{nearly:.1%} free in the figure; on the full disk the run failed with “{(job['error'] or '').strip()[:160]}”; reading answered 200; after freeing the space a run succeeded"


def frame(first: int, payload: bytes, *, masked: bool = True, length: bytes | None = None) -> bytes:
    """One WebSocket frame, as wrong as the caller wants it (RFC 6455, section 5.2)."""
    head = bytes([first]) + (length or bytes([(0x80 if masked else 0) | len(payload)]))
    if not masked:
        return head + payload
    mask = secrets.token_bytes(4)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


@contextmanager
def live_socket(s: Server) -> Iterator[ssl.SSLSocket]:
    """The console's live connection, down to its bytes."""
    cookie = "; ".join(f"{c.name}={c.value}" for c in s.http.cookies.jar)
    with s.trust.wrap_socket(
        socket.create_connection(("localhost", HTTPS_PORT), 10), server_hostname="localhost"
    ) as sock:
        sock.sendall(
            (
                f"GET /api/v1/ws/events HTTP/1.1\r\nHost: localhost:{HTTPS_PORT}\r\nOrigin: {BASE}\r\nCookie: {cookie}\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {base64.b64encode(secrets.token_bytes(16)).decode()}\r\n\r\n"
            ).encode()
        )
        head = b""
        while not head.endswith(b"\r\n\r\n"):
            head += sock.recv(1) or b"\r\n\r\n"
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise DrillError(f"no live connection: {head[:80]!r}")
        yield sock


def next_frame(sock: ssl.SSLSocket) -> tuple[int, bytes]:
    """Opcode and payload of the next frame; opcode -1 when the connection has ended."""

    def take(n: int) -> bytes:
        data = b""
        while len(data) < n:
            data += (more := sock.recv(n - len(data)))
            if not more:
                raise ConnectionError
        return data

    try:
        first, second = take(2)
        size = second & 127
        if size > 125:
            size = int.from_bytes(take(2 if size == 126 else 8), "big")
        return first & 15, take(size)
    except (ConnectionError, ssl.SSLError):
        return -1, b""


@check(
    "frames",
    "Five broken WebSocket frames, each on a connection of its own: unknown kind, not masked, a continuation of nothing, text that is not UTF-8, an announced length of 2^62 bytes.",
    "The server closes that connection with a code of RFC 6455 (1002, 1007 or 1009). Other connections stay open and get the next event.",
)
def broken_frames(s: Server) -> str:
    broken = {
        "unknown kind": frame(0x83, b"x"),
        "not masked": frame(0x81, b"hello", masked=False),
        "continuation of nothing": frame(0x80, b"x"),
        "not UTF-8": frame(0x81, b"\xff\xfe"),
        "2^62 bytes": frame(0x82, b"x", length=b"\xff" + (2**62).to_bytes(8, "big")),
    }
    codes = {}
    with live_socket(s) as other:
        for name, data in broken.items():
            with live_socket(s) as sock:
                sock.settimeout(10)
                sock.sendall(data)
                while True:
                    opcode, payload = next_frame(sock)
                    if opcode in (8, -1):
                        codes[name] = int.from_bytes(payload[:2], "big") if opcode == 8 else 0
                        break
        s.quick_run()
        other.settimeout(10)
        opcode, payload = next_frame(other)
    if opcode != 1 or not json.loads(payload)["type"]:
        raise DrillError("the other connection got no event")
    if not set(codes.values()) <= {1002, 1007, 1009}:
        raise DrillError(f"closing codes: {codes}")
    return (
        ", ".join(f"{name}: {code}" for name, code in codes.items())
        + "; the connection beside them got the events of the next run"
    )


@check(
    "api",
    "The API's program is killed.",
    "Docker starts it again within seconds; whoever was signed in still is.",
)
def api_killed(s: Server) -> str:
    if not s.run_python("api", KILL, "delora_api").strip():
        raise DrillError("the API's program was not found")
    gone = wait("the API is gone", lambda: s.http.get("/healthz").status_code != 200, 20, 0.02)
    back = wait("the API is back", lambda: s.http.get("/experiments").status_code == 200, 120)
    if s.container("api")["RestartCount"] != 1:
        raise DrillError("Docker did not start it again")
    return f"answers again after {gone + back:.1f} s, with the session of before"


@check(
    "sign-in",
    "Fifteen sign-ins with a wrong name from one address, one after the other.",
    "The tenth is the last that is looked at; then 429 with the time to wait. Who is signed in already notices nothing.",
)
def many_sign_ins(s: Server) -> str:
    time.sleep(60)  # the window of the limit; earlier checks have signed in
    with httpx.Client(
        base_url=BASE + "/api/v1", verify=s.trust, timeout=15, headers={"Origin": BASE}
    ) as guess:
        answers = [
            guess.post(
                "/auth/login", json={"username": "nobody", "password": secrets.token_urlsafe(12)}
            )
            for _ in range(15)
        ]
    codes = [a.status_code for a in answers]
    if codes != [401] * 10 + [429] * 5 or s.http.get("/experiments").status_code != 200:
        raise DrillError(f"{codes}")
    return f"10 times 401, then 5 times 429 (Retry-After: {answers[-1].headers.get('retry-after')} s); the open session went on"


def load(s: Server, readers: int, listeners: int, seconds: int) -> dict[str, Any]:
    """deploy/k6/load.js against the server, with a look at what the containers use in the middle."""
    s.quick_run()
    out = s.folder / "k6"
    out.mkdir(exist_ok=True)
    shutil.copy(s.folder / "root.crt", out)
    names = [f"{PROJECT}-{name}-1" for name in ("web", "api", "worker", "db")]
    usage: dict[str, Any] = {}

    def look() -> None:
        time.sleep(seconds / 2)
        done = subprocess.run(
            [
                "docker",
                "stats",
                "--no-stream",
                "--format",
                "{{.Name}} {{.CPUPerc}} {{.MemUsage}}",
                *names,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        for line in done.stdout.splitlines():
            name, cpu, memory = line.split(" ")[:3]
            usage[name.split("-")[-2]] = {"cpu": cpu, "memory": memory}

    watcher = threading.Thread(target=look)
    watcher.start()
    env = {**os.environ, "K6_USER": s.user, "K6_PASSWORD": s.password}
    settings = {
        "BASE": BASE,
        "READERS": readers,
        "LISTENERS": listeners,
        "SECONDS": seconds,
        "OUT": "/out/load.json",
        "SSL_CERT_FILE": "/out/root.crt",
    }
    done = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "host",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "-v",
            f"{REPO / 'deploy' / 'k6'}:/w:ro",
            "-v",
            f"{out}:/out",
            "-e",
            "K6_USER",
            "-e",
            "K6_PASSWORD",
            *(word for name, value in settings.items() for word in ("-e", f"{name}={value}")),
            K6,
            "run",
            "--quiet",
            "/w/load.js",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    watcher.join()
    if done.returncode not in (0, 99):  # 99: an aim was missed, which is a result
        raise DrillError(f"k6 ended with {done.returncode}: {done.stderr[-600:]}")
    print(done.stdout)
    figures: dict[str, Any] = json.loads((out / "load.json").read_text())
    return {**figures, "containers_in_the_middle": usage}


def catch_up(s: Server, timeout: float = 900) -> dict[str, Any]:
    """The load makes rounds faster than the bridge settles them. How many wait, and for how long?"""

    def count() -> tuple[int, int]:
        page = s.get("/chain/rounds?limit=1")
        return page["settled"], page["total"]

    first, begun, quiet = count(), time.monotonic(), 0.0
    while quiet < 6:  # it takes new runs only between two looks, so nothing waiting has to last
        if time.monotonic() - begun > timeout:
            raise DrillError(f"the bridge has not caught up after {timeout:.0f} s: {count()}")
        time.sleep(1)
        settled, total = count()
        quiet = quiet + 1 if settled == total else 0
    took = time.monotonic() - begun - quiet
    done = count()[0] - first[0]
    return {
        "settled_during_the_load": first[0],
        "settled_afterwards": done,
        "seconds_until_none_waited": round(took),
        "rounds_a_minute": round(done / took * 60, 1) if done else None,
    }


def on_battery() -> bool:
    """A laptop without its charger slows its processor down, and the times say nothing any more."""
    states = Path("/sys/class/power_supply").glob("BAT*/status")
    return any(p.read_text().strip() == "Discharging" for p in states)


def computer() -> dict[str, Any]:
    cpu = next(
        (
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        "?",
    )
    memory = int(Path("/proc/meminfo").read_text().split()[1]) / 2**20
    docker = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Version}}"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()

    def git(*words: str) -> str:
        return subprocess.run(
            ["git", *words], cwd=REPO, capture_output=True, text=True, check=False
        ).stdout.strip()

    return {
        "processor": cpu,
        "cores_seen": os.cpu_count(),
        "memory_gb": round(memory, 1),
        "on_battery": on_battery(),
        "system": platform.platform(),
        "docker": docker,
        "commit": git("rev-parse", "HEAD"),
        "uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no")),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--only",
        default="",
        help="names of checks, with commas: load, " + ", ".join(c.name for c in CHECKS),
    )
    ap.add_argument(
        "--readers",
        default="10,50,100",
        help="people who read at the same time; one measurement for each number",
    )
    ap.add_argument("--listeners", type=int, default=50)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--out", type=Path, help="write everything that was seen as JSON")
    args = ap.parse_args()
    only = set(filter(None, args.only.split(",")))
    if unknown := only - {"load", *(c.name for c in CHECKS)}:
        ap.error(f"unknown: {', '.join(sorted(unknown))}")
    chosen = [c for c in CHECKS if not only or c.name in only]
    record: dict[str, Any] = {
        "made_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "day": time.strftime("%Y-%m-%d"),  # here, for the page that is written from it
        "computer": computer(),
    }
    if record["computer"]["on_battery"]:
        say("this computer runs on its battery, so the times will be too long: plug it in")
    with tempfile.TemporaryDirectory(prefix="delora-drill-") as folder:
        server = Server(Path(folder))
        try:
            say("starting a server")
            server.start()
            if not only or "load" in only:
                record["load"] = []
                for readers in (int(n) for n in args.readers.split(",")):
                    say(f"load: {readers} readers, {args.listeners} listeners, {args.seconds} s")
                    record["load"].append(load(server, readers, args.listeners, args.seconds))
                say("the bridge works off the rounds of the load")
                record["bridge_after_the_load"] = behind = catch_up(server)
                print(
                    f"The bridge settled {behind['settled_during_the_load']} rounds of 20 clients during the load and "
                    f"{behind['settled_afterwards']} in the {behind['seconds_until_none_waited']} s after it "
                    f"({behind['rounds_a_minute']} a minute).\n"
                )
            for c in chosen:
                say(f"{c.name}: {c.done}")
                try:
                    c.seen, c.ok = c.run(server), True
                except (DrillError, httpx.HTTPError, OSError) as exc:
                    c.seen = f"{type(exc).__name__}: {exc}"
                say(f"{'as expected' if c.ok else 'NOT AS EXPECTED'}: {c.seen}")
        finally:
            if any(not c.ok for c in chosen):
                (REPO / "server_drill.log").write_text(
                    server.compose("logs", "--no-color", check=False)
                )
                say("the logs of the containers are in server_drill.log")
            server.remove()
            say("removed")
    record["checks"] = [
        {
            "name": c.name,
            "done": c.done,
            "expected": c.expected,
            "seen": c.seen,
            "as_expected": c.ok,
        }
        for c in chosen
    ]
    if chosen:
        print("| What was done | What should happen | What was seen | |\n|---|---|---|---|")
        for c in chosen:
            print(
                f"| {c.done} | {c.expected} | {c.seen} | {'as expected' if c.ok else '**not** as expected'} |"
            )
    if args.out:
        args.out.write_text(
            json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return 0 if all(c.ok for c in chosen) else 1


START = time.monotonic()

if __name__ == "__main__":
    raise SystemExit(main())
