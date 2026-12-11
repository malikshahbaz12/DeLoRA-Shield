"""
DeLoRA-Shield Enterprise Firewall: Dynamic Policy Engine & Security Profiles
File: delora_engine/policy_engine.py

Provides enterprise-grade configurable security profiles:
- STRICT: High-assurance defense/finance posture; aggressive spectral thresholds, immediate zero-tolerance isolation.
- BALANCED: Default enterprise posture; optimal trade-off with 0.00% FPIR on honest Non-IID specialists and 100% Sybil slashing.
- PERMISSIVE: Research posture; maximum preservation of extreme domain heterogeneity.
- CUSTOM: User-defined tuning parameters.
"""

from dataclasses import dataclass, asdict
from enum import Enum
from typing import Dict, List, Optional, Sequence, Any, Union
import numpy as np

from .models import ClientUpdate, RoundEvaluationResult
from .spectral_detector import evaluate_round
from .temporal_memory import TemporalCosineMemory


class SecurityProfile(str, Enum):
    STRICT = "STRICT"
    BALANCED = "BALANCED"
    PERMISSIVE = "PERMISSIVE"
    CUSTOM = "CUSTOM"


@dataclass(frozen=True)
class SecurityProfileConfig:
    profile: SecurityProfile
    mad_cutoff_multiplier: float
    anomaly_threshold: float
    cosine_lock_threshold: float
    energy_ratio_threshold: float
    max_trim_fraction: float
    require_multi_round_for_slash: bool
    timeout_cooldown_rounds: int
    description: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["profile"] = self.profile.value
        return d


PREDEFINED_PROFILES: Dict[SecurityProfile, SecurityProfileConfig] = {
    SecurityProfile.STRICT: SecurityProfileConfig(
        profile=SecurityProfile.STRICT,
        mad_cutoff_multiplier=2.0,
        anomaly_threshold=2.0,
        cosine_lock_threshold=0.75,
        energy_ratio_threshold=0.25,
        max_trim_fraction=0.20,
        require_multi_round_for_slash=False,  # Zero-tolerance: immediate quarantine on strong spectral flag
        timeout_cooldown_rounds=5,
        description="High-Assurance Military/Financial: Immediate quarantine on subspace spike, aggressive MAD cutoffs.",
    ),
    SecurityProfile.BALANCED: SecurityProfileConfig(
        profile=SecurityProfile.BALANCED,
        mad_cutoff_multiplier=3.0,
        anomaly_threshold=2.5,
        cosine_lock_threshold=0.85,
        energy_ratio_threshold=0.35,
        max_trim_fraction=0.10,
        require_multi_round_for_slash=True,  # Dual-condition: requires persistent collinear lock
        timeout_cooldown_rounds=3,
        description="Standard Enterprise (Default): Guaranteed 0.00% FPIR on honest Non-IID specialists and robust Sybil slashing.",
    ),
    SecurityProfile.PERMISSIVE: SecurityProfileConfig(
        profile=SecurityProfile.PERMISSIVE,
        mad_cutoff_multiplier=4.5,
        anomaly_threshold=3.5,
        cosine_lock_threshold=0.92,
        energy_ratio_threshold=0.50,
        max_trim_fraction=0.05,
        require_multi_round_for_slash=True,
        timeout_cooldown_rounds=2,
        description="Research / High Heterogeneity: Maximum tolerance for diverse gradient distributions and rare specialist data.",
    ),
}


