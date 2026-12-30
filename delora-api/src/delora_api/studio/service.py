"""Studio service (I-29): scenarios, nodes, presets, sessions and results over the studio
database. Rounds run in delora_worker (job kind ``studio``, one slot per session).

Session lifecycle::

    ready --run/step/resume--> queued --(worker)--> running --> paused | finished
    running --pause--> pausing --(after the round)--> paused
    running --stop---> stopping --(after the round)--> stopped
    ready | paused --stop--> stopped;   queued --pause/stop--> paused | stopped (job cancelled)

A session holds a frozen snapshot of its scenario (``snapshot.scenario``, ``initial_roster``);
``snapshot.roster`` is the live roster: node edits during a session change it and apply from
the next round. Designated roles live only here, in the studio database (scope lock 6).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, case, func, or_, select, update

from delora_api.attacks import StudioRoundTruth, StudioTruth
from delora_api.counted import counted
from delora_api.db import Database
from delora_api.db import queue as q
from delora_api.db.coltypes import iso
from delora_api.db.engine import utcnow
from delora_api.db.models import Comparison, Job, Node, Scenario, SessionRound, StudioSession
from delora_api.events.broadcaster import Broadcaster
from delora_api.hostcheck import require_live_model
from delora_api.inputs import tidy, tidy_lines
from delora_api.measured import Metrics
from delora_api.problems import ProblemError, in_words
from delora_api.settings import Settings
from delora_api.studio import models as sm
from delora_api.studio import portable
from delora_api.studio.compare import ARM_BY_ID, DEFAULT_ARM_IDS
from delora_api.studio.presets import PRESETS
from delora_api.studio.rounds import experiment_id
from delora_client.simulation.roster import Roster, RosterNode

KIND = "studio"
#: why a preset that needs Stage 2 is unavailable: the active policy has no stage2 block (or the
#: engine lacks Stage 2), so it would claim a defence that never runs (ADR-019)
STAGE2_MISSING = "the active policy has no Stage 2 block"
ACTIVE = ("queued", "running", "pausing", "stopping")
ENDED = ("finished", "stopped", "failed")
DEFINITION = (
    "Rows: the role you designated (studio database). Columns: excluded (quarantined, blocked"
    " or rejected) or merged (allowed). Precision = malicious excluded / all excluded; recall ="
    " malicious excluded / all malicious; honest FPR = honest excluded / all honest; counted"
    " over node-rounds. A sleeper counts as malicious in every round, also before it attacks."
)


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def slot(session_id: str) -> str:
    return f"{KIND}:{session_id}"


def _ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def _invalid(exc: Exception) -> ProblemError:
    said = in_words(exc.errors(), whole="roster") if isinstance(exc, ValidationError) else str(exc)
    return ProblemError(422, "invalid-roster", said)


def validate_roster(mode: str, nodes: list[dict[str, Any]]) -> None:
    """Raise 422 when ``nodes`` is not a valid roster for ``mode`` or exceeds the limits."""
    limit = sm.max_nodes(mode)
    if len(nodes) > limit:
        raise ProblemError(
            422, "limit-exceeded", f"{mode} scenarios hold at most {limit} nodes ({len(nodes)})"
        )
    if nodes:
        try:
            Roster.model_validate({"mode": mode, "nodes": nodes})
        except (ValidationError, ValueError) as exc:
            raise _invalid(exc) from None


def warnings_for(nodes: list[dict[str, Any]], rounds: int, stage2: bool) -> list[str]:
    out: list[str] = []
    bad = [n for n in nodes if n["designated_role"] == "malicious"]
    if nodes and len(bad) / len(nodes) > 0.6:
        out.append(
            f"{len(bad)} of {len(nodes)} nodes are malicious (more than 60%): the attackers are"
            " the majority, so a peer-based detector is expected to fail."
        )
    rings: dict[str, int] = {}
    for n in bad:
        ring = n["profile"].get("ring_id")
        if ring:
            rings[ring] = rings.get(ring, 0) + 1
    for ring, k in sorted(rings.items()):
        if k == 1:
            out.append(f"Ring {ring!r} has one member: a one-node ring does not collude.")
    if any(n["profile"].get("identity_rotation") for n in bad) and not stage2:
        out.append(
            "Identity rotation matters only with Stage 2 (temporal memory), which is not available."
        )
    for n in bad:
        if n["profile"].get("start_round", 0) >= rounds:
            out.append(f"{n['node_id']} starts attacking after the last round.")
    for n in nodes:
        if n.get("join_round", 0) >= rounds:
            out.append(f"{n['node_id']} joins after the last round.")
    return out


def run_of(session_id: str, arm: str | None) -> str | None:
    """The run of a session. An arm without a firewall has no verdicts and is no run."""
    return None if arm and not ARM_BY_ID[arm].firewall else experiment_id(session_id)


def _node_dict(node: RosterNode) -> dict[str, Any]:
    return node.model_dump(mode="json")


class StudioService:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        events: Broadcaster,
        ready: Callable[[], None],
        stage2: Callable[[], bool],
    ) -> None:
        self.settings = settings
        self.db = db
        self.events = events
        self._ready = ready
        self._stage2 = stage2

    # ------------------------------------------------------------------ scenarios
    def _scenario(self, s: Any, sid: str) -> Scenario:
        sc: Scenario | None = s.get(Scenario, sid)
        if sc is None:
            raise ProblemError(404, "scenario-not-found", f"no scenario {sid!r}")
        return sc

    @staticmethod
    def _hold(s: Any, table: type[Scenario] | type[StudioSession], sid: str) -> None:
        """Keep a scenario or a session for this transaction. Whoever changes it at the same time
        waits here, and then reads what the first one left. (PostgreSQL holds the row, SQLite the
        file; what was read before this line may be old.)"""
        s.execute(update(table).where(table.id == sid).values(updated_utc=table.updated_utc))

    def _nodes(self, s: Any, sid: str) -> list[dict[str, Any]]:
        return self._nodes_of(s, [sid])[sid]

    def _nodes_of(self, s: Any, sids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
        """The nodes of several scenarios, in one question to the database."""
        out: dict[str, list[dict[str, Any]]] = {sid: [] for sid in sids}
        rows = s.execute(
            select(Node).where(Node.scenario_id.in_(sids)).order_by(Node.created_utc, Node.node_id)
        ).scalars()
        for n in rows:
            out[n.scenario_id].append(
                {
                    "node_id": n.node_id,
                    "designated_role": n.designated_role,
                    "join_round": n.join_round,
                    "leave_round": n.leave_round,
                    "profile": n.profile,
                }
            )
        return out

    @staticmethod
    def _total(s: Any, table: type[Scenario | StudioSession | Comparison], here: int) -> int:
        """How many entries the list has, of which ``here`` were read."""
        return s.scalar(select(func.count()).select_from(table)) if here else 0

    def _summary(self, sc: Scenario, nodes: list[dict[str, Any]]) -> dict[str, Any]:
        rings: dict[str, int] = {}
        for n in nodes:
            ring = n["profile"].get("ring_id")
            if ring:
                rings[ring] = rings.get(ring, 0) + 1
        return {
            "id": sc.id,
            "name": sc.name,
            "description": sc.description,
            "mode": sc.mode,
            "seed": sc.seed,
            "rounds": sc.rounds,
            "n_nodes": len(nodes),
            "n_malicious": sum(n["designated_role"] == "malicious" for n in nodes),
            "rings": rings,
            "created_utc": iso(sc.created_utc),
            "updated_utc": iso(sc.updated_utc),
        }

    @staticmethod
    def _revision(sc: Scenario) -> str:
        """The moment of the last change, exact; ``updated_utc`` is to the second."""
        return sc.updated_utc.astimezone(dt.UTC).strftime("%Y%m%dT%H%M%S.%fZ")

    def _detail(self, s: Any, sc: Scenario) -> sm.Scenario:
        nodes = self._nodes(s, sc.id)
        return sm.Scenario(
            **self._summary(sc, nodes),
            revision=self._revision(sc),
            nodes=[RosterNode.model_validate(n) for n in nodes],
            warnings=warnings_for(nodes, sc.rounds, self._stage2()),
        )

    def list_scenarios(self, limit: int | None = None) -> sm.ScenarioList:
        self._ready()
        newest = select(Scenario).order_by(Scenario.updated_utc.desc(), Scenario.id).limit(limit)
        with self.db.session() as s:
            rows = s.scalars(newest).all()
            nodes = self._nodes_of(s, [sc.id for sc in rows])
            items = [sm.ScenarioSummary(**self._summary(sc, nodes[sc.id])) for sc in rows]
            return sm.ScenarioList(items=items, total=self._total(s, Scenario, len(items)))

    def create_scenario(
        self, body: sm.ScenarioIn, nodes: list[dict[str, Any]] | None = None
    ) -> sm.Scenario:
        self._ready()
        nodes = nodes or []
        validate_roster(body.mode, nodes)
        with self.db.session() as s:
            now = utcnow()
            sc = Scenario(
                id=new_id(),
                name=body.name,
                description=body.description,
                mode=body.mode,
                seed=body.seed,
                rounds=body.rounds,
                settings={},
                created_utc=now,
                updated_utc=now,
            )
            s.add(sc)
            s.flush()
            for i, n in enumerate(nodes):
                s.add(self._node_row(sc.id, n, now + dt.timedelta(microseconds=i)))
            s.flush()
            return self._detail(s, sc)

    def get_scenario(self, sid: str) -> sm.Scenario:
        self._ready()
        with self.db.session() as s:
            return self._detail(s, self._scenario(s, sid))

    def patch_scenario(self, sid: str, body: sm.ScenarioPatch) -> sm.Scenario:
        self._ready()
        with self.db.session() as s:
            self._hold(s, Scenario, sid)
            sc = self._scenario(s, sid)
            upd = body.model_dump(exclude_unset=True)
            read = upd.pop("expected_revision", None)
            if read is not None and read != self._revision(sc):
                raise ProblemError(
                    409, "scenario-changed", "the scenario was changed after you read it"
                )
            if "mode" in upd:
                validate_roster(upd["mode"], self._nodes(s, sid))
            for k, v in upd.items():
                if v is not None:
                    setattr(sc, k, v)
            sc.updated_utc = utcnow()
            s.flush()
            return self._detail(s, sc)

    def delete_scenario(self, sid: str) -> None:
        self._ready()
        with self.db.session() as s:
            s.delete(self._scenario(s, sid))

    def duplicate_scenario(self, sid: str) -> sm.Scenario:
        with self.db.session() as s:
            sc = self._scenario(s, sid)
            body = sm.ScenarioIn(
                name=f"{tidy(sc.name)[:113]} (copy)",
                description=tidy_lines(sc.description),
                mode=sc.mode,  # type: ignore[arg-type]
                seed=sc.seed,
                rounds=sc.rounds,
            )
            nodes = self._nodes(s, sid)
        return self.create_scenario(body, nodes)

    # ------------------------------------------------------------------ nodes
    @staticmethod
    def _node_row(scenario_id: str, n: dict[str, Any], created: dt.datetime | None = None) -> Node:
        """``created`` orders the nodes (listing is by creation time, then id)."""
        return Node(
            id=uuid.uuid4().hex,
            scenario_id=scenario_id,
            node_id=n["node_id"],
            designated_role=n["designated_role"],
            join_round=n.get("join_round", 0),
            leave_round=n.get("leave_round"),
            profile=n.get("profile", {}),
            created_utc=created or utcnow(),
        )

    def _replace_nodes(
        self, s: Any, sc: Scenario, nodes: list[dict[str, Any]], *, reorder: bool = False
    ) -> None:
        """Make the scenario's nodes ``nodes``. ``reorder``: also take their order (imports)."""
        validate_roster(sc.mode, nodes)
        existing = {
            n.node_id: n for n in s.execute(select(Node).where(Node.scenario_id == sc.id)).scalars()
        }
        wanted = {n["node_id"]: n for n in nodes}
        for nid, row in existing.items():
            if nid not in wanted:
                s.delete(row)
        base = utcnow()
        for i, (nid, n) in enumerate(wanted.items()):
            row = existing.get(nid)
            stamp = base + dt.timedelta(microseconds=i)
            if row is None:
                s.add(self._node_row(sc.id, n, stamp))
            else:
                if reorder:
                    row.created_utc = stamp
                row.designated_role = n["designated_role"]
                row.join_round = n.get("join_round", 0)
                row.leave_round = n.get("leave_round")
                row.profile = n.get("profile", {})
        sc.updated_utc = utcnow()
        s.flush()

    # ------------------------------------------------------------------ I-32: scenario files
    def export_scenario(self, sid: str) -> tuple[str, str]:
        """(file name, YAML text)."""
        sc = self.get_scenario(sid)
        # ASCII only: the name goes into a Content-Disposition header.
        safe = "".join(
            ch if (ch.isascii() and ch.isalnum()) or ch in "-_" else "-" for ch in sc.name
        ).strip("-")
        return f"{safe or 'scenario'}-{sc.id}.yaml", portable.dump(sc)

    def import_scenario(self, body: sm.ScenarioImportIn) -> sm.ScenarioImportResult:
        """A new scenario from a file."""
        self._ready()
        settings, nodes = portable.parse(body.yaml)
        validate_roster(settings.mode, nodes)
        d = portable.diff(None, settings, nodes)
        if body.dry_run:
            return sm.ScenarioImportResult(applied=False, diff=d, scenario=None)
        return sm.ScenarioImportResult(
            applied=True, diff=d, scenario=self.create_scenario(settings, nodes)
        )

    def reimport_scenario(self, sid: str, body: sm.ScenarioImportIn) -> sm.ScenarioImportResult:
        """Replace a scenario's settings and nodes with a file's; ``dry_run`` only diffs."""
        self._ready()
        settings, nodes = portable.parse(body.yaml)
        validate_roster(settings.mode, nodes)
        current = self.get_scenario(sid)
        d = portable.diff(current, settings, nodes)
        if body.dry_run:
            return sm.ScenarioImportResult(applied=False, diff=d, scenario=None)
        with self.db.session() as s:
            self._hold(s, Scenario, sid)
            sc = self._scenario(s, sid)
            for k in portable.SETTINGS:
                setattr(sc, k, getattr(settings, k))
            self._replace_nodes(s, sc, nodes, reorder=True)
            out = self._detail(s, sc)
        return sm.ScenarioImportResult(applied=True, diff=d, scenario=out)

    def list_nodes(self, sid: str) -> sm.NodeList:
        self._ready()
        with self.db.session() as s:
            self._scenario(s, sid)
            return sm.NodeList(items=[RosterNode.model_validate(n) for n in self._nodes(s, sid)])

    def add_nodes(self, sid: str, new: list[RosterNode]) -> sm.Scenario:
        self._ready()
        with self.db.session() as s:
            self._hold(s, Scenario, sid)
            sc = self._scenario(s, sid)
            nodes = self._nodes(s, sid)
            have = {n["node_id"] for n in nodes}
            clash = sorted(have & {n.node_id for n in new})
            if clash:
                raise ProblemError(409, "node-exists", f"node ids already in use: {clash}")
            self._replace_nodes(s, sc, nodes + [_node_dict(n) for n in new])
            return self._detail(s, sc)

    def bulk_nodes(self, sid: str, body: sm.NodeBulk) -> sm.Scenario:
        with self.db.session() as s:
            self._scenario(s, sid)
            used = {n["node_id"] for n in self._nodes(s, sid)}
        return self.add_nodes(sid, self.expand_bulk(body, used))

    @staticmethod
    def expand_bulk(body: sm.NodeBulk, used: set[str]) -> list[RosterNode]:
        prefix = f"{body.id_prefix}-"
        taken = [
            int(u[len(prefix) :])
            for u in used
            if u.startswith(prefix) and u[len(prefix) :].isdigit()
        ]
        start = max(taken, default=0) + 1
        try:
            return [
                RosterNode.model_validate(
                    {
                        "node_id": f"{prefix}{i:02d}",
                        "designated_role": body.designated_role,
                        "join_round": body.join_round,
                        "leave_round": body.leave_round,
                        "profile": body.profile.model_dump(mode="json"),
                    }
                )
                for i in range(start, start + body.count)
            ]
        except ValidationError as exc:
            raise _invalid(exc) from None

    def patch_node(self, sid: str, node_id: str, body: sm.NodePatch) -> sm.Scenario:
        self._ready()
        with self.db.session() as s:
            self._hold(s, Scenario, sid)
            sc = self._scenario(s, sid)
            nodes = self._nodes(s, sid)
            self._replace_nodes(s, sc, self._patched(nodes, node_id, body))
            return self._detail(s, sc)

    def delete_node(self, sid: str, node_id: str) -> sm.Scenario:
        self._ready()
        with self.db.session() as s:
            self._hold(s, Scenario, sid)
            sc = self._scenario(s, sid)
            nodes = self._nodes(s, sid)
            if node_id not in {n["node_id"] for n in nodes}:
                raise ProblemError(404, "node-not-found", f"no node {node_id!r}")
            self._replace_nodes(s, sc, [n for n in nodes if n["node_id"] != node_id])
            return self._detail(s, sc)

    @staticmethod
    def _patched(
        nodes: list[dict[str, Any]], node_id: str, body: sm.NodePatch
    ) -> list[dict[str, Any]]:
        out = []
        found = False
        upd = body.model_dump(exclude_unset=True, mode="json")
        for n in nodes:
            if n["node_id"] == node_id:
                found = True
                n = {**n, **upd}
                if upd.get("designated_role") == "honest" and "profile" not in upd:
                    keep = ("sample_count", "data_profile")
                    n["profile"] = {k: v for k, v in n["profile"].items() if k in keep}
            out.append(n)
        if not found:
            raise ProblemError(404, "node-not-found", f"no node {node_id!r}")
        try:
            [RosterNode.model_validate(n) for n in out if n["node_id"] == node_id]
        except ValidationError as exc:
            raise _invalid(exc) from None
        return out

    # ------------------------------------------------------------------ presets
    def list_presets(self) -> sm.PresetList:
        stage2 = self._stage2()
        items = []
        for p in PRESETS.values():
            nodes = p.build(0)
            items.append(
                sm.Preset(
                    id=p.id,
                    name=p.name,
                    description=p.description,
                    mode=p.mode,  # type: ignore[arg-type]
                    rounds=p.rounds,
                    n_nodes=len(nodes),
                    n_malicious=sum(n["designated_role"] == "malicious" for n in nodes),
                    available=stage2 or not p.needs_stage2,
                    milestone=None if stage2 or not p.needs_stage2 else STAGE2_MISSING,
                )
            )
        return sm.PresetList(items=items)

    def instantiate(self, preset_id: str, body: sm.InstantiateIn) -> sm.Scenario:
        p = PRESETS.get(preset_id)
        if p is None:
            raise ProblemError(404, "preset-not-found", f"no preset {preset_id!r}")
        if p.needs_stage2 and not self._stage2():
            raise ProblemError(
                409, "preset-unavailable", f"{p.name} needs Stage 2: {STAGE2_MISSING}"
            )
        seed = body.seed if body.seed is not None else 0
        return self.create_scenario(
            sm.ScenarioIn(
                name=body.name or p.name,
                description=p.description,
                mode=body.mode or p.mode,  # type: ignore[arg-type]
                seed=seed,
                rounds=p.rounds,
            ),
            p.build(seed),
        )

    # ------------------------------------------------------------------ sessions
    def _session(self, s: Any, sid: str) -> StudioSession:
        ss: StudioSession | None = s.get(StudioSession, sid)
        if ss is None:
            raise ProblemError(404, "session-not-found", f"no session {sid!r}")
        return ss

    def _held_session(self, s: Any, sid: str) -> StudioSession:
        """The session as it is now, kept for this transaction (see ``_hold``)."""
        ss = self._session(s, sid)
        self._hold(s, StudioSession, sid)
        s.refresh(ss)
        return ss

    def _reconcile(self, s: Any, ss: StudioSession) -> None:
        """A session whose job ended without settling it (the worker was killed, or stopped
        mid-round and the job was marked interrupted) is paused (stopped if a stop was asked;
        failed if the job failed; finished if every round had run), so it never stays ``running``
        with nothing running it.

        A worker settles its session and ends the job after that. Whoever read the session before
        the first and the job after the second sees the same picture as after a dead worker, so
        what looks left behind is looked at once more while nobody can change it."""
        if self._left_behind(s, ss) is None:
            return
        self._hold(s, StudioSession, ss.id)
        s.refresh(ss)
        job = s.get(Job, ss.job_id) if ss.job_id else None
        if job is not None:
            s.refresh(job)
        status = self._left_behind(s, ss)
        if status is not None:
            ss.status = status
            ss.updated_utc = utcnow()
            s.flush()

    @staticmethod
    def _left_behind(s: Any, ss: StudioSession) -> str | None:
        """What a session is that no worker will settle any more; None when all is well."""
        complete = ss.current_round >= ss.snapshot["scenario"]["rounds"]
        if ss.status == "paused" and complete:
            return "finished"
        if ss.status not in ACTIVE or not ss.job_id:
            return None
        job = s.get(Job, ss.job_id)
        if job is None or job.status in ("queued", "running"):
            return None
        if job.status == "failed":
            return "failed"
        if ss.status == "stopping":
            return "stopped"
        return "finished" if complete else "paused"

    def _session_model(self, s: Any, ss: StudioSession) -> sm.Session:
        self._reconcile(s, ss)
        snap = ss.snapshot
        error = None
        if ss.job_id:
            job = s.get(Job, ss.job_id)
            error = job.error if job is not None and ss.status == "failed" else None
        ref = snap.get("comparison")
        return sm.Session(
            id=ss.id,
            scenario_id=ss.scenario_id,
            name=snap["scenario"]["name"],
            mode=snap["scenario"]["mode"],
            seed=snap["scenario"]["seed"],
            status=ss.status,  # type: ignore[arg-type]
            rounds=snap["scenario"]["rounds"],
            current_round=ss.current_round,
            target_round=snap.get("target_round"),
            experiment_id=run_of(ss.id, ref["arm"] if ref else None),
            comparison=sm.ComparisonRef(**ref) if ref else None,
            job_id=ss.job_id,
            error=error,
            nodes=[RosterNode.model_validate(n) for n in snap["roster"]],
            created_utc=iso(ss.created_utc) or "",
            updated_utc=iso(ss.updated_utc) or "",
        )

    def _frozen(self, s: Any, scenario_id: str) -> tuple[Scenario, dict[str, Any]]:
        """The scenario and roster a session (or every arm of a comparison) starts from."""
        sc = self._scenario(s, scenario_id)
        if sc.mode == "real":
            require_live_model(self.settings)
        nodes = self._nodes(s, sc.id)
        if not nodes:
            raise ProblemError(422, "invalid-roster", "the scenario has no nodes")
        validate_roster(sc.mode, nodes)
        summary = self._summary(sc, nodes)
        return sc, {
            "scenario": {k: summary[k] for k in ("id", "name", "mode", "seed", "rounds")},
            "initial_roster": nodes,
        }

    @staticmethod
    def _new_session(
        s: Any, scenario_id: str, frozen: dict[str, Any], comparison: dict[str, str] | None
    ) -> StudioSession:
        now = utcnow()
        snapshot: dict[str, Any] = {
            "scenario": dict(frozen["scenario"]),
            "initial_roster": list(frozen["initial_roster"]),
            "roster": list(frozen["initial_roster"]),
            "target_round": None,
        }
        if comparison is not None:
            snapshot["comparison"] = comparison
        ss = StudioSession(
            id=new_id(),
            scenario_id=scenario_id,
            status="ready",
            snapshot=snapshot,
            current_round=0,
            created_utc=now,
            updated_utc=now,
        )
        s.add(ss)
        s.flush()
        return ss

    def _started(self, out: sm.Session) -> None:
        self.events.publish(
            "studio.session.started",
            payload={
                "session_id": out.id,
                "scenario_id": out.scenario_id,
                "name": out.name,
                "mode": out.mode,
                "rounds": out.rounds,
                "n_nodes": len(out.nodes),
            },
        )

    def start_session(self, body: sm.SessionIn) -> sm.Session:
        self._ready()
        with self.db.session() as s:
            sc, frozen = self._frozen(s, body.scenario_id)
            out = self._session_model(s, self._new_session(s, sc.id, frozen, None))
        self._started(out)
        return out

    def get_session(self, sid: str) -> sm.Session:
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            return self._session_model(s, self._session(s, sid))

    def list_sessions(self, limit: int | None = None) -> sm.SessionList:
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            # With its job, so that _session_model finds it without asking for each one.
            rows = s.execute(
                select(StudioSession, Job)
                .outerjoin(Job, Job.id == StudioSession.job_id)
                .order_by(StudioSession.created_utc.desc(), StudioSession.id)
                .limit(limit)
            ).all()
            items = [self._session_model(s, ss) for ss, _job in rows]
            return sm.SessionList(items=items, total=self._total(s, StudioSession, len(items)))

    def list_session_names(self) -> sm.SessionNames:
        """The database takes the two words out of the snapshots; their rosters stay there."""
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        t = StudioSession
        name = t.snapshot[("scenario", "name")].as_string()
        arm = t.snapshot[("comparison", "arm")].as_string()
        with self.db.session() as s:
            rounds = t.snapshot[("scenario", "rounds")].as_integer()
            for ss, _job in s.execute(
                select(t, Job)
                .join(Job, Job.id == t.job_id)
                .where(
                    or_(
                        and_(t.status.in_(ACTIVE), Job.status.not_in(("queued", "running"))),
                        and_(t.status == "paused", t.current_round >= rounds),
                    )
                )
            ).all():
                self._reconcile(s, ss)
            rows = s.execute(
                select(t.id, name, t.status, arm, t.created_utc, t.updated_utc).order_by(
                    t.created_utc.desc(), t.id
                )
            ).all()
        return sm.SessionNames(
            items=[
                sm.SessionName(
                    id=sid,
                    name=called,
                    status=status,
                    experiment_id=run_of(sid, of),
                    created_utc=iso(created) or "",
                    updated_utc=iso(updated) or "",
                )
                for sid, called, status, of, created, updated in rows
            ]
        )

    def run(self, sid: str, rounds: int | None) -> sm.Session:
        """Queue rounds: ``rounds`` more, or all remaining when None (resume)."""
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            ss = self._held_session(s, sid)
            self._reconcile(s, ss)
            total = ss.snapshot["scenario"]["rounds"]
            if ss.status in ENDED:
                raise ProblemError(409, "session-ended", f"the session is {ss.status}")
            if ss.status in ACTIVE:
                raise ProblemError(409, "session-busy", f"the session is {ss.status}")
            target = total if rounds is None else min(total, ss.current_round + rounds)
            job_id = f"studio-{sid}-{uuid.uuid4().hex[:6]}"
            # The job and the word "queued" in one step: a quick worker ended the job before the
            # session said so, and that word then stayed.
            try:
                q.enqueue_in(
                    s, job_id, KIND, {"session_id": sid, "until_round": target}, slot=slot(sid)
                )
            except q.SlotBusyError as busy:
                raise ProblemError(
                    409, "session-busy", f"job {busy.job_id} is running this session"
                ) from None
            ss.status = "queued"
            ss.job_id = job_id
            ss.snapshot = {**ss.snapshot, "target_round": target}
            ss.updated_utc = utcnow()
            s.flush()
            return self._session_model(s, ss)

    @staticmethod
    def _called_off(s: Any, ss: StudioSession) -> bool:
        """Whether a queued session could be called off. Once a worker has its job, the session is
        as good as running, and the worker reads the wish before it begins a round."""
        return ss.status == "queued" and (ss.job_id is None or q.cancel_queued_in(s, ss.job_id))

    def pause(self, sid: str) -> sm.Session:
        self._ready()
        with self.db.session() as s:
            ss = self._held_session(s, sid)
            if self._called_off(s, ss):
                ss.status = "paused"
            elif ss.status in ("queued", "running"):
                ss.status = "pausing"
            ss.updated_utc = utcnow()
            s.flush()
            return self._session_model(s, ss)

    def stop(self, sid: str) -> sm.Session:
        self._ready()
        finished = False
        with self.db.session() as s:
            ss = self._held_session(s, sid)
            if self._called_off(s, ss) or ss.status in ("ready", "paused"):
                ss.status = "stopped"
                finished = True
            elif ss.status in ("queued", "running", "pausing"):
                ss.status = "stopping"
            ss.updated_utc = utcnow()
            s.flush()
            out = self._session_model(s, ss)
        if finished:
            self.events.publish(
                "studio.session.finished",
                experiment=out.experiment_id,
                payload={
                    "session_id": sid,
                    "status": "stopped",
                    "rounds_completed": out.current_round,
                    "error": None,
                },
            )
        return out

    # ------------------------------------------------------------------ session nodes
    def _edit_session_roster(
        self,
        sid: str,
        edit: Callable[[list[dict[str, Any]]], list[dict[str, Any]]],
        event: str,
        node_id: str,
    ) -> sm.Session:
        self._ready()
        with self.db.session() as s:
            self._hold(s, StudioSession, sid)
            ss = self._session(s, sid)
            if ss.snapshot.get("comparison"):
                raise ProblemError(
                    409,
                    "comparison-arm",
                    "this session is an arm of an aggregator comparison: its roster stays"
                    " identical to the other arms' and cannot be edited",
                )
            if ss.status in ENDED:
                raise ProblemError(409, "session-ended", f"the session is {ss.status}")
            nodes = edit([dict(n) for n in ss.snapshot["roster"]])
            mode = ss.snapshot["scenario"]["mode"]
            if not nodes:
                raise ProblemError(422, "invalid-roster", "a session needs at least one node")
            validate_roster(mode, nodes)
            ss.snapshot = {**ss.snapshot, "roster": nodes}
            ss.updated_utc = utcnow()
            s.flush()
            busy = ss.status in ("running", "pausing", "stopping")
            out = self._session_model(s, ss)
        self.events.publish(
            event,  # type: ignore[arg-type]
            experiment=out.experiment_id,
            payload={
                "session_id": sid,
                "node_id": node_id,
                "applies_from_round": out.current_round + (1 if busy else 0),
            },
        )
        return out

    def add_session_nodes(self, sid: str, new: list[RosterNode]) -> sm.Session:
        def edit(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
            clash = sorted({n["node_id"] for n in nodes} & {n.node_id for n in new})
            if clash:
                raise ProblemError(409, "node-exists", f"node ids already in use: {clash}")
            return nodes + [_node_dict(n) for n in new]

        label = new[0].node_id if len(new) == 1 else f"{len(new)} nodes"
        return self._edit_session_roster(sid, edit, "studio.node.added", label)

    def bulk_session_nodes(self, sid: str, body: sm.NodeBulk) -> sm.Session:
        with self.db.session() as s:
            used = {n["node_id"] for n in self._session(s, sid).snapshot["roster"]}
        return self.add_session_nodes(sid, self.expand_bulk(body, used))

    def patch_session_node(self, sid: str, node_id: str, body: sm.NodePatch) -> sm.Session:
        return self._edit_session_roster(
            sid, lambda nodes: self._patched(nodes, node_id, body), "studio.node.changed", node_id
        )

    def delete_session_node(self, sid: str, node_id: str) -> sm.Session:
        def edit(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
            if node_id not in {n["node_id"] for n in nodes}:
                raise ProblemError(404, "node-not-found", f"no node {node_id!r}")
            return [n for n in nodes if n["node_id"] != node_id]

        return self._edit_session_roster(sid, edit, "studio.node.removed", node_id)

    # ------------------------------------------------------------------ results
    def _rounds(self, sid: str) -> list[SessionRound]:
        self._ready()
        with self.db.session() as s:
            self._session(s, sid)
            rows = list(
                s.execute(
                    select(SessionRound)
                    .where(SessionRound.session_id == sid)
                    .order_by(SessionRound.round_index)
                ).scalars()
            )
            for r in rows:
                s.expunge(r)
            return rows

    def rounds(self, sid: str) -> sm.SessionRoundList:
        return self._round_list(self._rounds(sid))

    @staticmethod
    def _round_list(rows: Sequence[SessionRound]) -> sm.SessionRoundList:
        items = []
        for r in rows:
            res = r.result or {}
            roles = {n["node_id"]: n for n in r.roster}
            nodes = [
                sm.RoundNode(
                    node_id=nid,
                    submitted_id=v["submitted_id"],
                    designated_role=roles[nid]["designated_role"],
                    attacking=bool(v.get("attacking", False)),
                    verdict=v.get("verdict"),
                    stage=v.get("stage"),
                    merged=v["merged"],
                    reasons=v.get("reasons", []),
                )
                for nid, v in sorted(res.get("nodes", {}).items())
            ]
            items.append(
                sm.SessionRound(
                    round_index=r.round_index,
                    round_id=f"round-{r.round_index:03d}",
                    status=r.status,
                    experiment_id=r.experiment_id,
                    verdict_counts=res.get("verdict_counts", {}),
                    merged=sum(n.merged for n in nodes),
                    excluded=sum(not n.merged for n in nodes),
                    wall_ms=r.wall_ms,
                    timing_ms=res.get("timing_ms", {}),
                    nodes=nodes,
                    started_utc=iso(r.started_utc) if r.started_utc else None,
                    finished_utc=iso(r.finished_utc) if r.finished_utc else None,
                )
            )
        return sm.SessionRoundList(items=items)

    @staticmethod
    def confusion(rows: Sequence[tuple[str, bool]]) -> sm.Confusion:
        """``rows``: (designated role, merged) per node-round."""
        return sm.Confusion(
            malicious_excluded=sum(r == "malicious" and not m for r, m in rows),
            malicious_merged=sum(r == "malicious" and m for r, m in rows),
            honest_excluded=sum(r == "honest" and not m for r, m in rows),
            honest_merged=sum(r == "honest" and m for r, m in rows),
        )

    @staticmethod
    def _rates(c: sm.Confusion) -> tuple[float | None, float | None, float | None]:
        excluded = c.malicious_excluded + c.honest_excluded
        return (
            _ratio(c.malicious_excluded, excluded),
            _ratio(c.malicious_excluded, c.malicious_excluded + c.malicious_merged),
            _ratio(c.honest_excluded, c.honest_excluded + c.honest_merged),
        )

    def scoreboard(self, sid: str) -> sm.Scoreboard:
        return self._scoreboard(sid, self.rounds(sid).items)

    def _scoreboard(self, sid: str, items: Sequence[sm.SessionRound]) -> sm.Scoreboard:
        per = []
        all_rows: list[tuple[str, bool]] = []
        for r in items:
            rows = [(n.designated_role, n.merged) for n in r.nodes]
            all_rows += rows
            c = self.confusion(rows)
            p, rc, f = self._rates(c)
            per.append(
                sm.RoundScore(
                    round_index=r.round_index,
                    matrix=c,
                    precision=p,
                    recall=rc,
                    honest_fpr=f,
                    wall_ms=r.wall_ms,
                )
            )
        total = self.confusion(all_rows)
        p, rc, f = self._rates(total)
        walls = [r.wall_ms for r in items if r.wall_ms is not None]
        return sm.Scoreboard(
            session_id=sid,
            rounds_completed=len(items),
            matrix=total,
            precision=p,
            recall=rc,
            honest_fpr=f,
            precision_count=counted(
                total.malicious_excluded, total.malicious_excluded + total.honest_excluded
            ),
            recall_count=counted(
                total.malicious_excluded, total.malicious_excluded + total.malicious_merged
            ),
            honest_fpr_count=counted(
                total.honest_excluded, total.honest_excluded + total.honest_merged
            ),
            rounds=per,
            mean_wall_ms=sum(walls) / len(walls) if walls else None,
            max_wall_ms=max(walls) if walls else None,
            definition=DEFINITION,
        )

    def _session_of(self, exp_id: str) -> str | None:
        """The session behind a Studio run; None for any other run, and for a Studio run this
        database does not know."""
        prefix = experiment_id("")
        if not exp_id.startswith(prefix):
            return None
        sid = exp_id.removeprefix(prefix)
        self._ready()
        with self.db.session() as s:
            return None if s.get(StudioSession, sid) is None else sid

    def measured(self, exp_id: str) -> dict[str, Metrics]:
        """Round id -> accuracy and attack success of the session's model, where it was measured."""
        sid = self._session_of(exp_id)
        if sid is None:
            return {}
        found = {}
        for r in self._rounds(sid):
            ev = (r.result or {}).get("evaluation") or {}
            found[f"round-{r.round_index:03d}"] = (ev.get("cta"), ev.get("asr"))
        return found

    def attack_truth(self, exp_id: str) -> StudioTruth | None:
        """Designated roles and scoreboard rates of the session behind a Studio run (P5-08)."""
        sid = self._session_of(exp_id)
        if sid is None:
            return None
        rows = self._rounds(sid)  # one look: a running session adds rounds all the time
        items = self._round_list(rows).items
        scores = {r.round_index: r for r in self._scoreboard(sid, items).rounds}
        raw = {r.round_index: r for r in rows}
        out = {}
        settings: dict[str, dict[str, Any]] = {}
        for r in items:
            roster = {n["node_id"]: n for n in raw[r.round_index].roster}
            ev = (raw[r.round_index].result or {}).get("evaluation") or {}
            bad = [n for n in r.nodes if n.designated_role == "malicious"]
            for n in bad:
                node = RosterNode.model_validate(roster[n.node_id])
                settings[n.node_id] = node.attack_settings().model_dump(
                    mode="json", exclude={"attacker_ratio", "selection_seed"}
                )  # the roster decides who attacks, not a ratio
            score = scores[r.round_index]
            m = score.matrix
            out[r.round_id] = StudioRoundTruth(
                attackers={n.submitted_id: roster[n.node_id]["profile"]["attack"] for n in bad},
                attacking=frozenset(n.submitted_id for n in bad if n.attacking),
                recall=score.recall,
                honest_fpr=score.honest_fpr,
                cta=ev.get("cta"),
                asr=ev.get("asr"),
                recall_count=counted(
                    m.malicious_excluded, m.malicious_excluded + m.malicious_merged
                ),
                honest_fpr_count=counted(m.honest_excluded, m.honest_excluded + m.honest_merged),
            )
        return StudioTruth(definition=DEFINITION, rounds=out, settings=list(settings.values()))

    def timeline(self, sid: str) -> sm.Timeline:
        items = self.rounds(sid).items
        raw = {r.round_index: r for r in self._rounds(sid)}
        rounds = []
        prev: dict[str, dict[str, Any]] = {}
        for r in items:
            roster = {n["node_id"]: n for n in raw[r.round_index].roster}
            rounds.append(
                sm.TimelineRound(
                    round_index=r.round_index,
                    experiment_id=r.experiment_id,
                    verdict_counts=r.verdict_counts,
                    wall_ms=r.wall_ms,
                    added=sorted(set(roster) - set(prev)) if prev else [],
                    removed=sorted(set(prev) - set(roster)),
                    changed=sorted(k for k in set(roster) & set(prev) if roster[k] != prev[k]),
                )
            )
            prev = roster
        with self.db.session() as s:
            live = self._session(s, sid).snapshot["roster"]
        roles: dict[str, str] = {}
        for row in raw.values():
            for n in row.roster:
                roles[n["node_id"]] = n["designated_role"]
        for n in live:
            roles.setdefault(n["node_id"], n["designated_role"])
        by_round = {r.round_index: {n.node_id: n for n in r.nodes} for r in items}
        nodes = [
            sm.TimelineNode(
                node_id=nid,
                designated_role=role,  # type: ignore[arg-type]
                cells=[
                    sm.TimelineCell(
                        round_index=ri,
                        verdict=cell.verdict if cell else None,
                        submitted_id=cell.submitted_id if cell else None,
                        merged=cell.merged if cell else None,
                    )
                    for ri, cells in sorted(by_round.items())
                    for cell in [cells.get(nid)]
                ],
            )
            for nid, role in sorted(roles.items())
        ]
        return sm.Timeline(session_id=sid, rounds=rounds, nodes=nodes)

    # ------------------------------------------------------------------ I-32: comparisons
    def create_comparison(self, body: sm.ComparisonIn) -> sm.Comparison:
        """One session per arm from ONE frozen snapshot, so every arm has the identical roster
        and seed; then every arm is queued to run to the end."""
        self._ready()
        arm_ids = body.arms or list(DEFAULT_ARM_IDS)
        unknown = sorted(set(arm_ids) - set(ARM_BY_ID))
        if unknown or len(set(arm_ids)) != len(arm_ids):
            raise ProblemError(
                422,
                "invalid-arms",
                f"arms must be distinct ids from {sorted(ARM_BY_ID)}; got {arm_ids}",
            )
        cid = new_id()
        with self.db.session() as s:
            sc, frozen = self._frozen(s, body.scenario_id)
            mode = frozen["scenario"]["mode"]
            real_only = [a for a in arm_ids if ARM_BY_ID[a].real_only]
            if real_only and mode != "real":
                raise ProblemError(
                    422,
                    "invalid-arms",
                    f"arms {real_only} need a real-mode scenario: FLTrust's server update is the "
                    "coordinator's class references, which synthetic mode does not have",
                )
            sessions = [
                self._new_session(s, sc.id, frozen, {"id": cid, "arm": arm}) for arm in arm_ids
            ]
            s.add(
                Comparison(
                    id=cid,
                    scenario_id=sc.id,
                    snapshot=frozen,
                    arms=[
                        {"arm": a, "session_id": ss.id}
                        for a, ss in zip(arm_ids, sessions, strict=True)
                    ],
                    created_utc=utcnow(),
                )
            )
            s.flush()
            started = [self._session_model(s, ss) for ss in sessions]
        for out in started:
            self._started(out)
            self.run(out.id, None)
        return self.get_comparison(cid)

    def _comparison(self, s: Any, cid: str) -> Comparison:
        c: Comparison | None = s.get(Comparison, cid)
        if c is None:
            raise ProblemError(404, "comparison-not-found", f"no comparison {cid!r}")
        return c

    def _comparison_model(self, c: Comparison) -> sm.Comparison:
        frozen = c.snapshot
        arms: list[sm.ComparisonArm] = []
        identical = True
        with self.db.session() as s:
            sessions = {}
            for a in c.arms:
                ss = self._session(s, a["session_id"])
                identical &= (
                    ss.snapshot["scenario"] == frozen["scenario"]
                    and ss.snapshot["initial_roster"] == frozen["initial_roster"]
                    and ss.snapshot["roster"] == frozen["initial_roster"]
                )
                sessions[a["arm"]] = self._session_model(s, ss)
        for a in c.arms:
            info = ARM_BY_ID[a["arm"]]
            board = self.scoreboard(a["session_id"])
            evals = {
                r.round_index: (r.result or {}).get("evaluation") or {}
                for r in self._rounds(a["session_id"])
            }
            rounds = [
                sm.ArmRound(
                    round_index=r.round_index,
                    malicious=r.matrix.malicious_excluded + r.matrix.malicious_merged,
                    malicious_merged=r.matrix.malicious_merged,
                    honest=r.matrix.honest_excluded + r.matrix.honest_merged,
                    honest_excluded=r.matrix.honest_excluded,
                    cta=evals.get(r.round_index, {}).get("cta"),
                    asr=evals.get(r.round_index, {}).get("asr"),
                )
                for r in board.rounds
            ]
            arms.append(
                sm.ComparisonArm(
                    arm=sm.ArmInfo(
                        id=info.id,
                        label=info.label,
                        aggregator=info.aggregator,
                        firewall=info.firewall,
                    ),
                    session=sessions[a["arm"]],
                    matrix=board.matrix,
                    precision=board.precision,
                    recall=board.recall,
                    honest_fpr=board.honest_fpr,
                    rounds=rounds,
                )
            )
        statuses = {x.session.status for x in arms}
        status: str
        if statuses & {*ACTIVE, "ready"}:
            status = "running"
        elif statuses == {"finished"}:
            status = "finished"
        elif "failed" in statuses:
            status = "failed"
        elif "stopped" in statuses:
            status = "stopped"
        else:
            status = "partial"
        sc = frozen["scenario"]
        roster = frozen["initial_roster"]
        real = sc["mode"] == "real"
        return sm.Comparison(
            id=c.id,
            scenario_id=c.scenario_id,
            name=sc["name"],
            mode=sc["mode"],
            seed=sc["seed"],
            rounds=sc["rounds"],
            n_nodes=len(roster),
            n_malicious=sum(n["designated_role"] == "malicious" for n in roster),
            identical=identical,
            status=status,  # type: ignore[arg-type]
            metrics=["detection", "asr", "cta"] if real else ["detection"],
            note=(
                "Real mode: after every round the merged adapter of each arm is evaluated on the"
                " held-out test set (clean test accuracy and attack success rate)."
                if real
                else "Synthetic mode measures detection only: synthetic updates are generated"
                " vectors, not a trained model, so there is no accuracy or attack success rate to"
                " measure. Baseline arms screen nothing, so every update they receive is merged."
            ),
            arms=arms,
            created_utc=iso(c.created_utc) or "",
        )

    def get_comparison(self, cid: str) -> sm.Comparison:
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            c = self._comparison(s, cid)
            s.expunge(c)
        return self._comparison_model(c)

    def list_comparisons(self, limit: int | None = None) -> sm.ComparisonList:
        self._ready()
        q.mark_stale(self.db, self.settings.JOB_STALE_S)
        with self.db.session() as s:
            rows = s.scalars(
                select(Comparison)
                .order_by(Comparison.created_utc.desc(), Comparison.id)
                .limit(limit)
            ).all()
            total = self._total(s, Comparison, len(rows))
            for c in rows:
                s.expunge(c)
        return sm.ComparisonList(items=[self._comparison_model(c) for c in rows], total=total)

    def stop_comparison(self, cid: str) -> sm.Comparison:
        with self.db.session() as s:
            ids = [a["session_id"] for a in self._comparison(s, cid).arms]
        for sid in ids:
            self.stop(sid)
        return self.get_comparison(cid)


def settle_status(db: Database, sid: str, normal: str) -> str:
    """Worker side: end a run atomically. ``stopping`` -> ``stopped``, ``pausing`` -> ``paused``
    (after the last round there is nothing left to pause), otherwise ``normal``. One UPDATE, so a
    pause or stop that races with the end is never lost."""
    with db.session() as s:
        s.execute(
            update(StudioSession)
            .where(StudioSession.id == sid)
            .values(
                status=case(
                    (StudioSession.status == "stopping", "stopped"),
                    else_=normal,
                ),
                updated_utc=utcnow(),
            )
        )
        return str(
            s.execute(select(StudioSession.status).where(StudioSession.id == sid)).scalar_one()
        )
