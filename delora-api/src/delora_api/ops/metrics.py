"""Prometheus metrics of one API process (I-34), served at ``GET /metrics``.

Four sources:

* the request middleware: request count and latency by method and route template;
* the event broadcaster: Stage 1 time per round and verdict counts, from the ``stage1.completed``
  and ``round.completed`` events this API published (runs, Detection Lab and Studio rounds alike;
  counted from this process's start, like every counter);
* the database, read at scrape time: job queue depth and running jobs by kind, the duration of
  finished jobs by kind and final status, and each running worker's heartbeat age; once the bridge
  has seen contracts, whether it runs and hears the chain, what is stuck, and the rounds by status.
  These are the same in every API process, so a scrape of any one of them describes the whole
  queue;
* the file system that holds RUNS_DIR: its size and its free space, for the "disk nearly full"
  alert (deploy/observability/alerts.yml).

Each app has its own registry, so tests that build many apps never share a counter.
"""

from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    PlatformCollector,
    ProcessCollector,
)
from prometheus_client.core import GaugeMetricFamily, HistogramMetricFamily, Metric
from prometheus_client.registry import Collector
from sqlalchemy import func, or_, select

from delora_api import __version__, settlement
from delora_api.db import Database, utcnow
from delora_api.db.models import ChainAttachment, ChainRound, ChainStep, Job, WorkerRecord
from delora_api.db.queue import KINDS
from delora_common.logging_utils import get_logger

if TYPE_CHECKING:
    from delora_api.events.broadcaster import Broadcaster, Event
    from delora_api.settings import Settings

log = get_logger("api.metrics")

HTTP_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
STAGE1_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)
JOB_BUCKETS = (1.0, 5.0, 15.0, 30.0, 60.0, 120.0, 300.0, 600.0, 1800.0, 3600.0, 7200.0)


class _DatabaseCollector(Collector):
    """Queue, job, worker and bridge metrics read from the database on every scrape."""

    def __init__(self, db: Database, stale_s: float) -> None:
        self.db = db
        self.stale_s = stale_s

    def collect(self) -> Iterable[Metric]:
        up = GaugeMetricFamily(
            "delora_database_up", "1 when the last scrape could read the database."
        )
        try:
            metrics = list(self._read())
        except Exception:
            log.warning("metrics: reading the database failed", exc_info=True)
            up.add_metric([], 0.0)
            yield up
            return
        up.add_metric([], 1.0)
        yield up
        yield from metrics

    def _read(self) -> Iterable[Metric]:
        now = utcnow()
        depth = GaugeMetricFamily(
            "delora_job_queue_depth", "Jobs waiting for a worker, by kind.", labels=["kind"]
        )
        running = GaugeMetricFamily(
            "delora_jobs_running", "Jobs a worker is running, by kind.", labels=["kind"]
        )
        duration = HistogramMetricFamily(
            "delora_job_duration_seconds",
            "Run time of finished jobs (start to end), by kind and final status.",
            labels=["kind", "status"],
        )
        age = GaugeMetricFamily(
            "delora_worker_heartbeat_age_seconds",
            "Seconds since each running worker's last heartbeat.",
            labels=["worker"],
        )
        online = GaugeMetricFamily(
            "delora_workers_online",
            "Workers whose heartbeat is younger than JOB_STALE_S.",
        )
        with self.db.session() as s:
            counts = s.execute(
                select(Job.kind, Job.status, func.count())
                .where(Job.status.in_(("queued", "running")))
                .group_by(Job.kind, Job.status)
            ).all()
            finished = s.execute(
                select(Job.kind, Job.status, Job.started_utc, Job.finished_utc).where(
                    Job.started_utc.is_not(None), Job.finished_utc.is_not(None)
                )
            ).all()
            workers = s.execute(
                select(WorkerRecord.id, WorkerRecord.heartbeat_utc).where(
                    WorkerRecord.stopped_utc.is_(None)
                )
            ).all()
        kinds = sorted({k for k, _, _ in counts})
        by = {(k, st): n for k, st, n in counts}
        for k in kinds:
            depth.add_metric([k], float(by.get((k, "queued"), 0)))
            running.add_metric([k], float(by.get((k, "running"), 0)))
        # Prometheus counts what a series gains, so one that begins with the first failure would
        # hide that failure from the alert DeloraJobsFail: every kind begins at zero.
        groups: dict[tuple[str, str], list[float]] = {(kind, "failed"): [] for kind in KINDS}
        for kind, status, started, ended in finished:
            if started is None or ended is None:  # excluded by the query; for the type checker
                continue
            groups.setdefault((kind, status), []).append(
                max(0.0, (ended - started).total_seconds())
            )
        for (kind, status), values in sorted(groups.items()):
            buckets = [(_le(b), float(sum(v <= b for v in values))) for b in JOB_BUCKETS]
            buckets.append(("+Inf", float(len(values))))
            duration.add_metric([kind, status], buckets, sum(values))
        live = 0
        for wid, beat in workers:
            seconds = max(0.0, (now - beat).total_seconds()) if isinstance(beat, dt.datetime) else 0
            age.add_metric([wid], seconds)
            live += seconds <= self.stale_s
        online.add_metric([], float(live))
        return [depth, running, duration, age, online, *self._bridge()]

    def _bridge(self) -> Iterable[Metric]:
        """Nothing before the bridge has seen contracts: an installation without a chain has no
        bridge to miss."""
        deployment = settlement.latest(self.db)
        if deployment is None:
            return []
        failed = settlement.open_steps(deployment.id).where(ChainStep.status == "failed")
        troubled = select(ChainAttachment).where(
            ChainAttachment.deployment_id == deployment.id,
            ChainAttachment.source != "off",
            ChainAttachment.problem.is_not(None),
        )
        with self.db.session() as s:
            steps, runs = (
                s.scalar(select(func.count()).select_from(q.subquery())) or 0
                for q in (failed, troubled)
            )
            by_status = dict(
                s.execute(
                    select(ChainRound.status, func.count())
                    .where(
                        ChainRound.deployment_id == deployment.id,
                        or_(
                            ChainRound.status == "settled",
                            ChainRound.run_id.not_in(settlement.detached_runs(deployment.id)),
                        ),
                    )
                    .group_by(ChainRound.status)
                )
                .tuples()
                .all()
            )
        bridge = settlement.bridge(self.db)
        state = None if bridge is None else bridge.state
        rounds = GaugeMetricFamily(
            "delora_chain_rounds",
            "Rounds that the bridge settles, by status, on the contracts seen last.",
            labels=["status"],
        )
        for status in ("queued", "open", "settled", "failed"):
            rounds.add_metric([status], float(by_status.get(status, 0)))
        stuck = GaugeMetricFamily(
            "delora_bridge_stuck",
            "What waits for a person: steps given up, rounds that stopped, runs with a problem.",
            labels=["what"],
        )
        for what, n in (("step", steps), ("round", by_status.get("failed", 0)), ("run", runs)):
            stuck.add_metric([what], float(n))
        return [
            GaugeMetricFamily(
                "delora_bridge_up",
                "1 while a bridge runs (its heartbeat is fresh).",
                value=float(state not in (None, "stopped")),
            ),
            GaugeMetricFamily(
                "delora_bridge_chain_up",
                "0 while the running bridge gets no answer from the chain.",
                value=float(state != "chain_down"),
            ),
            stuck,
            rounds,
        ]


