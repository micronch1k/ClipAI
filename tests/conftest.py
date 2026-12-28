import os
import tempfile

import pytest

sandbox = tempfile.TemporaryDirectory()
os.environ["CLIPAI_DATA"] = sandbox.name

from fastapi.testclient import TestClient

from backend.core import FF, PORT, capture, config
from backend.main import app

config["GROQ_API_KEY"] = ""
config["GEMINI_API_KEY"] = ""
config["WORKER_CONCURRENCY"] = "1"


@pytest.fixture
def client():
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}", headers={"X-ClipAI": "1"}) as session:
        yield session


def fixture(path, size="640x360", audio=False, duration=4):
    args = [
        FF,
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={size}:rate=25:duration={duration}",
    ]
    if audio:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(duration), "-c:a", "aac"]
    capture([*args, "-c:v", "libx264", "-preset", "ultrafast", str(path)])
    return path.read_bytes()


@pytest.fixture
def source(tmp_path):
    return fixture(tmp_path / "тест клип.mp4")


def ingest(c, data):
    response = c.post("/api/v1/projects?rights=true", content=data)
    assert response.status_code == 201, response.text
    return "/api/v1/projects/" + response.json()["id"]
