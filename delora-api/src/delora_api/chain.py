"""GET /chain/status (IF-API-15). Reads the settings and the database: no RPC call, no signing, no
keys.

The contracts come from the settings when they name some, else from the bridge, which wrote down
those it saw last (:mod:`delora_api.settlement`). ``not_deployed`` when neither knows any.
``simulated`` only when DELORA_CHAIN_SIMULATED=1; the console then watermarks every chain view, and
nothing of a real chain is mixed in.
"""

from __future__ import annotations

from collections.abc import Mapping

from delora_api import settlement
from delora_api.db import Database
from delora_api.schemas import ChainMode, ChainStatus
from delora_api.settings import Settings

MILESTONE = "M5"
NETWORKS = {
    31337: ("anvil", "Anvil (local)", None),
    421614: ("sepolia", "Arbitrum Sepolia", "https://sepolia.arbiscan.io"),
}


def status(s: Settings, db: Database | None = None) -> ChainStatus:
    """``db`` None: from the settings alone."""
    net = NETWORKS.get(s.CHAIN_ID or -1)
    if s.CHAIN_SIMULATED:
        return ChainStatus(
            mode="simulated",
            network=net[1] if net else None,
            chain_id=s.CHAIN_ID,
            contracts=dict(s.CHAIN_CONTRACTS),
            reporter=s.CHAIN_REPORTER,
            explorer_url=None,
            simulated=True,
            milestone=MILESTONE,
        )
    seen = None if db is None else settlement.latest(db)
    bridge = None if db is None else settlement.bridge(db)
    configured = bool(s.CHAIN_RPC_URL and s.CHAIN_CONTRACTS and net is not None)
    chain_id, contracts, reporter = s.CHAIN_ID, dict(s.CHAIN_CONTRACTS), s.CHAIN_REPORTER
    if seen is not None:
        if not configured:
            chain_id, contracts = seen.chain_id, dict(seen.contracts)
            reporter, net = seen.roles["reporter"], NETWORKS.get(seen.chain_id)
        elif seen.chain_id != chain_id or not _same(seen.contracts, contracts):
            seen = None  # the settings name other contracts: the rules of these are not known
    if (not configured and seen is None) or net is None:
        return ChainStatus(
            mode="not_deployed",
            network=None,
            chain_id=None,
            contracts={},
            reporter=None,
            explorer_url=None,
            simulated=False,
            milestone=MILESTONE,
            bridge=bridge,
        )
    mode: ChainMode = net[0]  # type: ignore[assignment]
    return ChainStatus(
        mode=mode,
        network=net[1],
        chain_id=chain_id,
        contracts=contracts,
        reporter=reporter,
        explorer_url=net[2],
        simulated=False,
        milestone=MILESTONE,
        bridge=bridge,
        rules=None if seen is None else settlement.rules(seen),
    )


def _same(a: Mapping[str, str], b: Mapping[str, str]) -> bool:
    """The same addresses under the same names; both are written in more than one way."""
    mine = {k.lower(): v.lower() for k, v in a.items()}
    return all(mine.get(k.lower()) == v.lower() for k, v in b.items())
