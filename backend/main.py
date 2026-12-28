import asyncio
import hashlib
import json
import shutil
import threading
import time
from contextlib import asynccontextmanager
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from filelock import FileLock

from . import business, links, review
from .automatic import Settings
from .core import DATA, PORT, ROOT, db, doctor, dump, init, one, project, uid
from .media import Plan, probe
from .queue import control, enqueue_once, run
from .routes import router


@asynccontextmanager
async def lifespan(app):
    DATA.mkdir(parents=True, exist_ok=True)
    with FileLock(DATA / "server.lock", timeout=0):
        init()
        stop = threading.Event()
        workers = run(stop)
        try:
            yield
        finally:
            stop.set()
            for worker in workers:
                worker.join(5)


app = FastAPI(lifespan=lifespan)
api = "/api/v1"


@app.middleware("http")
async def protect(request: Request, call_next):
    host = request.headers.get("host")
    origin = request.headers.get("origin")
    if (
        host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        or (origin and origin != "http://" + host)
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Local access only"}, 403)
    if request.method not in ("GET", "HEAD"):
        if request.headers.get("x-clipai") != "1":
            return JSONResponse({"detail": "Local client required"}, 403)
        if request.url.path != api + "/projects" and (
            not request.headers.get("content-length", "").isdigit()
            or int(request.headers["content-length"]) > 5000000
        ):
            return JSONResponse({"detail": "Body too large or missing length"}, 413)
    result = await call_next(request)
    result.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Referrer-Policy": "no-referrer",
        }
    )
    return result


@app.get(api + "/health")
def health():
    return {"status": "ok"}


@app.get(api + "/doctor")
def diagnostics():
    return doctor()


@app.get(api + "/projects")
def projects():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id,name,created FROM projects ORDER BY created DESC")]


@app.post(api + "/projects", status_code=201)
async def upload(request: Request, rights: bool = False):
    if not rights:
        raise HTTPException(403, "Confirm editing and distribution rights first.")
    size = int(request.headers.get("content-length") or 0)
    if size < 1:
        raise HTTPException(400, "Empty file or missing size.")
    if size + 100_000_000 > shutil.disk_usage(DATA).free:
        raise HTTPException(507, "Insufficient disk space.")
    name = unquote(request.headers.get("x-name", "Source"))[:180]
    pid = uid()
    folder = DATA / pid
    folder.mkdir()
    h = hashlib.sha256()
    try:
        path = folder / "source"
        with path.open("xb") as f:
            async for chunk in request.stream():
                f.write(chunk)
                h.update(chunk)
        if path.stat().st_size != size:
            raise ValueError("Incomplete upload.")
        media = await asyncio.to_thread(probe, path)
        media.update(rights=True, size=size)
        with db(True) as c:
            c.execute(
                "INSERT INTO projects VALUES(?,?,?,?,?,NULL,NULL)",
                (pid, name, h.hexdigest(), dump(media), time.time()),
            )
    except BaseException as e:
        (folder / "source").unlink(missing_ok=True)
        folder.rmdir()
        if isinstance(e, (ValueError, KeyError)):
            raise HTTPException(422, "Invalid video. Check file, codecs and Doctor.") from e
        raise
    return project(pid)


@app.get(api + "/projects/{pid}")
def details(pid: str):
    p = project(pid)
    with db() as c:
        p["revisions"] = [
            dict(r)
            for r in c.execute(
                "SELECT id,created,approved,parent FROM revisions WHERE project=? ORDER BY created DESC",
                (pid,),
            )
        ]
    return p


@app.get(api + "/projects/{pid}/source")
def source(pid: str):
    p = project(pid)
    fmt = p["media"]["format"]
    mime = "video/mp4" if "mov" in fmt else "video/webm" if "webm" in fmt else "application/octet-stream"
    return FileResponse(DATA / p["id"] / "source", media_type=mime)


@app.delete(api + "/projects/{pid}")
def remove_managed(pid: str, confirm: str):
    if confirm != "delete-managed-" + pid:
        raise HTTPException(409, "Confirm this project ID.")
    with db(True) as c:
        row = one(c, "SELECT id FROM projects WHERE id=?", pid)
        folder = DATA / row["id"]
        if folder.resolve().parent != DATA or folder.is_symlink() or folder.is_junction():
            raise HTTPException(409, "Invalid project storage.")
        if c.execute(
            "SELECT 1 FROM jobs WHERE project=? AND state NOT IN ('COMPLETED','FAILED','CANCELLED')",
            (pid,),
        ).fetchone():
            raise HTTPException(409, "Cancel unfinished jobs first.")
        c.execute("DELETE FROM outcomes WHERE export IN (SELECT id FROM jobs WHERE project=?)", (pid,))
        c.execute("DELETE FROM jobs WHERE project=?", (pid,))
        c.execute("DELETE FROM revisions WHERE project=?", (pid,))
        c.execute("DELETE FROM projects WHERE id=?", (pid,))
        if folder.exists():
            folder.rename(DATA / ("removed-" + pid))
    removed = DATA / ("removed-" + pid)
    if removed.exists():
        try:
            shutil.rmtree(removed)
        except OSError:
            raise HTTPException(
                409, "Project unlinked. Close media players and inspect removed folder in data."
            )
    return {"removed": pid}


