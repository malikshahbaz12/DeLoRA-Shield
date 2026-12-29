"""Fail when an OWASP ZAP JSON report (zap-baseline.py -J) holds a High risk alert (I-33).

    python scripts/zap_no_high.py zap-report.json

Prints every alert with its risk and count, then exits 1 if any has riskcode 3 (High).
Medium and lower are reported, not fatal; docs/security/THREAT_MODEL_CONSOLE.md lists the ones
accepted and why.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(path: str) -> int:
    report = json.loads(Path(path).read_text(encoding="utf-8"))
    high = 0
    for site in report.get("site", []):
        for alert in site.get("alerts", []):
            risk = int(alert.get("riskcode", 0))
            count = len(alert.get("instances", []))
            print(f"[{alert.get('riskdesc', risk)}] {alert.get('name')} ({count} instances)")
            high += risk >= 3
    print(f"High alerts: {high}")
    return 1 if high else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("report", help="the JSON report of the scan")
    raise SystemExit(main(ap.parse_args().report))
