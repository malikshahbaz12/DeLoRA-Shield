"""Which open-source model and data set a round started from, as its manifest says."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from delora_api.schemas import DatasetSource, ModelSource
from delora_common.registry import get_spec


def mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, dict) else {}


def text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def model_source(manifest: Mapping[str, Any]) -> ModelSource | None:
    recorded = mapping(manifest.get("sources")).get("model")
    if isinstance(recorded, dict):
        return ModelSource.model_validate({k: recorded.get(k) for k in ModelSource.model_fields})
    if manifest.get("mode") == "synthetic":
        return None  # its model_spec only gives the shapes of the generated updates
    name = mapping(manifest.get("config")).get("model") or manifest.get("model_spec")
    try:
        spec = get_spec(str(name))
    except KeyError:
        return None
    return ModelSource(name=spec.name, hf_id=spec.hf_id, revision=None, weights_sha256=None)


def dataset_source(manifest: Mapping[str, Any]) -> DatasetSource | None:
    recorded = mapping(mapping(manifest.get("sources")).get("dataset"))
    config = mapping(mapping(manifest.get("config")).get("data"))
    hf_id = text(recorded.get("hf_id")) or text(config.get("dataset"))
    if hf_id is None:
        return None
    return DatasetSource(hf_id=hf_id, revision=text(recorded.get("revision")))
