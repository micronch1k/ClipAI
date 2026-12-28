import os
import subprocess
import sys
import threading
import time
from functools import partial
from pathlib import Path

import uvicorn

root = Path.cwd()
qa = root / "data/qa"
qa.mkdir(parents=True, exist_ok=True)
quick = "--quick" in sys.argv
port = 18766 if quick else 8766
os.environ.update(
    CLIPAI_PORT=str(port),
    CLIPAI_DATA=str(qa / f"browser-{time.time_ns()}"),
    GROQ_API_KEY="",
    GEMINI_API_KEY="",
)
os.environ["CLIPAI_QA_OUTPUT"] = os.environ["CLIPAI_DATA"]
Path(os.environ["CLIPAI_DATA"]).mkdir(exist_ok=True)
from backend import analysis
from backend.core import FF, capture
from backend.main import app

speech = "--speech" in sys.argv or quick
if speech:
    # Explicit local QA opt-in. Reuse the offline cache without copying models or the user database.
    from backend import main

    main.doctor = partial(main.doctor, model_root=root / "data/models")
    analysis.load_model = partial(analysis.load_model, model_root=root / "data/models")
    fixture = qa / ("quick" if quick else "v2") / "source.mp4"
    if not fixture.is_file():
        raise FileNotFoundError(f"Provide an authorized two-minute Russian speech fixture in {fixture}.")
    os.environ["CLIPAI_SPEECH_QA"] = "1"

capture(
    [
        FF,
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=30:duration=5",
        "-c:v",
        "libx264",
        str(Path(os.environ["CLIPAI_DATA"]) / "input.mp4"),
    ]
)
server = uvicorn.Server(
    uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False, loop="asyncio:SelectorEventLoop")
)
t = threading.Thread(target=server.run, daemon=True)
t.start()
try:
    while t.is_alive() and not server.started:
        time.sleep(0.1)
    if not server.started:
        raise RuntimeError("QA port busy")
    subprocess.run(
        [
            "node",
            "node_modules/@playwright/test/cli.js",
            "test",
            "quick.spec.cjs" if quick else "speech.spec.cjs" if speech else "(smoke|drafts).spec.cjs",
            "--workers=1",
            "--reporter=list",
        ],
        cwd=root / "frontend",
        check=True,
        timeout=420 if speech else 90,
    )
finally:
    server.should_exit = True
    t.join(8)
