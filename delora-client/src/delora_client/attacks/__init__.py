"""Attack library (FR-4): registry name -> attack class."""

from __future__ import annotations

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


def make_attack(settings: AttackSettings) -> Attack:
    """Instantiate the attack named in ``settings``."""
    try:
        return ATTACKS[settings.name](settings)
    except KeyError:
        raise KeyError(f"unknown attack {settings.name!r}; known: {sorted(ATTACKS)}") from None


__all__ = ["ATTACKS", "Attack", "BackdoorAttack", "NoiseAttack", "SignFlipAttack", "make_attack"]
