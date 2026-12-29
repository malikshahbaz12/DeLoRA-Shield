"""Validators: people who judge a round again before anybody is reported (ADR-026).

The bridge opens a case for each report it wants to make. A validator's program fetches the round's
files here with its own key, judges them on its own computer, and sends a signature or a refusal.
The server cannot sign for anybody; the council contract counts the signatures.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_utils.address import is_address, to_checksum_address
from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from delora_api.db import Database, utcnow
from delora_api.db.models import BridgeEvent, ChainRound, ReportCase, ReportVote, Validator
from delora_api.index import RunIndex
from delora_api.inputs import CaseNumber, FilePath, tidy, tidy_lines
from delora_api.lineage import STARTED_FROM
from delora_api.problems import ProblemError
from delora_api.readers import file_sha256, read_json
from delora_api.schemas import Problem
from delora_common.node_wallet import report_message

KEY_PREFIX = "dsv_"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseFile(_M):
    path: str = Field(description="round-000/updates/anna.safetensors")
    sha256: str
    size_bytes: int


class CaseRound(_M):
    round_id: str
    number: int = Field(description="The round's number on the chain.")
    case: int = Field(description="The case the files are fetched with.")
    declared: dict[str, str] = Field(description="Client to the sha256 it declared.")
    files: list[CaseFile]


class ValidationCase(_M):
    """A report the bridge wants to make, and everything needed to judge it again."""

    id: int
    run_id: str
    round_id: str
    chain_id: int
    council: str
    number: int
    metrics_hash: str
    nodes: list[str] = Field(description="The accused addresses, in the order that is signed.")
    uri: str
    table: str = Field(description="The canonical verdict table behind metrics_hash.")
    rounds: list[CaseRound] = Field(
        description="All rounds of the run up to this one: Stage 2 remembers the earlier ones."
    )


class ValidationCases(_M):
    items: list[ValidationCase] = Field(description="Open, and not voted on by this validator.")


class VoteIn(_M):
    agrees: bool
    signature: str | None = Field(default=None, pattern=r"^0x[0-9a-fA-F]{130}$")
    note: Annotated[str, AfterValidator(tidy_lines)] = Field(
        default="", max_length=1000, description="Why it does not agree."
    )


class VoteOut(_M):
    case_id: int
    agrees: bool


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def signed_by(case: ReportCase, signature: str) -> str | None:
    """The address behind a signature of this very report."""
    try:
        message = report_message(
            case.chain_id, case.council, case.number, case.metrics_hash, case.nodes, case.uri
        )
        return str(
            Account.recover_message(encode_typed_data(full_message=message), signature=signature)
        )
    except Exception:  # eth-account has many kinds of refusal, and all mean the same here
        return None


class ValidationService:
    def __init__(
        self, db: Database, index: RunIndex, *, ready: Callable[[], None] = lambda: None
    ) -> None:
        self.db, self.index, self._ready = db, index, ready

    # ------------------------------------------------------------- the operator, by command
    def add(self, name: str, address: str) -> str:
        """A new validator. Returns its key, which is shown once."""
        if not is_address(address):
            raise ValueError(f"{address!r} is no address")
        if not 1 <= len(name) <= 64 or tidy(name) != name:
            raise ValueError("a validator's name has 1 to 64 characters that can be seen")
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        try:
            with self.db.session() as s:
                s.add(
                    Validator(
                        address=to_checksum_address(address), name=name, key_sha256=key_hash(key)
                    )
                )
        except IntegrityError:
            raise ValueError("there is a validator with this name or address already") from None
        return key

    def remove(self, name: str) -> bool:
        with self.db.session() as s:
            row = s.scalar(select(Validator).where(Validator.name == name))
            if row is None or row.revoked_utc is not None:
                return False
            row.revoked_utc = utcnow()
            return True

    def everybody(self) -> list[Validator]:
        with self.db.session() as s:
            return list(s.scalars(select(Validator).order_by(Validator.name)))

    # ------------------------------------------------------------- the validator's program
    def for_key(self, key: str) -> str | None:
        """The validator's address."""
        self._ready()
        with self.db.session() as s:
            row = s.scalar(select(Validator).where(Validator.key_sha256 == key_hash(key)))
            if row is None or row.revoked_utc is not None:
                return None
            row.last_seen_utc = utcnow()
            return row.address

    def cases(self, address: str) -> ValidationCases:
        with self.db.session() as s:
            voted = select(ReportVote.case_id).where(ReportVote.validator == address)
            rows = s.scalars(
                select(ReportCase)
                .where(ReportCase.open.is_(True), ReportCase.id.not_in(voted))
                .order_by(ReportCase.id)
            ).all()
            return ValidationCases(items=[self._case(s, c) for c in rows])

    def _case(self, s: Session, c: ReportCase) -> ValidationCase:
        r = s.get(ChainRound, c.chain_round)
        assert r is not None
        numbers = {
            row.round_id: row.chain_round_id
            for row in s.scalars(
                select(ChainRound).where(
                    ChainRound.deployment_id == r.deployment_id, ChainRound.run_id == r.run_id
                )
            )
        }
        return ValidationCase(
            id=c.id,
            run_id=r.run_id,
            round_id=r.round_id,
            chain_id=c.chain_id,
            council=c.council,
            number=c.number,
            metrics_hash=c.metrics_hash,
            nodes=list(c.nodes),
            uri=c.uri,
            table=r.verdict_table,
            rounds=[
                CaseRound(
                    round_id=folder.name,
                    number=numbers.get(folder.name) or 0,
                    case=c.id,
                    declared=_declared(folder),
                    files=[
                        CaseFile(
                            path=str(p.relative_to(folder.parent)),
                            sha256=file_sha256(p),
                            size_bytes=p.stat().st_size,
                        )
                        for p in _evidence(folder)
                    ],
                )
                for folder in self._folders(r.run_id, r.round_id)
            ],
        )

    def _folders(self, run_id: str, last: str) -> list[Path]:
        entry = self.index.get(run_id)
        if entry is None:
            raise ProblemError(404, "run-not-found", f"the files of {run_id[:80]} are gone")
        return [entry.path / r for r in entry.rounds if r <= last]

    def file(self, case_id: int, path: str) -> Path:
        """One of the files a case names, and no other."""
        with self.db.session() as s:
            c = s.get(ReportCase, case_id)
            r = s.get(ChainRound, c.chain_round) if c is not None and c.open else None
        if r is not None:
            for folder in self._folders(r.run_id, r.round_id):
                for p in _evidence(folder):
                    if str(p.relative_to(folder.parent)) == path:
                        return p
        raise ProblemError(404, "no-such-file", "this case has no such file")

    def vote(self, address: str, case_id: int, body: VoteIn) -> VoteOut:
        with self.db.session() as s:
            c = s.get(ReportCase, case_id)
            if c is None or not c.open:
                raise ProblemError(409, "case-closed", "this report is not being decided any more")
            if body.agrees and (body.signature is None or signed_by(c, body.signature) != address):
                raise ProblemError(
                    403, "wrong-signature", "the signature is not this validator's for this report"
                )
        try:
            with self.db.session() as s:
                s.add(
                    ReportVote(
                        case_id=case_id,
                        validator=address,
                        agrees=body.agrees,
                        signature=body.signature if body.agrees else None,
                        note=body.note,
                    )
                )
                r = s.get(ChainRound, c.chain_round)
                if r is not None:  # the consoles show the vote at once
                    told = {"run_id": r.run_id, "round_id": r.round_id, "phase": r.phase}
                    s.add(
                        BridgeEvent(
                            type="chain.round.updated",
                            experiment=r.run_id,
                            round=r.round_id,
                            payload=told,
                        )
                    )
        except IntegrityError:
            raise ProblemError(
                409, "already-voted", "this validator has voted on this report"
            ) from None
        return VoteOut(case_id=case_id, agrees=body.agrees)


