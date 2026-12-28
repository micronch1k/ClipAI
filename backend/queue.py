import json
import threading
import time

from fastapi import HTTPException

from .core import config, db, dump, one, project, uid
from .media import Plan, render

ACTIVE = "('QUEUED','RUNNING','PAUSING','CANCELLING')"


class Stop(Exception):
    pass


class Wait(Exception):
    pass


def capacity(c, n=1):
    if c.execute(f"SELECT count(*) FROM jobs WHERE state IN {ACTIVE}").fetchone()[0] + n > 5:
        raise HTTPException(409, "All five queue slots occupied. Retry later.")


def enqueue_once(c, pid, kind, payload):
    # The write transaction also covers retries from another tab before the next poll.
    pending = c.execute(
        """SELECT id FROM jobs WHERE project=? AND kind=? AND payload=?
        AND state IN ('PLANNED','QUEUED','RUNNING') LIMIT 1""",
        (pid, kind, dump(payload)),
    ).fetchone()
    if pending:
        return pending["id"]
    return enqueue(c, pid, kind, payload)


def enqueue(c, pid, kind, payload):
    capacity(c)
    key = uid()
    c.execute(
        "INSERT INTO jobs(id,project,kind,payload,state,stage,done,total,created,updated) VALUES(?,?,?,?,'QUEUED','Queued',0,0,?,?)",
        (key, pid, kind, dump(payload), time.time(), time.time()),
    )
    return key


def control(key, action):
    with db(True) as c:
        old = one(c, "SELECT state FROM jobs WHERE id=?", key)["state"]
        if action == "resume" and old in (
            "WAITING_FOR_INPUT",
            "WAITING_FOR_QUOTA",
            "PAUSED",
            "FAILED",
            "CANCELLED",
        ):
            capacity(c)
            new = "QUEUED"
        elif action in ("cancel", "pause") and old in (
            "PLANNED",
            "QUEUED",
            "RUNNING",
            "PAUSED",
            "WAITING_FOR_INPUT",
            "WAITING_FOR_QUOTA",
        ):
            new = (
                ("CANCELLING" if old == "RUNNING" else "CANCELLED")
                if action == "cancel"
                else ("PAUSING" if old == "RUNNING" else "PAUSED")
            )
        else:
            raise HTTPException(409, "Job state changed. Refresh.")
        c.execute("UPDATE jobs SET state=?,updated=?,error=NULL WHERE id=?", (new, time.time(), key))


def export_revision(c, job):
    from .business import gate

    rid = json.loads(job["payload"])["revision"]
    rev = one(c, "SELECT * FROM revisions WHERE id=? AND project=?", rid, job["project"])
    gate(c, rev)
    return rev


def execute(job, report):
    args = json.loads(job["payload"])
    if job["kind"] == "download":
        from .links import download

        if job["project"]:
            return {"source": job["project"]}
        return download(job["id"], args["url"], report)
    p = project(job["project"])
    if job["kind"] in ("preview", "export"):
        with db() as c:
            rev = (
                export_revision(c, job)
                if job["kind"] == "export"
                else one(c, "SELECT * FROM revisions WHERE id=?", args["revision"])
            )
        return render(
            p, Plan.model_validate_json(rev["plan"]), job["kind"] == "preview", job["id"], report, rev
        )
    from .analysis import analyze

    return analyze(p, args, report)


def step(stop):
    with db(True) as c:
        # A project may have many candidates. Admit their previews as slots become free.
        if c.execute(f"SELECT count(*) FROM jobs WHERE state IN {ACTIVE}").fetchone()[0] < 5:
            c.execute(
                """UPDATE jobs SET state='QUEUED',updated=? WHERE id=(
                SELECT id FROM jobs WHERE state='PLANNED' AND NOT EXISTS(
                    SELECT 1 FROM jobs other WHERE other.project=jobs.project
                    AND other.state IN ('QUEUED','RUNNING','PAUSING','CANCELLING'))
                ORDER BY created LIMIT 1)""",
                (time.time(),),
            )
        row = c.execute("""SELECT * FROM jobs WHERE state='QUEUED' AND (project IS NULL OR project NOT IN
        (SELECT project FROM jobs WHERE project IS NOT NULL AND state IN ('RUNNING','CANCELLING','PAUSING'))) ORDER BY created LIMIT 1""").fetchone()
        if not row:
            return False
        job = dict(row)
        key = job["id"]
        c.execute(
            "UPDATE jobs SET state='RUNNING',attempt=attempt+1,updated=? WHERE id=?", (time.time(), key)
        )

    def report(stage, done=0, total=0):
        if stop.is_set():
            raise Stop()
        with db(True) as c:
            if not c.execute(
                "UPDATE jobs SET stage=?,done=?,total=?,updated=? WHERE id=? AND state='RUNNING'",
                (stage, done, total, time.time(), key),
            ).rowcount:
                raise Stop()

    state, error, result = "COMPLETED", None, None
    try:
        result = dump(execute(job, report))
    except Stop:
        state = "QUEUED"
    except HTTPException as exc:
        state, error = "FAILED", str(exc.detail)
    except Wait as exc:
        state, error = exc.args
    except Exception as exc:
        state = "FAILED"
        error = (
            str(exc)[:450]
            if type(exc) is ValueError
            else type(exc).__name__ + " — check dependencies, disk and input."
        )
    with db(True) as c:
        # Serialize the final policy check with the COMPLETED transition.
        if state == "COMPLETED" and job["kind"] == "export":
            try:
                export_revision(c, job)
            except HTTPException as exc:
                state, error, result = "FAILED", str(exc.detail), None
            except Exception:
                state, error, result = (
                    "FAILED",
                    "Could not verify export. Recheck the campaign and preview.",
                    None,
                )
        old = one(c, "SELECT state FROM jobs WHERE id=?", key)["state"]
        state = {"PAUSING": "PAUSED", "CANCELLING": "CANCELLED"}.get(old, state)
        c.execute(
            "UPDATE jobs SET state=?,error=?,result=?,updated=? WHERE id=?",
            (state, error, result, time.time(), key),
        )
    return True


def run(stop):
    def loop():
        while not stop.is_set():
            if not step(stop):
                stop.wait(0.45)

    workers = [
        threading.Thread(target=loop, daemon=True)
        for _ in range(max(1, min(int(config.get("WORKER_CONCURRENCY", 1)), 5)))
    ]
    for worker in workers:
        worker.start()
    return workers
