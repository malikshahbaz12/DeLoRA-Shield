"""The nodes' own wallets (ADR-025): what the chain says about them, from the events the bridge has
confirmed. Nothing here asks a chain or holds a key."""

from __future__ import annotations

from dataclasses import dataclass, field

from eth_account import Account
from eth_account.messages import encode_typed_data
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session

from delora_api import settlement
from delora_api.db.models import ChainDeployment, ChainEvent, ChainRound, LiveNode, LiveRun
from delora_common.node_wallet import wallet_message

COORDINATOR = "RoundCoordinator"
_STATE = {
    "CommitmentRecorded": "committed",
    "UpdateRevealed": "revealed",
    "MissingRevealMarked": "missing",
}


def signer(
    chain_id: int, coordinator: str, run_id: str, node_id: str, address: str, signature: str
) -> str | None:
    """The address that signed; None for something that is no signature."""
    try:
        message = encode_typed_data(
            full_message=wallet_message(chain_id, coordinator, run_id, node_id, address)
        )
        return str(Account.recover_message(message, signature=signature))
    except Exception:  # eth-account has many kinds of refusal, and all mean the same here
        return None


@dataclass
class ChainView:
    """One round of a run on the chain, and what its nodes have staked."""

    deployment: ChainDeployment
    round: ChainRound | None
    #: address -> stake in wei
    stakes: dict[str, int] = field(default_factory=dict)
    slashed: set[str] = field(default_factory=set)
    #: address -> committed | revealed | missing, in this round
    states: dict[str, str] = field(default_factory=dict)
    #: address -> sha256 it revealed in this round
    revealed: dict[str, str] = field(default_factory=dict)

    @property
    def minimum(self) -> int:
        return int(self.deployment.parameters["minimum_stake_wei"])


def view(s: Session, run: LiveRun, chain_run_id: str, round_id: str) -> ChainView | None:
    """None when the run uses no wallets of its nodes, or its contracts are gone."""
    if not run.own_wallets or run.deployment_id is None:
        return None
    d = s.get(ChainDeployment, run.deployment_id)
    if d is None:
        return None
    row = s.scalars(
        select(ChainRound).where(
            ChainRound.deployment_id == d.id,
            ChainRound.run_id == chain_run_id,
            ChainRound.round_id == round_id,
        )
    ).one_or_none()
    out = ChainView(d, row)
    mine = set(
        s.scalars(
            select(LiveNode.address).where(LiveNode.run_id == run.id, LiveNode.address.is_not(None))
        )
    )
    if not mine:
        return out
    wanted: ColumnElement[bool] = ChainEvent.name.in_(settlement.STAKE_EVENTS)
    if row is not None and row.chain_round_id is not None:
        in_round = ChainEvent.chain_round_id == row.chain_round_id
        wanted = or_(wanted, and_(in_round, ChainEvent.name.in_(_STATE)))
    events = s.execute(
        select(ChainEvent.name, ChainEvent.args)
        .where(ChainEvent.deployment_id == d.id, wanted, settlement.WHOM.in_(mine))
        .order_by(*settlement.IN_ORDER)
    )
    for e in events:
        address = settlement.about(e)
        if e.name in settlement.STAKE_EVENTS:
            out.stakes[address] = settlement.stake_after(e, out.stakes.get(address, 0))
            if e.name == "StakeSlashed":
                out.slashed.add(address)
        else:
            out.states[address] = _STATE[e.name]
            if e.name == "UpdateRevealed":
                out.revealed[address] = str(e.args["payloadHash"]).removeprefix("0x").lower()
    return out


def was_slashed(s: Session, deployment_id: str, address: str) -> bool:
    slashed = select(ChainEvent.id).where(
        ChainEvent.deployment_id == deployment_id,
        ChainEvent.name == "StakeSlashed",
        settlement.WHOM.in_([address]),
    )
    return s.scalar(slashed.limit(1)) is not None


def left_out(s: Session, run: LiveRun, chain_run_id: str, round_id: str) -> dict[str, str]:
    """The nodes whose update may not be judged, and why. Read when a round is judged."""
    v = view(s, run, chain_run_id, round_id)
    if v is None:
        return {}
    from delora_api.db.models import LiveUpdate

    addresses = {
        n.node_id: n.address for n in s.scalars(select(LiveNode).where(LiveNode.run_id == run.id))
    }
    out: dict[str, str] = {}
    for u in s.scalars(
        select(LiveUpdate).where(
            LiveUpdate.run_id == run.id, LiveUpdate.round_index == run.current_round
        )
    ):
        shown = v.revealed.get(addresses.get(u.node_id) or "")
        if shown is None:
            out[u.node_id] = "not revealed on the chain"
        elif shown != u.sha256:
            out[u.node_id] = "revealed another file than it sent"
    return out
