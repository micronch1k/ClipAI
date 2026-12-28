"""Local SDK transport tests. No network, real key or user media."""

import json
import socket

import httpx2
import pytest
from conftest import ingest
from test_analysis import pick

from backend import selection as ai
from backend.analysis import Options
from backend.core import project
from backend.queue import Wait


@pytest.fixture
def wire(client, source, monkeypatch):
    p = project(ingest(client, source).split("/")[-1])
    for name, value in dict(
        API_KEY="offline",
        MODEL="gemini-3.8-flash",
        FREE_TIER_CONFIRMED="true",
        MAX_REQUESTS_PER_MINUTE="100",
        MAX_REQUESTS_PER_DAY="100",
        MAX_RETRY_ATTEMPTS="0",
    ).items():
        monkeypatch.setitem(ai.config, "GEMINI_" + name, value)
    calls = []
    responses = []

    def deny(*args, **kwargs):
        pytest.fail("Network access blocked")

    def reply(self, req):
        assert req.method == "POST" and req.url.host == "generativelanguage.googleapis.com"
        assert req.url.path == "/v1/models/gemini-3.8-flash:generateContent"
        calls.append(json.loads(req.content))
        assert responses, "Unexpected SDK request"
        status, body = responses.pop(0)
        return httpx2.Response(status, request=req, json=body)

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", reply)

    def ledger():
        with ai.db() as c:
            return [
                tuple(r)
                for r in c.execute(
                    "SELECT status,tokens FROM requests WHERE project=? ORDER BY rowid", (p["id"],)
                )
            ]

    return p, calls, responses, ledger


def completion(data, finish="STOP"):
    return 200, dict(
        candidates=[
            dict(content=dict(role="model", parts=[dict(text=json.dumps(data))]), finishReason=finish)
        ],
        usageMetadata=dict(totalTokenCount=81),
    )


def sentences():
    return [dict(id=i, start=i * 1000, end=(i + 1) * 1000, text=f"Sentence {i}.") for i in range(4)]


def test_selection_resume_after_unavailable(wire, monkeypatch):
    p, calls, responses, ledger = wire
    monkeypatch.setattr(ai, "windows", lambda rows, budget: [rows[:3], rows[1:]])
    opts = Options(consent=True, minimum=1, audience="learners")
    args = dict(profile=ai.BASE, campaign={"disclosure": "Keep qualifications"})
    result = {"sentences": sentences()}

    def run():
        ai.discover(p, opts, args, result, lambda *_: None, lambda: None)

    responses.extend(
        [completion({"candidates": [pick()]}), (503, {"error": {"code": 503, "status": "UNAVAILABLE"}})]
    )
    with pytest.raises(Wait, match="503"):
        run()
    assert result["coverage"] == [1, 2]
    candidate = result["candidates"][0]
    assert (candidate["start"], candidate["end"], candidate["evidence_text"]) == (
        0,
        2000,
        ["Sentence 1."],
    )
    assert candidate["status"] == "NEEDS_REVIEW"
    assert ledger() == [("ok", 81), ("503", None)]
    assert len(calls) == 2
    config = calls[0]["generationConfig"]
    assert config["maxOutputTokens"] == 4096
    assert calls[0]["systemInstruction"]["parts"][0]["text"]
    assert len(calls[0]["contents"]) == 1
    assert list(calls[0]["contents"][0]["parts"][0]) == ["text"]
    assert config["responseJsonSchema"] == ai.Response.model_json_schema()
    assert config["responseMimeType"] == "application/json"
    payload = json.loads(calls[0]["contents"][0]["parts"][0]["text"])
    assert payload["audience"] == "learners" and payload["campaign"] == args["campaign"]
    responses.append(completion({"candidates": []}))
    run()
    assert calls[1] == calls[2] and len(calls) == 3
    assert result["coverage"] == [2, 2] and result["candidates"] == [candidate]
    assert ledger() == [("ok", 81), ("503", None), ("ok", 81)]


@pytest.mark.parametrize(
    "data",
    [
        {"candidates": [dict(pick(), misleading="no", incomplete=0)]},
        {"candidates": [], "unrecognized": True},
        {"candidates": [dict(pick(), evidence=[9])]},
    ],
)
def test_invalid_selection_is_not_cached(wire, data):
    p, calls, responses, ledger = wire
    responses.append(completion(data))
    payload = {"sentences": sentences()}
    with pytest.raises(Wait, match="Invalid structured response"):
        ai.request(p, "select", payload, [], lambda *_: None)
    assert ledger() == [("invalid", 81)]
    key = ai.request_inputs(p, "select", payload, [])[3]
    assert not (ai.DATA / p["id"] / (key + ".json")).exists()


def test_incomplete_usage_accounted_once(wire):
    p, calls, responses, ledger = wire
    responses.append(completion({"candidates": []}, finish="MAX_TOKENS"))
    with pytest.raises(Wait, match="incomplete"):
        ai.request(p, "select", {"sentences": sentences()}, [], lambda *_: None)
    assert ledger() == [("blocked", 81)]
    assert len(calls) == 1


def test_cache_and_permanent_project_budget(wire, monkeypatch):
    p, calls, responses, ledger = wire
    monkeypatch.setitem(ai.config, "GEMINI_MAX_REQUESTS_PER_PROJECT", "1")
    payload = {"sentences": sentences()}
    responses.append(completion({"candidates": [pick(), dict(pick(), evidence=[9])]}))

    def select(data):
        return ai.request(p, "select", data, [], lambda *_: None)

    assert select(payload) == select(payload) == [pick()]
    assert ledger() == [("partial", 81)]
    with pytest.raises(Wait, match="does not reset"):
        select({**payload, "audience": "other"})
    key = ai.request_inputs(p, "select", payload, [])[3]
    ai.atomic(ai.DATA / p["id"] / (key + ".json"), [dict(pick(), anchor=100)])
    with pytest.raises(Wait, match="Invalid cached"):
        select(payload)
    assert len(calls) == 1 and ledger() == [("partial", 81)]


