"""Routes of live runs (ADR-023): for people, and for the nodes that hold a key."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi import Path as PathParam
from fastapi.responses import FileResponse

from delora_api.auth.audit import created
from delora_api.live import models as lm
from delora_api.live.service import LiveService, NodeIdentity
from delora_api.problems import ProblemError
from delora_api.schemas import Problem

PREFIX = "/api/v1/live"
router = APIRouter(prefix=PREFIX, tags=["live"])

RunId = Annotated[str, PathParam(pattern=r"^[0-9a-f]{16}$")]
RoundId = Annotated[str, PathParam(pattern=r"^round-\d{3,6}$")]


def _p(status: int, text: str) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": Problem, "description": text}}


OFF = _p(403, "Live runs are off (live-disabled).")
RUN = {**OFF, **_p(404, "Unknown live run (unknown-live-run).")}
KEY = {**_p(401, "The key of the node is wrong or was withdrawn (unknown-node-key)."), **OFF}
NO_FILES = _p(503, "Files of the round are missing on the server (live-files-missing).")
FILE: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}
    }
}


def _svc(request: Request) -> LiveService:
    svc: LiveService = request.app.state.live
    return svc


def _me(request: Request) -> NodeIdentity:
    me: NodeIdentity = request.state.node
    return me


# ---------------------------------------------------------------- for people
@router.get("/runs", response_model=lm.LiveRunList, responses=OFF, operation_id="listLiveRuns")
def list_runs(request: Request) -> lm.LiveRunList:
    return _svc(request).list_runs()


@router.post(
    "/runs",
    response_model=lm.LiveRunDetail,
    status_code=201,
    responses={
        **OFF,
        **_p(
            409,
            "No policy is for this model (no-policy-for-model), or no bridge runs for a round on"
            " the chain (no-bridge).",
        ),
        **_p(
            422,
            "The model needs a GPU here (model-needs-gpu), or there are fewer nodes than Stage 1"
            " needs (too-few-nodes).",
        ),
    },
    operation_id="createLiveRun",
)
def create_run(request: Request, body: lm.LiveRunIn) -> lm.LiveRunDetail:
    """The worker prepares the model; then the first round is open."""
    user = request.state.principal.user_id
    return created(request, _svc(request).create_run(body, user))


@router.get(
    "/runs/{run_id}", response_model=lm.LiveRunDetail, responses=RUN, operation_id="getLiveRun"
)
def get_run(request: Request, run_id: RunId) -> lm.LiveRunDetail:
    return _svc(request).get_run(run_id)


@router.post(
    "/runs/{run_id}/nodes",
    response_model=lm.LiveNodeKey,
    status_code=201,
    responses={
        **RUN,
        **_p(
            409,
            "The name is taken (node-exists), the run has ended (live-run-ended) or is full"
            " (too-many-nodes).",
        ),
    },
    operation_id="addLiveNode",
)
def add_node(request: Request, run_id: RunId, body: lm.LiveNodeIn) -> lm.LiveNodeKey:
    """Add a node. The answer holds its key, which is never sent again."""
    return created(request, _svc(request).add_node(run_id, body))


@router.delete(
    "/runs/{run_id}/nodes/{node_id}",
    response_model=lm.LiveRunDetail,
    responses={**RUN, **_p(404, "Unknown live run (unknown-live-run) or node (unknown-node).")},
    operation_id="revokeLiveNode",
)
def revoke_node(
    request: Request, run_id: RunId, node_id: Annotated[str, PathParam(pattern=lm.NODE_NAME)]
) -> lm.LiveRunDetail:
    """Withdraw a node's key and take its update out of the open round."""
    return _svc(request).revoke_node(run_id, node_id)


@router.post(
    "/runs/{run_id}/close",
    response_model=lm.LiveRunDetail,
    responses={
        **RUN,
        **_p(
            409,
            "No round is open (round-not-open), too few updates have arrived (too-few-updates),"
            " or the contract closes the round (chain-closes-round).",
        ),
    },
    operation_id="closeLiveRound",
)
def close_round(request: Request, run_id: RunId) -> lm.LiveRunDetail:
    return _svc(request).close_round(run_id)


