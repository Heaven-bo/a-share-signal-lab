from __future__ import annotations


def _round(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None


NORMAL_LIMIT = 9.97
ST_LIMIT = 4.97


def limits(name: str | None) -> float:
    return ST_LIMIT if "ST" in (name or "").upper() else NORMAL_LIMIT
