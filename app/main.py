"""Taskboard — a small, single-worker FastAPI service."""
import json
import logging
import os
import sqlite3
from collections import Counter
from contextlib import closing, asynccontextmanager
from pathlib import Path
from time import perf_counter

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

AUTHOR = "Mohamed Muşallah"
DATABASE = Path(os.getenv("TASK_DB", "data/tasks.db"))
logger = logging.getLogger("taskboard")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False


def log(level, event, **fields):
    logger.log(level, json.dumps(dict(level=logging.getLevelName(level), event=event,
                                     author=AUTHOR, **fields), ensure_ascii=False))


@asynccontextmanager
async def lifespan(app):
    DATABASE.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tasks "
                   "(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL)")
    log(logging.INFO, "started")
    yield


app = FastAPI(title="Taskboard — " + AUTHOR, lifespan=lifespan)
# One event loop owns these counters. Run one worker per container.
requests_by_status = Counter()
duration_seconds = 0.0


@app.middleware("http")
async def observe(request: Request, call_next):
    global duration_seconds
    start = perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log(logging.ERROR, "unhandled_exception", kind=type(exc).__name__)
        response = Response('{"detail":"Internal error"}', status_code=500,
                            media_type="application/json")
    elapsed = perf_counter() - start
    code = response.status_code
    route = getattr(request.scope.get("route"), "path", "unknown")
    if route == "/tasks" or route == "/tasks/{task_id}":
        requests_by_status[code] += 1
        duration_seconds += elapsed
    if route not in ("/metrics", "/health") or code >= 400:
        level = logging.ERROR if code >= 500 else logging.WARNING if code >= 400 else logging.INFO
        log(level, "http", method=request.method, route=route, status=code,
            elapsed_ms=round(elapsed * 1000, 3))
    return response


class TaskInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120)


@app.get("/health")
def health():
    try:
        with closing(sqlite3.connect(DATABASE)) as db:
            db.execute("SELECT id FROM tasks LIMIT 1").fetchone()
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="Storage unavailable")
    return {"status": "ok", "author": AUTHOR}


@app.get("/tasks")
def list_tasks():
    with closing(sqlite3.connect(DATABASE)) as db:
        return [{"id": i, "title": t} for i, t in db.execute("SELECT id, title FROM tasks ORDER BY id")]


@app.post("/tasks", status_code=201)
def add_task(task: TaskInput):
    with closing(sqlite3.connect(DATABASE)) as db, db:
        task_id = db.execute("INSERT INTO tasks(title) VALUES (?)", (task.title,)).lastrowid
    return {"id": task_id, "title": task.title}


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    if not 1 <= task_id <= 2**63 - 1:
        raise HTTPException(404, "Task not found")
    with closing(sqlite3.connect(DATABASE)) as db, db:
        if not db.execute("DELETE FROM tasks WHERE id = ?", (task_id,)).rowcount:
            raise HTTPException(404, "Task not found")
    return Response(status_code=204)


@app.get("/metrics", response_class=Response)
async def metrics():
    lines = [
        "# HELP task_http_requests_total Completed task requests by HTTP status.",
        "# TYPE task_http_requests_total counter",
    ]
    for code in sorted({200, 201, 204, 404, 422, 500, *requests_by_status}):
        lines.append(f'task_http_requests_total{{code="{code}"}} {requests_by_status[code]}')
    lines += [
        "# HELP task_duration_seconds Time until response headers for task requests.",
        "# TYPE task_duration_seconds summary",
        f"task_duration_seconds_count {sum(requests_by_status.values())}",
        f"task_duration_seconds_sum {duration_seconds:.9f}",
    ]
    return Response("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4; charset=utf-8")
