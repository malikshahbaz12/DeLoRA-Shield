"""Roles and the route table (I-33).

Every API route is listed here by its OpenAPI operation id (or, for the WebSocket, its route
name) with the least role that may call it. ``authorize`` (``auth/deps.py``) runs before every
route and looks the route up; a route missing from the table is refused (fail closed), and a test
checks that every route of the app is listed.

Roles are cumulative:

- Viewer: read everything (runs, rounds, clients, audit log, results, Studio scenarios and
  sessions, comparisons, lab jobs, chain).
- Analyst: + exports (scenario files, session reports, CSV/JSONL) and saved views.
- Operator: + quick runs (lab jobs), behaviour probes, the Studio (scenarios, nodes, sessions,
  comparisons) and live runs (nodes on other computers).
- Admin: + users, the user action audit, policies and system settings.
"""

from __future__ import annotations

from enum import IntEnum
from typing import Final


class Role(IntEnum):
    viewer = 1
    analyst = 2
    operator = 3
    admin = 4

    @property
    def label(self) -> str:
        return self.name.capitalize()


ROLE_NAMES: Final = tuple(r.name for r in Role)

#: anyone, signed in or not
PUBLIC: Final = "public"
#: any signed-in user, whatever the role
SIGNED_IN: Final = "signed-in"
#: a node of a live run with its own key; no user, not even an Admin (ADR-023)
NODE: Final = "node"
#: a validator with its own key; no user (ADR-026)
VALIDATOR: Final = "validator"

Access = Role | str

V, A, OP, AD = Role.viewer, Role.analyst, Role.operator, Role.admin

ROUTES: Final[dict[str, Access]] = {
    # system
    "getHealth": PUBLIC,
    # operations (I-34): probes are public; /metrics checks its own bearer token in server mode
    "getHealthz": PUBLIC,
    "getReadyz": PUBLIC,
    "getMetrics": PUBLIC,
    "getCapabilities": V,
    "getSystem": V,
    "getChainStatus": V,
    "listChainRounds": V,
    "getChainRound": V,
    "listChainSlashes": V,
    # runs (read side)
    "listExperiments": V,
    "listRounds": V,
    "getRound": V,
    "getRoundLineage": V,
    "listClients": V,
    "getClientHistory": V,
    "getProjection": V,
    "getEvaluation": V,
    "getRunAttacks": V,
    "listAudit": V,
    "exportAudit": A,
    "getResults": V,
    "events_ws": V,
    # policies: Admin (I-33 task 2, "policies listing")
    "listPolicies": AD,
    "getPolicy": AD,
    # Detection Lab (quick run)
    "listLabJobs": V,
    "getLabJob": V,
    "createLabJob": OP,
    "cancelLabJob": OP,
    "retryLabJob": OP,
    # behaviour probe (P1-10)
    "listProbes": V,
    "getProbe": V,
    "createProbe": OP,
    # Studio: reading
    "listStudioPresets": V,
    "listScenarios": V,
    "getScenario": V,
    "listScenarioNodes": V,
    "listStudioSessions": V,
    "listStudioSessionNames": V,
    "getStudioSession": V,
    "listSessionRounds": V,
    "getSessionScoreboard": V,
    "getSessionTimeline": V,
    "listComparisons": V,
    "getComparison": V,
    # Studio: exports
    "exportScenario": A,
    "exportSession": A,
    "getSessionReport": A,
    # Studio: changes and runs
    "instantiateStudioPreset": OP,
    "createScenario": OP,
    "importScenario": OP,
    "reimportScenario": OP,
    "patchScenario": OP,
    "deleteScenario": OP,
    "duplicateScenario": OP,
    "addScenarioNode": OP,
    "bulkAddScenarioNodes": OP,
    "patchScenarioNode": OP,
    "deleteScenarioNode": OP,
    "startStudioSession": OP,
    "stepStudioSession": OP,
    "runStudioSession": OP,
    "resumeStudioSession": OP,
    "pauseStudioSession": OP,
    "stopStudioSession": OP,
    "addSessionNode": OP,
    "bulkAddSessionNodes": OP,
    "patchSessionNode": OP,
    "deleteSessionNode": OP,
    "createComparison": OP,
    "stopComparison": OP,
    # live runs (ADR-023)
    "listLiveRuns": V,
    "getLiveRun": V,
    "createLiveRun": OP,
    "addLiveNode": OP,
    "revokeLiveNode": OP,
    "closeLiveRound": OP,
    "stopLiveRun": OP,
    # live runs: what a node may do, with its key
    "getNodeTask": NODE,
    "getNodeAdapter": NODE,
    "getNodeHead": NODE,
    "putNodeUpdate": NODE,
    "putNodeWallet": NODE,
    # what a validator may do, with its key (ADR-026)
    "listValidationCases": VALIDATOR,
    "getValidationFile": VALIDATOR,
    "putValidationVote": VALIDATOR,
    # accounts
    "login": PUBLIC,
    "getMe": PUBLIC,
    "logout": SIGNED_IN,
    "changePassword": SIGNED_IN,
    "startSecondFactor": SIGNED_IN,
    "confirmSecondFactor": SIGNED_IN,
    "removeSecondFactor": SIGNED_IN,
    "getPreferences": V,
    "putPreferences": A,
    # administration
    "listUsers": AD,
    "createUser": AD,
    "patchUser": AD,
    "listUserActions": AD,
    "exportUserActions": AD,
    "getSystemStatus": AD,
}

#: public routes that never look up a session (a liveness probe must not need the database)
PROBES: Final[frozenset[str]] = frozenset({"getHealthz", "getReadyz", "getMetrics"})

#: routes that queue work for the job worker: 30 per minute per user (I-33 task 5)
JOB_CREATING: Final = frozenset(
    {
        "createLabJob",
        "retryLabJob",
        "createProbe",
        "startStudioSession",
        "stepStudioSession",
        "runStudioSession",
        "resumeStudioSession",
        "createComparison",
        "createLiveRun",
        "closeLiveRound",
    }
)


def permissions(role: Role) -> list[str]:
    """Operation ids ``role`` may call; the console hides what is not in it."""
    return sorted(
        op
        for op, need in ROUTES.items()
        if need in (PUBLIC, SIGNED_IN) or (isinstance(need, Role) and role >= need)
    )
