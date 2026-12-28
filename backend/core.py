import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from dotenv import dotenv_values
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("CLIPAI_DATA", ROOT / "data")).resolve()
config = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
PORT = int(config.get("CLIPAI_PORT", 8765))


def binary(name):
    local = ROOT / ".tools" / (name + ".exe")
    return str(local) if local.exists() else shutil.which(name) or name


FF, PROBE = binary("ffmpeg"), binary("ffprobe")
SAFE = [
    "-protocol_whitelist",
    "file",
    "-format_whitelist",
    "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,ogg",
]


def uid():
    return uuid.uuid4().hex


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def atomic(file, obj):
    temp = file.with_suffix("." + uid() + ".tmp")
    temp.write_text(dump(obj), encoding="utf8")
    temp.replace(file)


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


@contextmanager
def db(write=False):
    con = sqlite3.connect(DATA / "clipai.db", timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    finally:
        con.close()


def init():
    DATA.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        if not c.execute("PRAGMA user_version").fetchone()[0]:
            c.executescript("BEGIN;\n" + (ROOT / "backend/001.sql").read_text() + "\nCOMMIT;")
        if c.execute("PRAGMA user_version").fetchone()[0] == 1:
            c.executescript("BEGIN;\n" + (ROOT / "backend/002.sql").read_text() + "\nCOMMIT;")
        c.execute(
            "UPDATE jobs SET state='QUEUED',stage='Recovered',updated=? WHERE state='RUNNING'",
            (time.time(),),
        )
        c.execute("UPDATE jobs SET state='PAUSED' WHERE state='PAUSING'")
        c.execute("UPDATE jobs SET state='CANCELLED' WHERE state='CANCELLING'")


def one(c, sql, *params):
    row = c.execute(sql, params).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found")
    return dict(row)


def project(pid):
    with db() as c:
        p = one(c, "SELECT * FROM projects WHERE id=?", pid)
    p["media"] = json.loads(p["media"])
    return p


def capture(args, timeout=30, **kw):
    try:
        return subprocess.run(args, check=True, capture_output=True, timeout=timeout, **kw).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        raise ValueError("Media tool failed. Check Doctor, file integrity and codec support.") from e


def doctor(*, model_root=None):
    def info(bin, *args):
        try:
            return capture([bin, "-hide_banner", *args]).decode(errors="replace")
        except ValueError:
            return ""

    enc = info(FF, "-encoders")
    from importlib.util import find_spec

    return dict(
        ffmpeg=info(FF, "-version").split("\n")[0],
        ffprobe=info(PROBE, "-version").split("\n")[0],
        h264="libx264" in enc,
        aac=" aac " in enc,
        libass=" ass " in info(FF, "-filters"),
        free_gb=round(shutil.disk_usage(DATA).free / 1e9, 1),
        whisper=bool(find_spec("faster_whisper")),
        cached_models=[
            p.name.split("faster-whisper-")[-1]
            for p in (model_root or DATA / "models").glob("models--Systran--faster-whisper-*")
            if any(p.glob("snapshots/*/model.bin"))
        ],
        whisper_model=config.get("WHISPER_MODEL", "base"),
        gemini_model=config.get("GEMINI_MODEL", ""),
        key_configured=bool(config.get("GEMINI_API_KEY")),
        free_confirmed=config.get("GEMINI_FREE_TIER_CONFIRMED") == "true",
        images=config.get("ALLOW_GEMINI_IMAGE_UPLOADS") == "true",
    )


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    print(json.dumps(doctor(), indent=2))
