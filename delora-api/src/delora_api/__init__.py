"""DeLoRA-Shield read API (Tier 4, read side): serves firewall run artifacts to the operations console."""

from importlib.metadata import PackageNotFoundError, version

from delora_common.recursion import keep_recursion_guard

keep_recursion_guard()

try:
    __version__ = version("delora-api")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0"
