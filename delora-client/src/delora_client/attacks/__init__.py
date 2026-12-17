"""Attack library (FR-4): registry name -> attack class."""

from __future__ import annotations

from typing import Any, get_args

from delora_client.attacks.adaptive import AdaptiveSybilAttack
from delora_client.attacks.backdoor import BackdoorAttack
from delora_client.attacks.base import Attack
from delora_client.attacks.noise import NoiseAttack
from delora_client.attacks.sign_flip import SignFlipAttack
from delora_common.config import AttackSettings

ATTACKS: dict[str, type[Attack]] = {
    "none": Attack,
    "backdoor": BackdoorAttack,
    "noise": NoiseAttack,
    "sign_flip": SignFlipAttack,
    "adaptive_sybil": AdaptiveSybilAttack,
}


def attack_catalog() -> list[dict[str, Any]]:
    """The registry as data (I-27, for ``GET /api/v1/capabilities``): every attack except
    ``none``, with the JSON schema of each AttackSettings field it reads (type, default, range,
    allowed values) and whether it is implemented. Metadata only; no attack behaviour."""
    props: dict[str, Any] = AttackSettings.model_json_schema()["properties"]
    selectable = set(get_args(AttackSettings.model_fields["name"].annotation))
    out: list[dict[str, Any]] = []
    for name, cls in ATTACKS.items():
        if name == "none":
            continue
        out.append(
            {
                "id": name,
                "label": cls.label,
                "description": (cls.__doc__ or "").strip().splitlines()[0],
                "implemented": cls.implemented and name in selectable,
                "milestone": cls.milestone,
                "params": [{"name": p, **props[p]} for p in cls.params],
            }
        )
    return out


def make_attack(settings: AttackSettings) -> Attack:
    """Instantiate the attack named in ``settings``."""
    try:
        return ATTACKS[settings.name](settings)
    except KeyError:
        raise KeyError(f"unknown attack {settings.name!r}; known: {sorted(ATTACKS)}") from None


__all__ = [
    "ATTACKS",
    "Attack",
    "BackdoorAttack",
    "NoiseAttack",
    "SignFlipAttack",
    "attack_catalog",
    "make_attack",
]
