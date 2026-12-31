import json
import zlib

from app.errors import ServiceError
from app.services.research import WINDOWS, report
from app.storage import research as repository
from app.storage.database import connection


def dashboard(w: int = 1, code: str = ""):
    if w not in WINDOWS:
        raise ServiceError(422, "周期无效")
    return report(w, code)


def favorite(code: str, add: bool = True):
    with connection() as c:
        if add and not repository.known(c, code):
            raise ServiceError(404, "本地行情库未找到该代码")
        repository.favorite(c, code, add)
    return {"ok": True}


def history(years: int = 3, action: str = "start"):
    if years not in (3, 5) or action not in ("pause", "start", "retry", "repair", "resume"):
        raise ServiceError(422, "任务参数无效")
    with connection() as c:
        c.execute("BEGIN IMMEDIATE")
        if action != "pause" and c.execute("SELECT 1 FROM history_state WHERE active=1").fetchone():
            raise ServiceError(409, "已有补齐任务运行中")
        if action == "start" and not repository.enqueue(c, years):
            raise ServiceError(409, "请先采集一次主板行情")
        repository.control(c, action)
    return {"ok": True}


def bars(code: str):
    with connection() as c:
        return repository.bars(c, code)


def _frame_entry(blob: bytes, code: str):
    """pack() writes a flat map of six-digit codes to arrays, with no spaces."""
    raw = zlib.decompress(blob).decode("utf-8")
    key = f'"{code}":'
    pos = raw.find(key)
    if pos >= 0 and raw.startswith("[", pos + len(key)):
        return json.JSONDecoder().raw_decode(raw, pos + len(key))[0]
    # Accept earlier encodings with whitespace or escaped keys.
    return json.loads(raw).get(code)


def minutes(day: str, code: str):
    """Per-stock playback from the permanent archive, including expired raw samples."""
    result = []
    with connection() as c:
        for m, blob in repository.frames(c, day):
            value = _frame_entry(blob, code)
            if value:
                sec, pct, amount, net, source, *speed = value
                result.append(
                    dict(
                        m=m,
                        sec=sec,
                        pct=pct,
                        amount=amount,
                        net=net,
                        source=source,
                        speed=dict(zip(WINDOWS, speed)),
                    )
                )
    return result
