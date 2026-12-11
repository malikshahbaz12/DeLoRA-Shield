"""
DeLoRA-Shield Enterprise SIEM & Syslog Logger
File: delora-engine/api/siem_logger.py

Formats and exports structured security events conforming to:
- HP/ArcSight Common Event Format (CEF)
- RFC 5424 Syslog standard
Designed for direct forwarding to Splunk, Datadog, Elastic Security, and Sentinel.
"""

import os
import time
from typing import Dict, Any, Optional

CEF_LOG_PATH = "artifacts/logs/delora_security_events.cef"


def emit_cef_event(
    event_id: str,
    event_name: str,
    severity: int,
    extensions: Dict[str, Any],
    log_file: str = CEF_LOG_PATH,
) -> str:
    """
    Constructs a CEF standard log line:
    CEF:Version|Device Vendor|Device Product|Device Version|Device Event Class ID|Name|Severity|Extension
    """
    version = "0"
    device_vendor = "DeLoRA-Shield"
    device_product = "TensorFirewall"
    device_version = "2.0.0"

    ext_parts = []
    for k, v in extensions.items():
        if isinstance(v, float):
            ext_parts.append(f"{k}={v:.4f}")
        else:
            clean_val = str(v).replace("\\", "\\\\").replace("=", "\\=")
            ext_parts.append(f"{k}={clean_val}")

    extension_str = " ".join(ext_parts)
    cef_line = (
        f"CEF:{version}|{device_vendor}|{device_product}|{device_version}|"
        f"{event_id}|{event_name}|{severity}|{extension_str}"
    )

    try:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(cef_line + "\n")
    except Exception:
        pass

    return cef_line


def log_quarantine_incursion(
    client_id: str,
    round_id: int,
    dominant_eig: float,
    mad_threshold: float,
    combined_score: float,
    max_pairwise_cosine: float,
    reason: str,
) -> str:
    """Emits high-severity CEF event (Severity 8) when Sybil attack is blocked."""
    extensions = {
        "src": client_id,
        "cn1": round_id,
        "cn1Label": "RoundID",
        "cfp1": dominant_eig,
        "cfp1Label": "DominantEigenvalue",
        "cfp2": mad_threshold,
        "cfp2Label": "DynamicMADThreshold",
        "cfp3": combined_score,
        "cfp3Label": "AnomalyScore",
        "cfp4": max_pairwise_cosine,
        "cfp4Label": "CollinearCosine",
        "msg": reason,
        "act": "QUARANTINE_AND_SLASH",
    }
    return emit_cef_event(
        event_id="QUARANTINE_TRIGGERED",
        event_name="Coordinated Sybil Incursion Quarantined",
        severity=8,
        extensions=extensions,
    )


def log_non_iid_preservation(
    client_id: str,
    round_id: int,
    combined_score: float,
    max_pairwise_cosine: float,
) -> str:
    """Emits informational/medium CEF event (Severity 3) when Non-IID specialist is protected."""
    extensions = {
        "src": client_id,
        "cn1": round_id,
        "cn1Label": "RoundID",
        "cfp1": combined_score,
        "cfp1Label": "AnomalyScore",
        "cfp2": max_pairwise_cosine,
        "cfp2Label": "CollinearCosine",
        "act": "NON_IID_PRESERVED_NO_SLASH",
        "msg": "High spectral projection without directional locking: honest specialist preserved.",
    }
    return emit_cef_event(
        event_id="NON_IID_PRESERVED",
        event_name="Honest Specialist Preserved from Slashing",
        severity=3,
        extensions=extensions,
    )