@router.post(
    "/runs/{run_id}/stop",
    response_model=lm.LiveRunDetail,
    responses=RUN,
    operation_id="stopLiveRun",
)
def stop_run(request: Request, run_id: RunId) -> lm.LiveRunDetail:
    return _svc(request).stop_run(run_id)


# ---------------------------------------------------------------- for nodes, with their key
@router.get(
    "/node", response_model=lm.NodeTask, responses={**KEY, **NO_FILES}, operation_id="getNodeTask"
)
def get_task(request: Request) -> lm.NodeTask:
    return _svc(request).task(_me(request))


def _send(path: Path) -> FileResponse:
    return FileResponse(path, media_type="application/octet-stream")


@router.get(
    "/node/adapter",
    response_class=FileResponse,
    responses={
        **KEY,
        **FILE,
        **_p(404, "The round has no such file (no-such-file)."),
        **_p(409, "No round is open (round-not-open)."),
    },
    operation_id="getNodeAdapter",
)
def get_adapter(request: Request) -> FileResponse:
    """The adapter the open round starts from."""
    return _send(_svc(request).adapter(_me(request)))


@router.get(
    "/node/head",
    response_class=FileResponse,
    responses={**KEY, **FILE, **_p(404, "This model has no separate head (no-such-file).")},
    operation_id="getNodeHead",
)
def get_head(request: Request) -> FileResponse:
    """The frozen classifier head (DistilBERT, ADR-009)."""
    return _send(_svc(request).head(_me(request)))


@router.put(
    "/node/wallet",
    response_model=lm.NodeTask,
    responses={
        **KEY,
        **_p(
            403,
            "The signature is not of this address (wrong-signature), or the address was slashed"
            " (address-slashed) or is the operator's (address-of-the-operator). Or live runs are off"
            " (live-disabled).",
        ),
        **NO_FILES,
        **_p(
            409,
            "This run uses no wallets (no-wallets), the node has one (wallet-is-set), or another"
            " node has this address (address-taken).",
        ),
    },
    operation_id="putNodeWallet",
)
def put_wallet(request: Request, body: lm.NodeWalletIn) -> lm.NodeTask:
    """Prove once which wallet is this node's (ADR-025). It cannot be changed afterwards."""
    return _svc(request).set_wallet(_me(request), body)


@router.put(
    "/node/rounds/{round_id}/update",
    response_model=lm.NodeReceipt,
    status_code=201,
    responses={
        **KEY,
        **_p(
            403,
            "The update names another node (wrong-node), or live runs are off (live-disabled).",
        ),
        **_p(
            409,
            "The round is not open (round-not-open) or not on the chain yet (round-not-on-chain),"
            " this node has already sent (already-sent), or it has no wallet (no-wallet).",
        ),
        **_p(413, "The update is too large (update-too-large)."),
        **_p(
            422,
            "Not an update file (not-an-update), not one of this round and model (wrong-update),"
            " or its sha256 differs (sha256-differs).",
        ),
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
    operation_id="putNodeUpdate",
)
async def put_update(
    request: Request,
    round_id: RoundId,
    x_update_sha256: Annotated[str, Header(pattern=r"^[0-9a-f]{64}$")],
    x_train_seconds: Annotated[float | None, Header(ge=0, le=31_536_000)] = None,
) -> lm.NodeReceipt:
    """One safetensors file. It is written to a waiting place while it arrives and gets its place in
    the round only when everything about it is right."""
    svc, me = _svc(request), _me(request)
    limit = svc.settings.LIVE_MAX_UPDATE_BYTES
    too_large = ProblemError(413, "update-too-large", f"an update is at most {limit} bytes")
    said = request.headers.get("content-length", "")
    if said.isdigit() and int(said) > limit:
        raise too_large
    await asyncio.to_thread(svc.refuse_early, me, round_id)
    part = await asyncio.to_thread(svc.incoming, me)
    digest, size = hashlib.sha256(), 0
    try:
        with part.open("wb") as fh:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise too_large
                digest.update(chunk)
                await asyncio.to_thread(fh.write, chunk)
        if not hmac.compare_digest(digest.hexdigest(), x_update_sha256):
            raise ProblemError(
                422, "sha256-differs", "the file that arrived is not the one that was announced"
            )
        return await asyncio.to_thread(
            svc.receive, me, round_id, part, x_update_sha256, x_train_seconds
        )
    finally:
        part.unlink(missing_ok=True)
