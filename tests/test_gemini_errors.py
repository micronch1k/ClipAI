from types import SimpleNamespace

import pytest
from conftest import ingest
from google.genai.errors import ClientError, ServerError
from test_media import wait

from backend import queue
from backend import selection as ai
from backend.gemini_errors import diagnostic, http_code
from backend.queue import Wait


@pytest.fixture
def provider(client, source, monkeypatch):
    path = ingest(client, source)
    project = client.get(path).json()
    for key, value in {
        "API_KEY": "test-credential-123",
        "MODEL": "fixture",
        "FREE_TIER_CONFIRMED": "true",
        "MAX_REQUESTS_PER_MINUTE": "100",
        "MAX_REQUESTS_PER_DAY": "100",
        "MAX_RETRY_ATTEMPTS": "2",
    }.items():
        monkeypatch.setitem(ai.config, "GEMINI_" + key, value)
    calls = []

    def install(error):
        def fail(*args):
            calls.append(1)
            raise error

        monkeypatch.setattr(ai, "generate", fail)

    def request():
        return ai.request(project, "select", {"text": "private-dialogue"}, [], lambda *_: None)

    def ledger():
        with ai.db() as c:
            return [
                tuple(r)
                for r in c.execute(
                    "SELECT stage,status,tokens FROM requests WHERE project=?", (project["id"],)
                )
            ]

    return SimpleNamespace(path=path, request=request, install=install, calls=calls, ledger=ledger)


def test_job_400_is_actionable_and_redacted(client, provider, monkeypatch, caplog, capsys):
    secret = "test-credential-123 private-dialogue person@example.org https://example.org/?key=private"
    field = "generationConfig.responseJsonSchema.properties.candidates.items"
    provider.install(
        ClientError(
            400,
            {
                "error": {
                    "code": 400,
                    "status": "INVALID_ARGUMENT",
                    "message": "Invalid JSON payload received. " + secret,
                    "details": [
                        {"reason": "API_KEY_INVALID", "metadata": {"token": secret}},
                        {
                            "reason": "PRIVATE_REASON",
                            "fieldViolations": [
                                {"field": field, "description": secret},
                                {"field": "contents[0].parts[1].text", "description": secret},
                                {"field": "contents.PRIVATE_PATH", "description": secret},
                                {"field": secret},
                            ],
                        },
                    ],
                }
            },
        )
    )
    monkeypatch.setattr(queue, "execute", lambda *_: provider.request())
    job_id = client.post(provider.path + "/analyze", json={"consent": True}).json()["id"]
    job = wait(client, job_id)
    assert job["state"] == "WAITING_FOR_INPUT"
    message = job["error"]
    assert "HTTP 400" in message and "INVALID_ARGUMENT" in message
    assert "API_KEY_INVALID" in message and field in message
    assert "contents[0].parts[1].text" in message and "Check JSON" in message
    assert provider.calls == [1]
    assert provider.ledger() == [("select", "400", None)]
    with ai.db() as c:
        saved = c.execute("SELECT error FROM jobs WHERE id=?", (job_id,)).fetchone()[0]
    assert saved == message
    out, err = capsys.readouterr()
    for private in [*secret.split(), "PRIVATE_REASON", "PRIVATE_PATH"]:
        assert private not in message + out + err + caplog.text


@pytest.mark.parametrize(
    "code,state,symbol",
    [
        (429, "WAITING_FOR_QUOTA", "RESOURCE_EXHAUSTED"),
        (504, "WAITING_FOR_INPUT", "DEADLINE_EXCEEDED"),
        (400, "WAITING_FOR_INPUT", "FAILED_PRECONDITION"),
    ],
)
def test_no_retry_and_ledger(provider, code, state, symbol):
    error = ServerError if code == 504 else ClientError
    provider.install(
        error(code, {"error": {"status": symbol}}, SimpleNamespace(headers={"retry-after": "17"}))
    )
    with pytest.raises(Wait) as exc:
        provider.request()
    result, message = exc.value.args
    assert result == state and symbol in message and str(code) in message
    assert exc.value.__suppress_context__
    if code == 429:
        assert "Retry after 17s" in message
    if code == 504:
        assert "timeout" in message
    assert provider.calls == [1]
    assert provider.ledger() == [("select", str(code), None)]


