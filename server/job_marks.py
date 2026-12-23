"""Owner's marks on finished jobs: archived, or deleted from the lists.

Only marks are stored here. Real jobs belong to other units and are never
read or written: callers hand in job lists and get them back split.
"""
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DB_NAME = "job_marks.sqlite3"
ARCHIVED, DELETED, CLEARED = "archived", "deleted", ""
DEFAULT_BRAIN = "brain"
DEFAULT_ARCHIVE_LIMIT = 50  # imposed: the assistant's Archive shows at most 50 rows
MAX_IDS_PER_REQUEST = 5000  # abuse ceiling, 10x the largest real send; see quyet-dinh.md
DONE_BUCKET = "done"

_CREATE = ("CREATE TABLE IF NOT EXISTS job_marks (brain TEXT NOT NULL, job_id TEXT NOT NULL,"
           " state TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY (brain, job_id))")


def split_jobs(jobs, marks, archive_limit=DEFAULT_ARCHIVE_LIMIT):
    """Split jobs into (visible, archive) using marks shaped {job_id: {state, at}}.

    Visible keeps the caller's order. Archive is newest mark first, cut to
    archive_limit after sorting, and each entry gains `archived_at`.
    """
    visible, archive = [], []
    for job in jobs:
        mark = None
        # A mark only counts while the job is finished: a live job is never hidden.
        if job.get("bucket") == DONE_BUCKET and job.get("id") is not None:
            mark = marks.get(str(job["id"]))
        state = mark.get("state") if isinstance(mark, dict) else None
        if state == ARCHIVED:
            archive.append({**job, "archived_at": mark.get("at")})
        elif state != DELETED:
            visible.append(job)
    # Stable sort: jobs archived in the same request keep the caller's order.
    archive.sort(key=lambda job: job["archived_at"] or 0, reverse=True)
    limit = DEFAULT_ARCHIVE_LIMIT if archive_limit is None else max(0, archive_limit)
    return visible, archive[:limit]


class JobMarks:
    """Mark store of one state folder; `brain_key` turns a name or path into the stored key."""

    def __init__(self, state_dir, brain_key, now=time.time):
        self._path = Path(state_dir) / DB_NAME
        self._brain_key = brain_key
        self._now = now

    def _connect(self):
        # One short-lived connection per call: safe across threads and processes.
        return closing(sqlite3.connect(self._path))

    def read(self, brain=DEFAULT_BRAIN):
        """Every mark of one brain as {job_id: {"state", "at"}}; empty when none."""
        if not self._path.exists():
            return {}
        try:
            with self._connect() as conn:
                rows = conn.execute("SELECT job_id, state, at FROM job_marks WHERE brain = ?",
                                    (self._brain_key(brain),)).fetchall()
        except sqlite3.Error:
            return {}  # a broken store must not hide the job lists
        return {job_id: {"state": state, "at": at} for job_id, state, at in rows}

    def set(self, brain, ids, state):
        """Put `state` on the ids (or lift the mark when state is ""), all or nothing.

        Returns rows changed: ids written when marking, marks really removed when lifting.
        """
        if state not in (ARCHIVED, DELETED, CLEARED):
            raise ValueError(f"unknown state: {state!r}")
        wanted = [str(job_id) for job_id in ids if job_id is not None]
        # dict.fromkeys drops repeats but keeps order, so the ceiling cuts the tail.
        wanted = list(dict.fromkeys(job_id for job_id in wanted if job_id.strip()))
        wanted = wanted[:MAX_IDS_PER_REQUEST]
        if not wanted:
            return 0
        key = self._brain_key(brain)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn, conn:  # inner `conn` commits or rolls back the batch
            conn.execute(_CREATE)
            if state == CLEARED:
                done = conn.executemany("DELETE FROM job_marks WHERE brain = ? AND job_id = ?",
                                        [(key, job_id) for job_id in wanted])
                return done.rowcount
            at = self._now()  # a fresh time on every marking, also when the mark existed
            conn.executemany(
                "INSERT OR REPLACE INTO job_marks (brain, job_id, state, at) VALUES (?, ?, ?, ?)",
                [(key, job_id, state, at) for job_id in wanted])
        return len(wanted)

    def handle(self, body, pick):
        """Serve one POST /jobs/marks body (already parsed). Returns (status, payload).

        `pick(vi, en)` returns the sentence in the owner's language.
        """
        def refuse(status, vi, en):
            return status, {"ok": False, "error": pick(vi, en)}

        if not isinstance(body, dict):
            return refuse(400, "Không đọc được lời gửi.", "The request could not be read.")
        ids = body.get("ids")
        if ids is not None and not isinstance(ids, list):
            return refuse(400, "Danh sách việc phải là một danh sách.", "The job ids must be a list.")
        if not ids:
            return refuse(400, "Chưa chọn việc nào.", "No job was selected.")
        state = body.get("state")
        state = CLEARED if state is None else state
        if state not in (ARCHIVED, DELETED, CLEARED):
            return refuse(400, "Không hiểu dấu cần đặt.", "Unknown mark.")
        try:
            changed = self.set(str(body.get("brain") or DEFAULT_BRAIN), ids, state)
        except sqlite3.Error:
            return refuse(500, "Chưa lưu được, anh chị thử lại giúp.", "Could not save, please try again.")
        return 200, {"ok": True, "changed": changed}

    def router(self, pick):
        """FastAPI router carrying POST /jobs/marks, shared by the Assistant and Team pages."""
        from fastapi import APIRouter, Request
        from fastapi.concurrency import run_in_threadpool
        from fastapi.responses import JSONResponse

        router = APIRouter()

        @router.post("/jobs/marks")
        async def post_marks(request: Request):
            try:
                body = await request.json()
            except Exception:  # unreadable body is the owner's 400, not a framework 422
                body = None
            # SQLite blocks, so keep it off the event loop.
            status, payload = await run_in_threadpool(self.handle, body, pick)
            return JSONResponse(payload, status_code=status)

        return router
