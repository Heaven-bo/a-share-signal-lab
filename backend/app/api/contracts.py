"""Stable public response types. Data-dependent aggregates keep their existing wire shape."""

from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["ready", "ok"]


class Build(BaseModel):
    version: str
    revision: str


class Symbol(BaseModel):
    code: str
    name: str
    industry: str | None


class Bar(BaseModel):
    day: str
    close: float | None


class Accepted(BaseModel):
    ok: bool


class ModelStarted(BaseModel):
    started: bool


class Status(BaseModel):
    refresh_seconds: int
    last_error: str | None
    source: str
    limit_up_rule: str
    universe: str
