"""Requests that wait at the same moment share one question to the database (auth/together.py).

The rule that makes it safe: nobody gets the answer to a question that was asked before they came.
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, update
from test_auth_i33 import V1, app, sign_in  # noqa: F401 - app is a fixture

from delora_api.auth.together import Together
from delora_api.db import User


def test_many_at_once_need_two_questions_and_each_gets_its_own_answer() -> None:
    asked: list[list[int]] = []

    def ask(keys: list[int]) -> dict[int, int]:
        asked.append(keys)
        return {k: k * k for k in keys}

    async def main() -> list[int]:
        find = Together(ask)
        first = asyncio.gather(*(find(i % 40) for i in range(100)))
        return await first

    assert asyncio.run(main()) == [(i % 40) ** 2 for i in range(100)]
    assert len(asked) <= 2 and sorted(k for keys in asked for k in keys) == list(range(40))


def test_a_question_never_grows_without_limit() -> None:
    sizes: list[int] = []

    def ask(keys: list[int]) -> dict[int, int]:
        sizes.append(len(keys))
        return dict.fromkeys(keys, 0)

    async def main() -> None:
        find = Together(ask, most=30)
        await asyncio.gather(*(find(i) for i in range(100)))

    asyncio.run(main())
    assert sizes == [30, 30, 30, 10]


def test_nobody_gets_an_answer_that_is_older_than_their_question() -> None:
    signed_in = {"anna": True}
    under_way, go_on = threading.Event(), threading.Event()

    def ask(keys: list[str]) -> dict[str, bool]:
        found = {k: signed_in[k] for k in keys}
        if not under_way.is_set():
            under_way.set()
            assert go_on.wait(5)
        return found

    async def main() -> tuple[bool, bool]:
        find = Together(ask)
        before = asyncio.create_task(find("anna"))
        await asyncio.to_thread(under_way.wait, 5)
        signed_in["anna"] = False  # she signs out while the first question is on its way
        after = asyncio.create_task(find("anna"))
        await asyncio.sleep(0)
        go_on.set()
        return await before, await after

    assert asyncio.run(main()) == (True, False)


def test_a_failure_reaches_all_who_waited_and_the_next_question_is_asked_again() -> None:
    away = [True]

    def ask(keys: list[int]) -> dict[int, str]:
        if away[0]:
            raise ConnectionError("no database")
        return dict.fromkeys(keys, "here")

    async def main() -> tuple[list[Any], str]:
        find = Together(ask)
        failed = await asyncio.gather(*(find(i) for i in range(5)), return_exceptions=True)
        away[0] = False
        return failed, await find(1)

    failed, found = asyncio.run(main())
    assert [type(e) for e in failed] == [ConnectionError] * 5
    assert found == "here"


def test_one_who_goes_away_takes_nothing_from_the_others() -> None:
    go_on = threading.Event()

    def ask(keys: list[str]) -> dict[str, str]:
        assert go_on.wait(5)
        return {k: k.upper() for k in keys}

    async def main() -> tuple[bool, str]:
        find = Together(ask)
        gone, stays = asyncio.create_task(find("a")), asyncio.create_task(find("a"))
        await asyncio.sleep(0.01)
        gone.cancel()
        await asyncio.sleep(0)
        go_on.set()
        return gone.cancelled(), await stays

    assert asyncio.run(main()) == (True, "A")


def test_each_event_loop_has_its_own_queue() -> None:
    """The tests, and a server that is started again in one process, use more than one loop."""
    find: Together[int, int] = Together(lambda keys: {k: k + 1 for k in keys})
    got: list[int] = []

    def run() -> None:
        async def main() -> list[int]:
            return [await find(i) for i in range(50)]

        got.extend(asyncio.run(main()))

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert sorted(got) == sorted(list(range(1, 51)) * 4)


def test_many_requests_of_many_people_ask_a_few_questions(app: Any, tmp_path: Path) -> None:  # noqa: F811
    auth, db = app.state.auth, app.state.db
    cookies = {}
    for name, role in (("vera", "viewer"), ("otto", "operator"), ("adam", "admin")):
        cookies[name] = sign_in(app, name, role).cookies[auth.cookie_name]
    said: list[str] = []
    event.listen(db.engine, "before_cursor_execute", lambda *a: said.append(a[2]))

    async def main() -> list[Any]:
        names = ["vera", "otto", "adam", "nobody"] * 25
        return await asyncio.gather(*(auth.who(cookies.get(n, "made-up")) for n in names))

    found = asyncio.run(main())
    assert [w and w.username for w in found] == ["vera", "otto", "adam", None] * 25
    assert len(said) <= 2, said

    client = TestClient(app, cookies={auth.cookie_name: cookies["vera"]})
    assert client.get(f"{V1}/experiments").status_code == 200
    with db.session() as s:
        s.execute(update(User).where(User.username == "vera").values(disabled=True))
    assert client.get(f"{V1}/experiments").status_code == 401, "at once"


@pytest.mark.parametrize("path", ["/experiments", "/policies"])
def test_signing_out_counts_for_the_very_next_request(app: Any, path: str) -> None:  # noqa: F811
    client = sign_in(app, "vera", "admin")
    for _ in range(3):
        assert client.get(f"{V1}{path}").status_code == 200
    copy = TestClient(app, cookies=dict(client.cookies))
    assert copy.get(f"{V1}{path}").status_code == 200
    assert client.post(f"{V1}/auth/logout").status_code == 204
    assert copy.get(f"{V1}{path}").status_code == 401