@pytest.mark.parametrize("provider", ["gemini", "groq"])
def test_unavailable_keeps_offline_results_and_allows_regeneration(
    client, tmp_path, monkeypatch, provider
):
    import numpy as np
    from conftest import fixture
    from google.genai.errors import ServerError
    from test_media import wait

    from backend import analysis
    from scripts.selection_examples import QA

    path = ingest(client, fixture(tmp_path / "offline.mp4", duration=15, audio=True))
    words = []
    for i, sentence in enumerate(QA):
        pieces = sentence.split()
        for j, text in enumerate(pieces):
            words.append(
                dict(
                    start=i * 5000 + j * 5000 // len(pieces),
                    end=i * 5000 + (j + 1) * 5000 // len(pieces),
                    text=text,
                    word=True,
                    confidence=0.95,
                )
            )
    monkeypatch.setattr(analysis, "audio", lambda *_: np.ones(240000))
    monkeypatch.setattr(analysis, "load_model", lambda *_: object())
    monkeypatch.setattr(analysis, "recognize", lambda *_: (words, "en"))
    for key, value in dict(
        API_KEY="offline",
        MODEL="fixture",
        FREE_TIER_CONFIRMED="true",
        MAX_REQUESTS_PER_MINUTE="1000",
        MAX_REQUESTS_PER_DAY="1000",
        MAX_RETRY_ATTEMPTS="0",
    ).items():
        monkeypatch.setitem(ai.config, "GEMINI_" + key, value)
    calls = []

    def unavailable(*args):
        calls.append(1)
        raise ServerError(503, {"error": {"status": "UNAVAILABLE"}})

    if provider == "groq":
        monkeypatch.setitem(ai.config, "GROQ_API_KEY", "offline")
        monkeypatch.setitem(ai.config, "GROQ_FREE_TIER_CONFIRMED", "true")
        monkeypatch.setattr(ai.groq, "generate", unavailable)
        monkeypatch.setattr(ai, "generate", lambda *_: pytest.fail("Unexpected Gemini fallback"))
    else:
        monkeypatch.setattr(ai, "generate", unavailable)

    def run(**options):
        return wait(client, client.post(path + "/analyze", json=options).json()["id"])

    def offline():
        job = run(offline_search=True)
        assert job["state"] == "COMPLETED", job["error"]
        current = client.get(path + "/analysis").json()
        item = current["candidates"][0]
        assert item["local"]
        preview = next(
            j for j in client.get("/api/v1/jobs").json() if j["payload"].get("revision") == item["draft"]
        )
        assert wait(client, preview["id"])["result"]["decoded"]
        return current

    previous = offline()
    job = run(consent=True, provider=provider)
    assert job["state"] == "WAITING_FOR_INPUT" and "503" in job["error"]
    assert client.get(path + "/analysis").json() == previous
    offline()
    assert calls == [1]


@pytest.mark.parametrize("rows", [[dict(pick(), anchor=1)], [pick(), pick()]])
def test_invalid_refinement_never_cached(wire, rows):
    p, calls, responses, ledger = wire
    payload = {"sentences": sentences(), "target": dict(first=0, last=1, anchor=0)}
    responses.append(completion({"candidates": rows}))
    with pytest.raises(Wait, match="Invalid structured"):
        ai.request(p, "refine", payload, [], lambda *_: None)
    key = ai.request_inputs(p, "refine", payload, [])[3]
    assert not (ai.DATA / p["id"] / (key + ".json")).exists()
    assert ledger() == [("invalid", 81)]


def test_probe_reports_validated_and_qualified_counts(wire):
    probe = pytest.importorskip(
        "scripts.gemini_probe",
        reason="Private diagnostic excluded from source ZIP",
        exc_type=ModuleNotFoundError,
    ).probe

    p, calls, responses, ledger = wire
    options = Options(consent=True, minimum=1)
    args = {"options": options.model_dump(), "profile": ai.BASE}
    setup, batches = ai.selection_batches(options, args, sentences())
    payload = {**setup, "sentences": batches[0]}
    key = ai.request_inputs(p, "select", payload, [])[3]
    folder = ai.DATA / p["id"] / "probe"
    folder.mkdir()
    ai.atomic(folder / "analysis.json", {"sentences": sentences()})
    with ai.db(True) as c:
        c.execute("UPDATE projects SET analysis='probe' WHERE id=?", (p["id"],))
        c.execute(
            "INSERT INTO jobs(id,project,kind,state,payload,created,updated) VALUES(?,?,'analysis','CANCELLED',?,1,3)",
            (p["id"], p["id"], ai.dump(args)),
        )
        row = c.execute(
            "INSERT INTO requests VALUES(?,?,?,'select',2,'400',NULL,42)",
            (key, p["id"], ai.config["GEMINI_MODEL"]),
        ).lastrowid
    assert "4 units" in probe(row) and not calls
    responses.append(completion({"candidates": [pick(), dict(pick(), misleading=True)]}))
    assert "Validated 2 picks, 1 shortlisted" in probe(row, True)
    assert "already cached" in probe(row, True)
    assert len(calls) == 1 and ledger() == [("400", None), ("ok", 81)]
    assert project(p["id"])["analysis"] == "probe"