@pytest.mark.parametrize(
    "details",
    [
        None,
        {},
        {"error": "private"},
        [None, {"fieldViolations": [None, {"field": []}]}],
        {"error": {"details": "private"}},
    ],
)
def test_unexpected_details(details):
    error = SimpleNamespace(code="400", status=["private"], message={"private": True}, details=details)
    assert (
        diagnostic(error, http_code(error))
        == "Gemini HTTP 400. Review request fields and model requirements before resuming."
    )


def test_message_only_and_unsafe_metadata():
    error = ClientError(
        400,
        {
            "error": {
                "status": "SECRET_STATUS",
                "message": "Unknown name 'private' at 'generation_config.response_schema.properties[candidates]' email@example.org",
            }
        },
    )
    message = diagnostic(error, http_code(error))
    assert "generation_config.response_schema.properties.candidates" in message
    assert "unknown request field" in message
    assert not any(x in message for x in ["private", "SECRET_STATUS", "email"])
    error = SimpleNamespace(
        response=SimpleNamespace(status_code=429, headers={"retry-after": "12345678901234"})
    )
    assert "123456" not in diagnostic(error, http_code(error))
    assert "Check AI Studio" in diagnostic(error, 429)
    assert http_code(SimpleNamespace(details={"error": {"code": 400}})) == 400
    assert "private" not in diagnostic(Exception("private"), None)


def test_copy_consent_and_api_error(client, provider):
    provider.install(
        ClientError(400, {"error": {"message": "User location is not supported. private-dialogue"}})
    )
    path = provider.path + "/suggest"
    plan = dict(start=0, end=2000, cues=[dict(start=0, end=1000, text="private-dialogue")])
    assert client.post(path, json=plan).status_code == 403
    assert provider.ledger() == [] and not provider.calls
    response = client.post(path + "?consent=true", json=plan)
    assert response.status_code == 409
    assert "unsupported location" in response.json()["detail"]
    assert "private-dialogue" not in response.text
    assert provider.ledger() == [("copy", "400", None)]


def test_one_batch_probe_offline_and_guarded(provider, monkeypatch):
    from backend.analysis import Options
    from backend.core import project

    probe = pytest.importorskip(
        "scripts.gemini_probe",
        reason="Private diagnostic excluded from source ZIP",
        exc_type=ModuleNotFoundError,
    ).probe

    p = project(provider.path.split("/")[-1])
    args = {"options": {"consent": True}}
    sentences = [{"id": 0, "text": "private-dialogue"}]
    setup, batches = ai.selection_batches(Options(consent=True), args, sentences)
    payload = {**setup, "sentences": batches[0]}
    key = ai.request_inputs(p, "select", payload, [])[3]
    folder = ai.DATA / p["id"] / "probe"
    folder.mkdir()
    ai.atomic(folder / "analysis.json", {"sentences": sentences})
    with ai.db(True) as c:
        c.execute("UPDATE projects SET analysis='probe' WHERE id=?", (p["id"],))
        c.execute(
            "INSERT INTO jobs(id,project,kind,state,payload,created,updated) VALUES(?,?,'analysis','CANCELLED',?,1,3)",
            (p["id"], p["id"], ai.dump(args)),
        )
        rid = c.execute(
            "INSERT INTO requests VALUES(?,?,'fixture','select',2,'400',NULL,42)", (key, p["id"])
        ).lastrowid
    calls = []

    def fail(instruction, body, images, schema):
        calls.append(body)
        assert images == []
        raise ServerError(503, {"error": {"status": "UNAVAILABLE"}})

    monkeypatch.setattr(ai, "generate", fail)
    monkeypatch.setattr(ai, "time", SimpleNamespace(time=ai.time.time, sleep=lambda *_: None))
    assert "Exact text" in probe(rid)
    assert not calls and len(provider.ledger()) == 1
    ai.atomic(folder / "analysis.json", {"sentences": [{"id": 0, "text": "changed"}]})
    assert "Nothing sent" in probe(rid, True)
    assert not calls
    ai.atomic(folder / "analysis.json", {"sentences": sentences})
    assert "HTTP 503" in probe(rid, True)
    assert calls == [ai.dump(payload)]
    assert provider.ledger() == [("select", "400", None), ("select", "503", None)]
    assert ai.limit("RETRY_ATTEMPTS", 0) == 2