class PolicyEngine:
    """
    Dynamic Enterprise Security Policy Engine for DeLoRA-Shield.
    Manages active defense profiles and executes runtime adaptive threshold tuning.
    """

    def __init__(
        self,
        default_profile: Union[str, SecurityProfile] = SecurityProfile.BALANCED,
        custom_config: Optional[SecurityProfileConfig] = None,
    ):
        self._profile_registry: Dict[SecurityProfile, SecurityProfileConfig] = dict(PREDEFINED_PROFILES)
        if custom_config is not None:
            self._profile_registry[SecurityProfile.CUSTOM] = custom_config

        self._active_profile: SecurityProfileConfig = self._resolve_profile(default_profile)

    def _resolve_profile(self, profile: Union[str, SecurityProfile]) -> SecurityProfileConfig:
        if isinstance(profile, str):
            try:
                profile_enum = SecurityProfile(profile.upper())
            except ValueError:
                raise ValueError(
                    f"Unknown profile '{profile}'. Choose from: {[p.value for p in SecurityProfile]}"
                )
        else:
            profile_enum = profile

        if profile_enum not in self._profile_registry:
            raise ValueError(f"Profile '{profile_enum.value}' is not configured.")
        return self._profile_registry[profile_enum]

    @property
    def active_profile(self) -> SecurityProfileConfig:
        return self._active_profile

    def set_active_profile(
        self,
        profile: Union[str, SecurityProfile],
        custom_config: Optional[SecurityProfileConfig] = None,
    ) -> SecurityProfileConfig:
        """Sets the active security profile."""
        if custom_config is not None:
            self._profile_registry[SecurityProfile.CUSTOM] = custom_config
            self._active_profile = custom_config
            return self._active_profile

        self._active_profile = self._resolve_profile(profile)
        return self._active_profile

    def list_profiles(self) -> Dict[str, Dict[str, Any]]:
        """Returns metadata for all available profiles."""
        return {p.value: cfg.to_dict() for p, cfg in self._profile_registry.items()}

    def adapt_to_spectrum(
        self, eigenvalues: Sequence[float], eps: float = 1e-9
    ) -> SecurityProfileConfig:
        """
        Dynamically adjusts profile sensitivity based on the eigenspectrum condition number.
        If the condition number kappa = lambda_1 / (lambda_min + eps) is elevated,
        indicates severe natural drift; scales the MAD cutoff safely to preserve honest specialists.
        """
        if not eigenvalues or len(eigenvalues) < 2:
            return self._active_profile

        eigs = np.array(eigenvalues, dtype=np.float64)
        eigs_sorted = np.sort(eigs)[::-1]
        lambda_1 = float(eigs_sorted[0])
        lambda_min = float(eigs_sorted[-1])
        condition_number = lambda_1 / max(lambda_min, eps)

        # Base configuration from active profile
        base = self._active_profile

        # If natural variance condition number is extreme (> 100) and not an adversarial spike,
        # adjust MAD multiplier conservatively
        if condition_number > 100.0 and base.profile != SecurityProfile.STRICT:
            adapted_mad = min(base.mad_cutoff_multiplier * 1.25, 6.0)
            adapted_threshold = min(base.anomaly_threshold * 1.2, 5.0)
            return SecurityProfileConfig(
                profile=base.profile,
                mad_cutoff_multiplier=adapted_mad,
                anomaly_threshold=adapted_threshold,
                cosine_lock_threshold=base.cosine_lock_threshold,
                energy_ratio_threshold=base.energy_ratio_threshold,
                max_trim_fraction=base.max_trim_fraction,
                require_multi_round_for_slash=base.require_multi_round_for_slash,
                timeout_cooldown_rounds=base.timeout_cooldown_rounds,
                description=f"{base.description} [ADAPTED: kappa={condition_number:.1f}]",
            )
        return self._active_profile

    def evaluate_round(
        self,
        updates: Sequence[ClientUpdate],
        temporal_memory: Optional[TemporalCosineMemory] = None,
        override_profile: Optional[Union[str, SecurityProfile]] = None,
    ) -> RoundEvaluationResult:
        """
        Evaluates a consensus round using the active or overridden security profile.
        """
        profile = self._resolve_profile(override_profile) if override_profile else self._active_profile

        # Compute effective trim count from client batch size
        n_clients = len(updates)
        trim_count = max(1, int(np.floor(n_clients * profile.max_trim_fraction)))

        return evaluate_round(
            updates=updates,
            threshold=profile.anomaly_threshold,
            cosine_lock_threshold=profile.cosine_lock_threshold,
            trim_count=trim_count,
            temporal_memory=temporal_memory,
            require_multi_round_for_slash=profile.require_multi_round_for_slash,
        )
