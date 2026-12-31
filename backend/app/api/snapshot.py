"""Small, in-process cache for shared, read-only JSON snapshots on a single-worker NAS."""

from collections import OrderedDict
from concurrent.futures import Future
from datetime import datetime
from functools import wraps
from threading import Lock
from time import monotonic

from fastapi.responses import JSONResponse, Response

from app.providers.eastmoney import CN_TZ
from app.storage import database

MAX_BYTES = 12 * 1024 * 1024
MAX_KEYS = 96
TTL = 30
_lock = Lock()
_cache: OrderedDict[tuple, tuple[float, bytes]] = OrderedDict()
_pending: dict[tuple, Future] = {}
_size = 0


def _response(body, state):
    return Response(
        body, media_type="application/json", headers={"X-Snapshot-Cache": state, "Cache-Control": "no-store"}
    )


def snapshot(fn):
    """Only use on endpoints returning JSON-native payloads, after parameter validation."""

    @wraps(fn)
    def read(*args, **kwargs):
        global _size
        now = datetime.now(CN_TZ)
        # Studies switch from intraday to close at 15:00 Beijing time.
        key = (fn, args, tuple(sorted(kwargs.items())), database.revision(), now.date(), now.hour >= 15)
        with _lock:
            found = _cache.get(key)
            if found and found[0] > monotonic():
                _cache.move_to_end(key)
                return _response(found[1], "hit")
            pending = _pending.get(key)
            if pending is None:
                own = _pending[key] = Future()
        if pending is not None:
            return _response(pending.result(), "shared")
        try:
            body = JSONResponse(fn(*args, **kwargs)).body
            with _lock:
                if len(body) <= MAX_BYTES:
                    old = _cache.pop(key, None)
                    _size += len(body) - (len(old[1]) if old else 0)
                    _cache[key] = (monotonic() + TTL, body)
                    while len(_cache) > MAX_KEYS or _size > MAX_BYTES:
                        _size -= len(_cache.popitem(last=False)[1][1])
            own.set_result(body)
            return _response(body, "miss")
        except BaseException as exc:
            own.set_exception(exc)
            raise
        finally:
            with _lock:
                del _pending[key]

    return read