@app.post(api + "/projects/{pid}/revisions")
def save(pid: str, plan: Plan, parent: str | None = None):
    m = project(pid)["media"]
    if (
        plan.end > m["duration"]
        or any(x.end > m["duration"] for x in plan.cues)
        or plan.track >= max(1, len(m["audio"]))
    ):
        raise HTTPException(422, "Check source bounds and audio track.")
    rid = uid()
    with db(True) as c:
        ctx = business.context(c, project(pid), plan)
        if parent:
            row = one(c, "SELECT context,plan FROM revisions WHERE id=? AND project=?", parent, pid)
            original = json.loads(row["context"]).get("candidate")
            if original and plan.candidate == original.get("id"):
                ctx["candidate"] = original
                ctx["evidence_key"] = json.loads(row["context"]).get("evidence_key")
        c.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,NULL,?)",
            (rid, pid, parent, plan.model_dump_json(), time.time(), dump(ctx)),
        )
    return {"id": rid}


@app.get(api + "/revisions/{rid}")
def revision(rid: str):
    with db() as c:
        r = one(c, "SELECT * FROM revisions WHERE id=?", rid)
    r["plan"] = json.loads(r["plan"])
    return r


@app.post(api + "/revisions/{rid}/variant", status_code=202)
def variant(rid: str, settings: Settings):
    return review.variant(rid, settings)


@app.post(api + "/revisions/{rid}/approve")
def approve(rid: str):
    with db(True) as c:
        r = one(c, "SELECT * FROM revisions WHERE id=?", rid)
        business.gate(c, r, approval=True)
        c.execute("UPDATE revisions SET approved=? WHERE id=?", (time.time(), rid))
    return {"id": rid}


@app.post(api + "/revisions/{rid}/{kind}", status_code=202)
def submit(rid: str, kind: str):
    if kind not in ("preview", "export"):
        raise HTTPException(404)
    with db(True) as c:
        r = one(c, "SELECT * FROM revisions WHERE id=?", rid)
        if kind == "export":
            business.gate(c, r)
        return {"id": enqueue_once(c, r["project"], kind, {"revision": rid})}


@app.get(api + "/jobs")
def jobs():
    with db() as c:
        return [
            {
                **dict(r),
                "payload": json.loads(r["payload"]) if r["kind"] in ("preview", "export") else {},
                "result": json.loads(r["result"] or "null"),
            }
            for r in c.execute("SELECT * FROM jobs ORDER BY created DESC")
        ]


@app.post(api + "/jobs/{key}/{action}")
def update_job(key: str, action: str):
    control(key, action)
    return {"id": key}


@app.get(api + "/jobs/{key}/files/{name}")
def artifact(key: str, name: str):
    if name not in ("video.mp4", "text.ass", "text.srt", "manifest.json"):
        raise HTTPException(404)
    with db() as c:
        job = one(
            c,
            "SELECT * FROM jobs WHERE id=? AND state='COMPLETED' AND kind IN ('preview','export')",
            key,
        )
    file = DATA / job["project"] / job["id"] / name
    if not file.is_file():
        raise HTTPException(410, "Artifact missing. Render again.")
    return FileResponse(
        file,
        filename=f"{job['project'][:8]}-{json.loads(job['payload'])['revision'][:8]}-{key[:8]}-{name}",
        content_disposition_type="inline" if name == "video.mp4" else "attachment",
    )


app.include_router(router)
app.include_router(business.router)
app.include_router(links.router)
app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False))


def launch_browser(server):
    import webbrowser

    while not server.started and not server.should_exit:
        time.sleep(0.15)
    if server.started:
        webbrowser.open(f"http://127.0.0.1:{PORT}/")


if __name__ == "__main__":
    import sys

    import uvicorn

    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=PORT, access_log=False, loop="asyncio:SelectorEventLoop"
        )
    )
    if "--open-browser" in sys.argv:
        threading.Thread(target=launch_browser, args=(server,), daemon=True).start()
    server.run()
