"""Host rule for models that need a GPU (ADR-018, P1-07).

A registry entry with ``gpu_required`` (tinyllama) is trained only where CUDA exists. On other
hosts its runs reach the console as imported runs (``delora-admin import-run``). Lab, Studio, the
federated runner and the experiment setup all ask this one function.
"""

from __future__ import annotations

import importlib.util

from delora_common.registry import get_spec


class HostError(RuntimeError):
    """The host cannot train this configuration (for example tinyllama without CUDA)."""


def cuda_available() -> bool:
    """True when torch is installed and sees a CUDA device (never imports torch otherwise)."""
    if importlib.util.find_spec("torch") is None:
        return False
    import torch

    return bool(torch.cuda.is_available())


def gpu_refusal(model: str) -> str:
    """The message given when ``model`` cannot be trained on this host."""
    return (
        f"{model} needs a CUDA GPU (ADR-018). Train it on the lab PC or Colab "
        "(scripts/lab_pc, notebooks/colab_federated_tinyllama.ipynb) and import the bundle with "
        "delora-admin import-run; it then appears in the console as a replay."
    )


def training_device(model: str, pref: str, *, cuda: bool | None = None) -> str:
    """Resolve ``train.device`` (auto, cpu or cuda) for ``model``; raise :class:`HostError`
    when CUDA is requested but missing, or when the model needs a GPU and none is used."""
    has_cuda = cuda_available() if cuda is None else cuda
    if pref == "cuda" and not has_cuda:
        raise HostError("train.device is 'cuda' but no CUDA device is available on this host")
    device = "cuda" if pref == "cuda" or (pref == "auto" and has_cuda) else "cpu"
    if get_spec(model).gpu_required and device != "cuda":
        raise HostError(gpu_refusal(model))
    return device


def live_training_available(model: str, *, cuda: bool | None = None) -> bool:
    """Whether Lab and Studio can train ``model`` on this host."""
    return not get_spec(model).gpu_required or (cuda_available() if cuda is None else cuda)