def _declared(folder: Path) -> dict[str, str]:
    """Only this part of the manifest: the rest may say who the attackers of an experiment are."""
    manifest = read_json(folder / "manifest.json") or {}
    found = manifest.get("declared_sha256") or {}
    return {str(c): str(sha) for c, sha in found.items()}


def _evidence(folder: Path) -> list[Path]:
    """What the firewall read in a round: the updates, their start, and the class references."""
    files = sorted((folder / "updates").glob("*.safetensors"))
    references = folder / "reference"
    return [
        *(p for p in (folder / STARTED_FROM,) if p.is_file()),
        *(p for p in files if p.is_file()),
        *(sorted(references.glob("*.safetensors")) if references.is_dir() else ()),
    ]


# ---------------------------------------------------------------- routes, with a validator's key

router = APIRouter(prefix="/api/v1/validation", tags=["validation"])


def _p(status: int, text: str) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": Problem, "description": text}}


KEY = _p(401, "The key of the validator is wrong or was withdrawn (unknown-validator-key).")


def _svc(request: Request) -> ValidationService:
    svc: ValidationService = request.app.state.validation
    return svc


@router.get(
    "/cases", response_model=ValidationCases, responses=KEY, operation_id="listValidationCases"
)
def list_cases(request: Request) -> ValidationCases:
    """The reports that wait for this validator."""
    return _svc(request).cases(request.state.validator)


@router.get(
    "/cases/{case_id}/files/{path:path}",
    response_class=FileResponse,
    responses={
        **KEY,
        **_p(
            404, "The case names no such file (no-such-file), or its run is gone (run-not-found)."
        ),
        200: {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            }
        },
    },
    operation_id="getValidationFile",
)
def get_file(request: Request, case_id: CaseNumber, path: FilePath) -> FileResponse:
    return FileResponse(_svc(request).file(case_id, path), media_type="application/octet-stream")


@router.put(
    "/cases/{case_id}/vote",
    response_model=VoteOut,
    responses={
        **KEY,
        **_p(403, "The signature is not this validator's for this report (wrong-signature)."),
        **_p(409, "The case is closed (case-closed), or this validator has voted (already-voted)."),
    },
    operation_id="putValidationVote",
)
def put_vote(request: Request, case_id: CaseNumber, body: VoteIn) -> VoteOut:
    """A signature for the report, or a refusal with its reason. One vote per validator."""
    return _svc(request).vote(request.state.validator, case_id, body)
