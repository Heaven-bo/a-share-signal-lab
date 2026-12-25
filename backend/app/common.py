from __future__ import annotations


def _round(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None
