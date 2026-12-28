import json

import httpx
import pytest
from conftest import ingest
from test_analysis import pick

from backend import groq
from backend import selection as ai
from backend.analysis import Options
from backend.core import project
from backend.queue import Wait
from scripts.selection_examples import QA, units


@pytest.fixture
def mock(client, source, monkeypatch):
    p = project(ingest(client, source).split("/")[-1])
    calls = []
    replies = []
    for k, v in dict(
        GROQ_API_KEY="fake-only",
        GROQ_FREE_TIER_CONFIRMED="true",
        GEMINI_MAX_REQUESTS_PER_DAY="200",
        GEMINI_MAX_REQUESTS_PER_MINUTE="200",
        GEMINI_MAX_RETRY_ATTEMPTS="3",
    ).items():
        monkeypatch.setitem(ai.config, k, v)

    def post(self, r):
        assert str(r.url) == groq.URL and r.method == "POST"
        calls.append(json.loads(r.content))
        assert r.headers["authorization"] == "Bearer fake-only"
        reply = replies.pop(0)
        if reply == "network":
            raise httpx.ConnectError("private")
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": "private"}, request=r)
        return httpx.Response(
            200,
            json=dict(
                model=groq.MODEL,
                usage=dict(total_tokens=92),
                choices=[dict(finish_reason="stop", message=dict(role="assistant", content=reply))],
            ),
            request=r,
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", post)
    monkeypatch.setattr(ai, "generate", lambda *_: pytest.fail("Gemini fallback"))
    return p, calls, replies


def response(**kwargs):
    return json.dumps({"candidates": [{**pick(), "last": 2, **kwargs}]})


def run(p, campaign=None):
    r = {"sentences": units(QA)}
    ai.discover(
        p,
        Options(provider="groq", consent=True, refine=True),
        dict(profile=ai.BASE, campaign=campaign),
        r,
        lambda *_: None,
        lambda: None,
    )
    return r


def ledger(pid):
    with ai.db() as c:
        return [
            tuple(row)
            for row in c.execute(
                "SELECT model,status,tokens FROM requests WHERE project=? ORDER BY rowid", (pid,)
            )
        ]


def test_selection(mock, monkeypatch):
    p, calls, replies = mock
    replies.extend([response(), response(), response()])
    for _ in range(2):
        item = run(p, {"instructions": "private", "topics": "camera"})["candidates"][0]
        assert item["provider"] == "groq" and item["prompt"] == "refine_v2" and item["topic_matches"]
    assert len(calls) == 2 and ledger(p["id"]) == [(groq.MODEL, "ok", 92)] * 2
    assert "private" not in json.dumps(calls)
    schema = calls[0]["response_format"]["json_schema"]
    assert schema["strict"] and "title" in schema["schema"]["$defs"]["Pick"]["properties"]
    assert run(p, {"excluded": "camera"})["candidates"] == []
    monkeypatch.setitem(ai.config, "GEMINI_MAX_REQUESTS_PER_PROJECT", "3")
    with pytest.raises(Wait, match="project budget"):
        run(p)
    assert len(calls) == 3


@pytest.mark.parametrize(
    "reply,status",
    [
        (429, "429"),
        (503, "503"),
        (401, "401"),
        ("network", "network"),
        ("private", "invalid"),
        (response(evidence=[88]), "invalid"),
    ],
)
def test_failure(mock, reply, status):
    p, calls, replies = mock
    replies.append(reply)
    with pytest.raises(Wait) as err:
        run(p)
    assert err.value.args[0] == ("WAITING_FOR_QUOTA" if reply == 429 else "WAITING_FOR_INPUT")
    assert len(calls) == 1 and "private" not in str(err.value)
    assert ledger(p["id"]) == [(groq.MODEL, status, 92 if status == "invalid" else None)]


def test_consent(mock, client, monkeypatch):
    p, calls, _ = mock
    for body in [
        dict(provider="local", consent=True),
        dict(provider="groq"),
        dict(provider="groq", consent=True, images=True),
    ]:
        assert client.post("/api/v1/projects/" + p["id"] + "/analyze", json=body).status_code == 422
    monkeypatch.setitem(ai.config, "GROQ_FREE_TIER_CONFIRMED", "false")
    with pytest.raises(Wait, match="FREE_TIER"):
        run(p)
    assert not calls and not ledger(p["id"])


def test_single_probe(mock):
    probe = pytest.importorskip(
        "scripts.groq_probe",
        reason="Private diagnostic excluded from source ZIP",
        exc_type=ModuleNotFoundError,
    ).probe

    _, calls, replies = mock
    assert "Offline" in probe() and not calls
    replies.append(response())
    assert "1 qualified" in probe(True)
    assert "Cached" in probe(True)
    assert len(calls) == 1
