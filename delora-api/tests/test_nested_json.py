"""A request of nested brackets, which anybody can send to the sign-in, is refused like any other
request that is no JSON. It used to end the API: ``py_ecc`` had switched off Python's guard."""

from __future__ import annotations

import subprocess
import sys

ASK = """
from fastapi.testclient import TestClient
from delora_api.app import create_app
from delora_api.settings import Settings

client = TestClient(create_app(Settings()), base_url="http://localhost")
answer = client.post(
    "/api/v1/auth/login",
    content=b"[" * 200_000,
    headers={"content-type": "application/json", "origin": "http://localhost"},
)
print(answer.status_code, answer.headers["content-type"])
"""


def test_nested_brackets_are_refused_and_the_api_goes_on(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.setenv("DELORA_API_RUNS_DIR", str(tmp_path))
    done = subprocess.run([sys.executable, "-c", ASK], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr[-600:]
    assert done.stdout.split() == ["400", "application/problem+json"]
