import os
import platform
import threading
import time
from pathlib import Path

import psutil

root = Path("data/qa/benchmark").resolve()
os.environ["CLIPAI_DATA"] = str(root)
os.environ["GEMINI_API_KEY"] = ""
from fastapi.testclient import TestClient

from backend.core import FF, PORT, capture
from backend.main import app


def measure(label, action):
    proc = psutil.Process()
    sample = []
    start = time.perf_counter()
    stop = threading.Event()

    def sample_usage():
        while not stop.wait(0.1):
            try:
                sample.append(sum(p.memory_info().rss for p in [proc, *proc.children(recursive=True)]))
            except psutil.Error:
                pass

    t = threading.Thread(target=sample_usage)
    t.start()
    try:
        return action()
    finally:
        stop.set()
        t.join()
        print(
            label,
            round(time.perf_counter() - start, 2),
            "seconds",
            round(max(sample, default=0) / 1048576, 1) if sample else "unmeasured",
            "MiB peak sampled RSS",
            flush=True,
        )


with TestClient(app, base_url=f"http://127.0.0.1:{PORT}", headers={"X-ClipAI": "1"}) as c:
    print(platform.platform(), platform.processor(), psutil.cpu_count(), psutil.virtual_memory().total)
    path = root / "source.mp4"
    capture(
        [
            FF,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=5:duration=600",
            "-c:v",
            "libx264",
            "-crf",
            "30",
            "-preset",
            "veryfast",
            str(path),
        ],
        timeout=300,
    )
    print("Source bytes", path.stat().st_size)

    def upload():
        with path.open("rb") as f:
            return c.post(
                "/api/v1/projects?rights=true",
                content=f,
                headers={"Content-Length": str(path.stat().st_size)},
            ).json()["id"]

    pid = measure("Import", upload)

    def wait(url, body):
        key = c.post("/api/v1/" + url, json=body).json()["id"]
        for i in range(3600):
            j = next(x for x in c.get("/api/v1/jobs").json() if x["id"] == key)
            if j["state"] == "COMPLETED":
                return j["result"]
            if j["state"] != "QUEUED" and j["state"] != "RUNNING":
                raise RuntimeError(j["error"])
            time.sleep(0.1)
        raise TimeoutError()

    for mode in ["Fresh", "Cached"]:
        print(measure(mode, lambda: wait(f"projects/{pid}/analyze", {})))
    rid = c.post(
        f"/api/v1/projects/{pid}/revisions",
        json=dict(
            start=555000,
            end=565000,
            layout="crop",
            cues=[dict(start=555500, end=558000, text="Проверка ClipAI")],
        ),
    ).json()["id"]
    print(measure("Preview", lambda: wait(f"revisions/{rid}/preview", {})))
    c.post(f"/api/v1/revisions/{rid}/approve")
    print(measure("Export", lambda: wait(f"revisions/{rid}/export", {})))
