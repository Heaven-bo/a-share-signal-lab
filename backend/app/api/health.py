import sqlite3

from fastapi import APIRouter, HTTPException, Request

from app.api.contracts import Health
from app.storage.database import connection

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=Health)
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", response_model=Health)
def readyz(request: Request) -> dict[str, str]:
    try:
        with connection() as c:
            c.execute("SELECT day FROM sessions LIMIT 1").fetchone()
            c.execute("SELECT id FROM lab_runs LIMIT 1").fetchone()
    except sqlite3.Error as exc:
        raise HTTPException(503, "数据库尚未就绪") from exc
    if any(task.done() for task in request.app.state.tasks):
        raise HTTPException(503, "后台任务已停止")
    return {"status": "ready"}
