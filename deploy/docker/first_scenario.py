"""Put one preset into an empty Studio (``make up``, ADR-024): a 40% Sybil ring, not run.

It is created through the API like any scenario, as a fast preview, so pressing Run answers in
seconds. A Studio that already has a scenario is left alone. Local mode only: a server has accounts.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request

API = "http://127.0.0.1:8000/api/v1/studio"
PRESET = "sybil-40"
BODY = {"name": "Sybil ring 40% (fast preview)", "mode": "synthetic"}


def _call(path: str, body: dict[str, str] | None = None) -> dict[str, object]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data, {"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as answer:
        out: dict[str, object] = json.load(answer)
    return out


def main() -> int:
    if _call("/scenarios")["items"]:
        return 0
    made = _call(f"/presets/{PRESET}/instantiate", BODY)
    sys.stdout.write(f"added the scenario {made['name']!r} to the Studio\n")
    return 0


if __name__ == "__main__":
    argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    ).parse_args()
    raise SystemExit(main())
