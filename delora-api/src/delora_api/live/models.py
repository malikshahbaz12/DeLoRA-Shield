"""Request and response models of live runs (ADR-023)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from delora_api.inputs import PlainName
from delora_api.schemas import ModelSource

LiveStatus = Literal["preparing", "open", "judging", "finished", "stopped", "failed"]
LiveModel = Literal["distilbert", "tinyllama"]
#: A node's name is also the name of its file, so it holds nothing a path could be made of.
NODE_NAME = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$"
MAX_NODES = 200
MAX_ROUNDS = 100
#: the contracts take 30 days at most
MAX_WINDOW_MIN = 30 * 24 * 60
ADDRESS = r"^0x[0-9a-fA-F]{40}$"
WalletState = Literal["none", "unstaked", "ready", "committed", "revealed", "missing", "slashed"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LiveRunIn(_M):
    name: PlainName
    model: LiveModel = "distilbert"
    rounds: int = Field(default=5, ge=1, le=MAX_ROUNDS)
    min_nodes: int | None = Field(
        default=None,
        ge=1,
        le=MAX_NODES,
        description="A round is not judged with fewer updates. Default and least: what Stage 1 of "
        "the policy needs, because fewer updates would only be checked for their format.",
    )
    close_when_all_sent: bool = Field(
        default=True, description="Judge a round as soon as every node has sent its update."
    )
    own_wallets: bool = Field(
        default=False,
        description="Every node holds its own wallet and stake, commits and reveals itself "
        "(ADR-025). Needs a running bridge. The windows on the chain then close a round.",
    )
    commit_minutes: int = Field(
        default=60,
        ge=1,
        le=MAX_WINDOW_MIN,
        description="With own_wallets: time to train and commit. The slowest node must fit in.",
    )
    reveal_minutes: int = Field(
        default=15,
        ge=1,
        le=MAX_WINDOW_MIN,
        description="With own_wallets: time to reveal after that.",
    )


class LiveNodeIn(_M):
    node_id: str = Field(pattern=NODE_NAME, description="The name the console shows for the node.")


class NodeWallet(_M):
    """A node's own wallet, by the events the bridge has confirmed."""

    address: str | None = Field(description="Null until the node has proven one.")
    stake: str | None = Field(description="DLORA in the vault.")
    state: WalletState = Field(
        description="none: no wallet yet; unstaked: less than the minimum; ready; then what it did "
        "in the open round: committed, revealed or missing; slashed: out for good."
    )


class LiveChain(_M):
    """The present round of a run with own_wallets, on the chain."""

    chain_id: int
    coordinator: str
    minimum_stake: str = Field(description="DLORA")
    number: int | None = Field(description="The round's number there; null before it is opened.")
    commit_deadline_utc: str | None
    reveal_deadline_utc: str | None
    ready: int = Field(description="Nodes with a wallet and enough stake.")
    committed: int
    revealed: int


class LiveNodeOut(_M):
    node_id: str
    created_utc: str
    last_seen_utc: str | None = Field(
        description="Last time the node's program asked for its task."
    )
    revoked: bool
    sent: bool = Field(description="Its update for the current round has arrived.")
    received_utc: str | None = Field(description="When that update arrived.")
    n_samples: int | None = Field(description="Training examples, as the node says.")
    train_seconds: float | None = Field(description="Training time, as the node says.")
    update_sha256: str | None
    rounds_sent: int = Field(description="Rounds of this run the node has sent an update for.")
    wallet: NodeWallet | None = Field(description="Null when the run uses no wallets of its nodes.")


class LiveRunSummary(_M):
    id: str
    name: str
    model: LiveModel
    status: LiveStatus
    experiment_id: str = Field(description="The run's id on every other page.")
    rounds: int
    current_round: int = Field(description="0-based; equals rounds when the run is finished.")
    min_nodes: int
    close_when_all_sent: bool
    nodes: int = Field(description="Nodes whose key is valid.")
    sent: int = Field(description="Updates that have arrived for the current round.")
    policy_version: str
    detects: bool = Field(
        description="False for a measurement policy: it computes every score but its thresholds "
        "can never be passed, so every valid update is merged."
    )
    own_wallets: bool
    chain: LiveChain | None = Field(description="Null unless own_wallets.")
    error: str | None
    created_utc: str
    updated_utc: str


class LiveRunDetail(LiveRunSummary):
    items: list[LiveNodeOut] = Field(description="The nodes, by name.")


class LiveRunList(_M):
    items: list[LiveRunSummary]


class LiveNodeKey(_M):
    """The answer to adding a node: the only time its key is sent."""

    id: str = Field(description="The node's name.")
    run_id: str
    key: str = Field(description="Shown once. The server keeps only its sha256.")


# ---------------------------------------------------------------- what a node is told


class NodeFile(_M):
    sha256: str
    size_bytes: int


class NodeChain(_M):
    """What a node with its own wallet compares with the chain. It trusts none of it: the
    coordinator's address must be the one its owner gave it, and the rest is read there."""

    chain_id: int
    coordinator: str
    wallet: str | None = Field(description="The address this node has proven, or null.")
    chain_run_id: str = Field(description="How the run is called on the chain.")
    round_number: int | None


class NodeWalletIn(_M):
    address: str = Field(pattern=ADDRESS)
    signature: str = Field(
        pattern=r"^0x[0-9a-fA-F]{130}$",
        description="EIP-712 signature over run, node and address (ADR-025).",
    )


class NodeTask(_M):
    """What a node's program needs to know. It holds no verdict and nothing about other nodes."""

    run_id: str
    run_name: str
    node_id: str
    status: LiveStatus
    round_id: str | None = Field(description="The round that is open; null while none is.")
    sent: bool = Field(description="This node's update for that round has arrived.")
    model: ModelSource
    labels: list[str] = Field(description="Meaning of label 0, 1, … in the node's own data.")
    lora: dict[str, Any]
    train: dict[str, Any]
    adapter: NodeFile | None = Field(description="The model to start from.")
    head: NodeFile | None = Field(description="Frozen classifier head; null for TinyLlama.")
    max_update_bytes: int
    chain: NodeChain | None = Field(description="Null when the run uses no wallets of its nodes.")


class NodeReceipt(_M):
    run_id: str
    round_id: str
    node_id: str
    sha256: str
    received_utc: str
