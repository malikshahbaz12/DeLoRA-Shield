"""GET /chain/status (IF-API-15). Reads configuration only: no RPC call, no signing, no keys.

``not_deployed`` unless an RPC URL and contract addresses are configured (M5). ``simulated``
only when DELORA_CHAIN_SIMULATED=1; the console then watermarks every chain view.
"""

from __future__ import annotations

from delora_api.schemas import ChainMode, ChainStatus
from delora_api.settings import Settings

MILESTONE = "M5"
NETWORKS = {
    31337: ("anvil", "Anvil (local)", None),
    421614: ("sepolia", "Arbitrum Sepolia", "https://sepolia.arbiscan.io"),
}


def status(s: Settings) -> ChainStatus:
    if s.CHAIN_SIMULATED:
        net = NETWORKS.get(s.CHAIN_ID or -1)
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
    net = NETWORKS.get(s.CHAIN_ID or -1)
    if s.CHAIN_RPC_URL and s.CHAIN_CONTRACTS and net is not None:
        mode: ChainMode = net[0]  # type: ignore[assignment]
        return ChainStatus(
            mode=mode,
            network=net[1],
            chain_id=s.CHAIN_ID,
            contracts=dict(s.CHAIN_CONTRACTS),
            reporter=s.CHAIN_REPORTER,
            explorer_url=net[2],
            simulated=False,
            milestone=MILESTONE,
        )
    return ChainStatus(
        mode="not_deployed",
        network=None,
        chain_id=None,
        contracts={},
        reporter=None,
        explorer_url=None,
        simulated=False,
        milestone=MILESTONE,
    )
