"""Which model real Lab and Studio runs train, and whether this host can train it (P1-07).

Real-mode runs use the model of ``DELORA_LAB_REAL_CONFIG``. A model that needs a GPU (ADR-018
host rule, ``ModelSpec.gpu_required``) is refused with ``422 model-needs-gpu`` on a host without
CUDA, before a job is queued; its runs are produced on a GPU machine and imported.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from delora_api.problems import ProblemError
from delora_api.settings import Settings
from delora_common.hosts import gpu_refusal, live_training_available


def live_model(settings: Settings) -> str:
    """Registry key of the model real-mode runs train (default distilbert)."""
    path = Path(settings.LAB_REAL_CONFIG).expanduser()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return str((raw or {}).get("model", "distilbert"))


def require_live_model(settings: Settings, *, cuda: bool | None = None) -> None:
    """Raise ``422 model-needs-gpu`` when this host cannot train the real-mode model."""
    model = live_model(settings)
    if not live_training_available(model, cuda=cuda):
        raise ProblemError(422, "model-needs-gpu", gpu_refusal(model))