class _DiskCollector(Collector):
    """Size and free space of the file system that holds RUNS_DIR (nothing while it is missing)."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def collect(self) -> Iterable[Metric]:
        try:
            fs = shutil.disk_usage(self.root)
        except OSError:
            return
        yield GaugeMetricFamily(
            "delora_runs_disk_size_bytes",
            "Size of the file system that holds RUNS_DIR.",
            value=float(fs.total),
        )
        yield GaugeMetricFamily(
            "delora_runs_disk_free_bytes",
            "Free space of the file system that holds RUNS_DIR.",
            value=float(fs.free),
        )


def _le(bound: float) -> str:
    return str(bound)


class Metrics:
    """The registry and instruments of one app."""

    def __init__(self, db: Database, settings: Settings, events: Broadcaster) -> None:
        self.registry = CollectorRegistry()
        r = self.registry
        self.requests = Counter(
            "delora_http_requests",
            "HTTP requests, by method, route template and status code.",
            ["method", "route", "status"],
            registry=r,
        )
        self.latency = Histogram(
            "delora_http_request_duration_seconds",
            "HTTP request latency, by method and route template.",
            ["method", "route"],
            buckets=HTTP_BUCKETS,
            registry=r,
        )
        self.stage1 = Histogram(
            "delora_stage1_seconds",
            "Stage 1 (spectral) time per round, from the round results this API published.",
            buckets=STAGE1_BUCKETS,
            registry=r,
        )
        self.verdicts = Counter(
            "delora_verdicts",
            "Firewall verdicts in the rounds this API published, by verdict.",
            ["verdict"],
            registry=r,
        )
        ws = Gauge("delora_websocket_connections", "Open event WebSocket connections.", registry=r)
        ws.set_function(lambda: float(events.subscribers))
        info = Gauge(
            "delora_build_info",
            "Constant 1, labelled with the API version.",
            ["version"],
            registry=r,
        )
        info.labels(version=__version__).set(1)
        ProcessCollector(registry=r)
        PlatformCollector(registry=r)
        r.register(_DatabaseCollector(db, settings.JOB_STALE_S))
        r.register(_DiskCollector(settings.runs_root()))
        events.listeners.append(self.on_event)

    def observe_request(self, method: str, route: str, status: int, seconds: float) -> None:
        self.requests.labels(method=method, route=route, status=str(status)).inc()
        self.latency.labels(method=method, route=route).observe(seconds)

    def on_event(self, ev: Event) -> None:
        if ev.type == "stage1.completed":
            ms = ev.payload.get("stage1_ms")
            if isinstance(ms, int | float):
                self.stage1.observe(float(ms) / 1000.0)
        elif ev.type == "round.completed":
            counts = ev.payload.get("verdict_counts") or {}
            if isinstance(counts, dict):
                for verdict, n in counts.items():
                    if isinstance(n, int) and n > 0:
                        self.verdicts.labels(verdict=str(verdict)).inc(n)
