"""Studio routes under /api/v1/studio (I-29). Handlers only delegate to :class:`StudioService`.

The Studio runs rounds in delora_worker, like the Detection Lab, so it shares the lab switch:
with ``DELORA_LAB_ENABLED`` unset every route answers 403 ``studio-disabled``."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import HTMLResponse

from delora_api.auth.audit import created
from delora_api.inputs import Newest, ShortText
from delora_api.problems import ProblemError
from delora_api.schemas import Problem
from delora_api.studio import models as sm
from delora_api.studio import report
from delora_api.studio.service import StudioService

PREFIX = "/api/v1/studio"
STUDIO_DISABLED = (
    "The Studio is disabled. It runs rounds in delora_worker like the Detection Lab: start the"
    " API with DELORA_LAB_ENABLED=1, e.g. `DELORA_LAB_ENABLED=1 make api`, and run `make worker`."
)


def _p(code: int, text: str) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": Problem, "description": text}}


BASE: dict[int | str, dict[str, Any]] = {
    **_p(403, "The Studio is off; the detail says how to enable it (studio-disabled)."),
}
NO_SCENARIO = _p(404, "Unknown scenario (scenario-not-found).")
SCENARIO = {**BASE, **NO_SCENARIO}
SCENARIO_EDIT = {
    **SCENARIO,
    **_p(422, "Invalid roster (invalid-roster) or over a limit (limit-exceeded)."),
}
NODE_EDIT = {
    **SCENARIO_EDIT,
    **_p(404, "Unknown scenario (scenario-not-found) or node (node-not-found)."),
    **_p(409, "A node id is already in use (node-exists)."),
}
SESSION = {**BASE, **_p(404, "Unknown session (session-not-found).")}
SESSION_CONTROL = {
    **SESSION,
    **_p(409, "The session is busy (session-busy) or has ended (session-ended)."),
}
SESSION_EDIT = {
    **SESSION_CONTROL,
    **_p(404, "Unknown session (session-not-found) or node (node-not-found)."),
    **_p(
        409,
        "The session has ended (session-ended) or is an arm of a comparison (comparison-arm), or"
        " the node id is already in use (node-exists).",
    ),
    **_p(422, "Invalid roster (invalid-roster) or over a limit (limit-exceeded)."),
}
IMPORT = {
    **BASE,
    **_p(
        422,
        "Not a valid scenario file (invalid-scenario-file, unsupported-schema-version) or an"
        " invalid roster (invalid-roster, limit-exceeded).",
    ),
}
COMPARISON = {**BASE, **_p(404, "Unknown comparison (comparison-not-found).")}

router = APIRouter(prefix=PREFIX, tags=["studio"])


def _svc(request: Request) -> StudioService:
    if not request.app.state.settings.LAB_ENABLED:
        raise ProblemError(403, "studio-disabled", STUDIO_DISABLED)
    s: StudioService = request.app.state.studio
    return s


# ---------------------------------------------------------------- presets
@router.get(
    "/presets", response_model=sm.PresetList, responses=BASE, operation_id="listStudioPresets"
)
def list_presets(request: Request) -> sm.PresetList:
    return _svc(request).list_presets()


@router.post(
    "/presets/{preset_id}/instantiate",
    response_model=sm.Scenario,
    status_code=201,
    responses={
        **BASE,
        **_p(404, "Unknown preset (preset-not-found)."),
        **_p(409, "The preset needs a stage this engine lacks (preset-unavailable)."),
    },
    operation_id="instantiateStudioPreset",
)
def instantiate_preset(
    request: Request, preset_id: ShortText, body: sm.InstantiateIn
) -> sm.Scenario:
    """Create a scenario from a preset; ``seed`` picks which positions are malicious."""
    return created(request, _svc(request).instantiate(preset_id, body))


# ---------------------------------------------------------------- scenarios
@router.get(
    "/scenarios", response_model=sm.ScenarioList, responses=BASE, operation_id="listScenarios"
)
def list_scenarios(request: Request, limit: Newest | None = None) -> sm.ScenarioList:
    return _svc(request).list_scenarios(limit)


@router.post(
    "/scenarios",
    response_model=sm.Scenario,
    status_code=201,
    responses=SCENARIO_EDIT,
    operation_id="createScenario",
)
def create_scenario(request: Request, body: sm.ScenarioIn) -> sm.Scenario:
    return created(request, _svc(request).create_scenario(body))


@router.get(
    "/scenarios/{scenario_id}",
    response_model=sm.Scenario,
    responses=SCENARIO,
    operation_id="getScenario",
)
def get_scenario(request: Request, scenario_id: ShortText) -> sm.Scenario:
    return _svc(request).get_scenario(scenario_id)


@router.patch(
    "/scenarios/{scenario_id}",
    response_model=sm.Scenario,
    responses={
        **SCENARIO_EDIT,
        **_p(409, "Somebody changed the scenario after you read it (scenario-changed)."),
    },
    operation_id="patchScenario",
)
def patch_scenario(request: Request, scenario_id: ShortText, body: sm.ScenarioPatch) -> sm.Scenario:
    return _svc(request).patch_scenario(scenario_id, body)


@router.delete(
    "/scenarios/{scenario_id}",
    status_code=204,
    response_class=Response,
    responses=SCENARIO,
    operation_id="deleteScenario",
)
def delete_scenario(request: Request, scenario_id: ShortText) -> Response:
    """Delete a scenario and its nodes. Sessions keep their frozen snapshot."""
    _svc(request).delete_scenario(scenario_id)
    return Response(status_code=204)


@router.post(
    "/scenarios/{scenario_id}/duplicate",
    response_model=sm.Scenario,
    status_code=201,
    responses=SCENARIO,
    operation_id="duplicateScenario",
)
def duplicate_scenario(request: Request, scenario_id: ShortText) -> sm.Scenario:
    return created(request, _svc(request).duplicate_scenario(scenario_id))


# ---------------------------------------------------------------- scenario nodes
@router.get(
    "/scenarios/{scenario_id}/nodes",
    response_model=sm.NodeList,
    responses=SCENARIO,
    operation_id="listScenarioNodes",
)
def list_nodes(request: Request, scenario_id: ShortText) -> sm.NodeList:
    return _svc(request).list_nodes(scenario_id)


@router.post(
    "/scenarios/{scenario_id}/nodes",
    response_model=sm.Scenario,
    status_code=201,
    responses=NODE_EDIT,
    operation_id="addScenarioNode",
)
def add_node(request: Request, scenario_id: ShortText, body: sm.RosterNodeIn) -> sm.Scenario:
    return _svc(request).add_nodes(scenario_id, [body])


@router.post(
    "/scenarios/{scenario_id}/nodes/bulk",
    response_model=sm.Scenario,
    status_code=201,
    responses=NODE_EDIT,
    operation_id="bulkAddScenarioNodes",
)
def bulk_nodes(request: Request, scenario_id: ShortText, body: sm.NodeBulk) -> sm.Scenario:
    """Add ``count`` nodes with one role and profile (with ``profile.ring_id``: one ring)."""
    return _svc(request).bulk_nodes(scenario_id, body)


@router.patch(
    "/scenarios/{scenario_id}/nodes/{node_id}",
    response_model=sm.Scenario,
    responses=NODE_EDIT,
    operation_id="patchScenarioNode",
)
def patch_node(
    request: Request, scenario_id: ShortText, node_id: ShortText, body: sm.NodePatch
) -> sm.Scenario:
    return _svc(request).patch_node(scenario_id, node_id, body)


@router.delete(
    "/scenarios/{scenario_id}/nodes/{node_id}",
    response_model=sm.Scenario,
    responses=NODE_EDIT,
    operation_id="deleteScenarioNode",
)
def delete_node(request: Request, scenario_id: ShortText, node_id: ShortText) -> sm.Scenario:
    return _svc(request).delete_node(scenario_id, node_id)


# ---------------------------------------------------------------- sessions
@router.get(
    "/sessions", response_model=sm.SessionList, responses=BASE, operation_id="listStudioSessions"
)
def list_sessions(request: Request, limit: Newest | None = None) -> sm.SessionList:
    return _svc(request).list_sessions(limit)


@router.get(
    "/session-names",
    response_model=sm.SessionNames,
    responses=BASE,
    operation_id="listStudioSessionNames",
)
def list_session_names(request: Request) -> sm.SessionNames:
    """Every session without its roster: for whoever needs only its name and state."""
    return _svc(request).list_session_names()


@router.post(
    "/sessions",
    response_model=sm.Session,
    status_code=201,
    responses={
        **SCENARIO,
        **_p(
            422,
            "The scenario has no nodes or an invalid roster (invalid-roster, limit-exceeded), or"
            " it is a real scenario whose model needs a GPU this host lacks (model-needs-gpu).",
        ),
    },
    operation_id="startStudioSession",
)
def start_session(request: Request, body: sm.SessionIn) -> sm.Session:
    """Freeze the scenario into a new session (status ``ready``). Nothing runs until step/run."""
    return created(request, _svc(request).start_session(body))


@router.get(
    "/sessions/{session_id}",
    response_model=sm.Session,
    responses=SESSION,
    operation_id="getStudioSession",
)
def get_session(request: Request, session_id: ShortText) -> sm.Session:
    return _svc(request).get_session(session_id)


@router.post(
    "/sessions/{session_id}/step",
    response_model=sm.Session,
    status_code=202,
    responses=SESSION_CONTROL,
    operation_id="stepStudioSession",
)
def step_session(request: Request, session_id: ShortText) -> sm.Session:
    """Queue one round."""
    return _svc(request).run(session_id, 1)


@router.post(
    "/sessions/{session_id}/run",
    response_model=sm.Session,
    status_code=202,
    responses=SESSION_CONTROL,
    operation_id="runStudioSession",
)
def run_session(request: Request, session_id: ShortText, body: sm.RunIn) -> sm.Session:
    """Queue ``rounds`` more rounds (capped at the session's last round)."""
    return _svc(request).run(session_id, body.rounds)


@router.post(
    "/sessions/{session_id}/resume",
    response_model=sm.Session,
    status_code=202,
    responses=SESSION_CONTROL,
    operation_id="resumeStudioSession",
)
def resume_session(request: Request, session_id: ShortText) -> sm.Session:
    """Queue every remaining round."""
    return _svc(request).run(session_id, None)


@router.post(
    "/sessions/{session_id}/pause",
    response_model=sm.Session,
    responses=SESSION,
    operation_id="pauseStudioSession",
)
def pause_session(request: Request, session_id: ShortText) -> sm.Session:
    """Pause after the current round (``pausing``), or at once when nothing is running."""
    return _svc(request).pause(session_id)


@router.post(
    "/sessions/{session_id}/stop",
    response_model=sm.Session,
    responses=SESSION,
    operation_id="stopStudioSession",
)
def stop_session(request: Request, session_id: ShortText) -> sm.Session:
    """End the session after the current round (``stopping``), or at once."""
    return _svc(request).stop(session_id)


# ---------------------------------------------------------------- session nodes
@router.post(
    "/sessions/{session_id}/nodes",
    response_model=sm.Session,
    status_code=201,
    responses=SESSION_EDIT,
    operation_id="addSessionNode",
)
def add_session_node(request: Request, session_id: ShortText, body: sm.RosterNodeIn) -> sm.Session:
    """Add a node to the live roster; it takes part from the next round."""
    return _svc(request).add_session_nodes(session_id, [body])


@router.post(
    "/sessions/{session_id}/nodes/bulk",
    response_model=sm.Session,
    status_code=201,
    responses=SESSION_EDIT,
    operation_id="bulkAddSessionNodes",
)
def bulk_session_nodes(request: Request, session_id: ShortText, body: sm.NodeBulk) -> sm.Session:
    return _svc(request).bulk_session_nodes(session_id, body)


@router.patch(
    "/sessions/{session_id}/nodes/{node_id}",
    response_model=sm.Session,
    responses=SESSION_EDIT,
    operation_id="patchSessionNode",
)
def patch_session_node(
    request: Request, session_id: ShortText, node_id: ShortText, body: sm.NodePatch
) -> sm.Session:
    return _svc(request).patch_session_node(session_id, node_id, body)


@router.delete(
    "/sessions/{session_id}/nodes/{node_id}",
    response_model=sm.Session,
    responses=SESSION_EDIT,
    operation_id="deleteSessionNode",
)
def delete_session_node(request: Request, session_id: ShortText, node_id: ShortText) -> sm.Session:
    return _svc(request).delete_session_node(session_id, node_id)


# ---------------------------------------------------------------- results
@router.get(
    "/sessions/{session_id}/rounds",
    response_model=sm.SessionRoundList,
    responses=SESSION,
    operation_id="listSessionRounds",
)
def session_rounds(request: Request, session_id: ShortText) -> sm.SessionRoundList:
    return _svc(request).rounds(session_id)


@router.get(
    "/sessions/{session_id}/scoreboard",
    response_model=sm.Scoreboard,
    responses=SESSION,
    operation_id="getSessionScoreboard",
)
def session_scoreboard(request: Request, session_id: ShortText) -> sm.Scoreboard:
    """Designated role x merged/excluded over the completed rounds, with precision, recall,
    honest false-positive rate and time per round."""
    return _svc(request).scoreboard(session_id)


@router.get(
    "/sessions/{session_id}/timeline",
    response_model=sm.Timeline,
    responses=SESSION,
    operation_id="getSessionTimeline",
)
def session_timeline(request: Request, session_id: ShortText) -> sm.Timeline:
    return _svc(request).timeline(session_id)


# ---------------------------------------------------------------- I-32: scenario files
@router.get(
    "/scenarios/{scenario_id}/export",
    response_class=Response,
    responses={
        **SCENARIO,
        200: {
            "content": {"application/yaml": {"schema": {"type": "string"}}},
            "description": "The scenario file (schema_version 1), as an attachment.",
        },
    },
    operation_id="exportScenario",
)
def export_scenario(request: Request, scenario_id: ShortText) -> Response:
    """The scenario as a YAML file: settings and every node with every field."""
    name, text = _svc(request).export_scenario(scenario_id)
    return Response(
        text,
        media_type="application/yaml",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post(
    "/scenarios/import",
    response_model=sm.ScenarioImportResult,
    status_code=201,
    responses=IMPORT,
    operation_id="importScenario",
)
def import_scenario(
    request: Request, response: Response, body: sm.ScenarioImportIn
) -> sm.ScenarioImportResult:
    """A new scenario from a file (validated like every API edit): 201. ``dry_run``: only
    report what the file holds, create nothing: 200."""
    if body.dry_run:
        response.status_code = 200
    result = _svc(request).import_scenario(body)
    if result.scenario is not None:
        created(request, result.scenario)
    return result


@router.post(
    "/scenarios/{scenario_id}/import",
    response_model=sm.ScenarioImportResult,
    responses={**IMPORT, **NO_SCENARIO},
    operation_id="reimportScenario",
)
def reimport_scenario(
    request: Request, scenario_id: ShortText, body: sm.ScenarioImportIn
) -> sm.ScenarioImportResult:
    """Replace the scenario's settings and nodes with a file's. ``dry_run`` returns the diff
    (settings changed; nodes added, removed and changed, field by field) and changes nothing."""
    return _svc(request).reimport_scenario(scenario_id, body)


# ---------------------------------------------------------------- I-32: comparisons
@router.post(
    "/comparisons",
    response_model=sm.Comparison,
    status_code=201,
    responses={
        **SCENARIO,
        **_p(409, "An arm could not be started (session-busy, session-ended)."),
        **_p(
            422,
            "Unknown or repeated arm (invalid-arms), an invalid roster (invalid-roster,"
            " limit-exceeded), or a real scenario whose model needs a GPU this host lacks (model-needs-gpu).",
        ),
    },
    operation_id="createComparison",
)
def create_comparison(request: Request, body: sm.ComparisonIn) -> sm.Comparison:
    """Run the scenario once per arm, all from one frozen snapshot (identical roster and seed):
    FedAvg, coordinate median and trimmed mean without the firewall, and the firewall followed
    by trimmed mean. Every arm is a session, queued to run to the end."""
    return created(request, _svc(request).create_comparison(body))


@router.get(
    "/comparisons",
    response_model=sm.ComparisonList,
    responses=BASE,
    operation_id="listComparisons",
)
def list_comparisons(request: Request, limit: Newest | None = None) -> sm.ComparisonList:
    return _svc(request).list_comparisons(limit)


@router.get(
    "/comparisons/{comparison_id}",
    response_model=sm.Comparison,
    responses=COMPARISON,
    operation_id="getComparison",
)
def get_comparison(request: Request, comparison_id: ShortText) -> sm.Comparison:
    """Every arm's session, scoreboard and per-round series (detection; CTA and ASR in real
    mode), and whether every arm still holds the identical roster and seed."""
    return _svc(request).get_comparison(comparison_id)


@router.post(
    "/comparisons/{comparison_id}/stop",
    response_model=sm.Comparison,
    responses=COMPARISON,
    operation_id="stopComparison",
)
def stop_comparison(request: Request, comparison_id: ShortText) -> sm.Comparison:
    return _svc(request).stop_comparison(comparison_id)


# ---------------------------------------------------------------- I-32: report and exports
@router.get(
    "/sessions/{session_id}/report",
    response_class=HTMLResponse,
    responses={
        **SESSION,
        200: {
            "content": {"text/html": {"schema": {"type": "string"}}},
            "description": "A printable, self-contained HTML report (A4 print stylesheet).",
        },
    },
    operation_id="getSessionReport",
)
def session_report(request: Request, session_id: ShortText) -> HTMLResponse:
    """Scenario, roster, scoreboard with charts, verdicts per round, the comparison (for an
    arm), gates touched, every manifest, result and policy hash, and the software versions."""
    return HTMLResponse(
        report.report_html(_svc(request), session_id),
        headers={"Content-Security-Policy": report.REPORT_CSP},
    )


@router.get(
    "/sessions/{session_id}/export",
    response_class=Response,
    responses={
        **SESSION,
        200: {
            "content": {
                "text/csv": {"schema": {"type": "string"}},
                "application/x-ndjson": {"schema": {"type": "string"}},
            },
            "description": "The table as an attachment.",
        },
    },
    operation_id="exportSession",
)
def export_session(
    request: Request,
    session_id: ShortText,
    table: Literal["scoreboard", "verdicts"] = Query(..., description="What to export."),
    format: Literal["csv", "jsonl"] = Query("csv", description="csv or jsonl (one JSON per line)."),
) -> Response:
    svc = _svc(request)
    rows = (
        report.scoreboard_rows(svc.scoreboard(session_id))
        if table == "scoreboard"
        else report.verdict_rows(svc.rounds(session_id))
    )
    text = report.to_csv(rows) if format == "csv" else report.to_jsonl(rows)
    return Response(
        text,
        media_type="text/csv" if format == "csv" else "application/x-ndjson",
        headers={
            "Content-Disposition": f'attachment; filename="session-{session_id}-{table}.{format}"'
        },
    )
