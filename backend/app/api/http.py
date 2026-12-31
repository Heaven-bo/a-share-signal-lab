import logging
import sqlite3
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.errors import ServiceError

log = logging.getLogger("app.http")


def configure_http(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError):
        return JSONResponse(
            {"detail": exc.detail, "request_id": request.state.request_id}, status_code=exc.status
        )

    @app.middleware("http")
    async def trace(request: Request, call_next):
        key = uuid4().hex
        request.state.request_id = key
        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            log.exception("request failed id=%s", key)
            status = 503 if isinstance(exc, sqlite3.OperationalError) else 500
            response = JSONResponse({"detail": "服务暂时不可用", "request_id": key}, status_code=status)
        response.headers["X-Request-ID"] = key
        elapsed = (time.monotonic() - start) * 1000
        response.headers["Server-Timing"] = f"api;dur={elapsed:.1f}"
        log.info(
            "id=%s method=%s path=%s status=%s duration_ms=%.1f",
            key,
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
        )
        return response
