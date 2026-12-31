from datetime import date

from fastapi import APIRouter, Query

from app.api.contracts import Build, Symbol
from app.api.snapshot import snapshot
from app.services import terminal as service

router = APIRouter(prefix="/api/v1", tags=["terminal"])


@router.get("/version", response_model=Build)
def version():
    return service.version()


@router.get("/symbols", response_model=list[Symbol])
def symbols():
    return service.symbols()


@router.get("/cycle")
@snapshot
def cycle():
    return service.cycle()


@router.get("/backtest")
def backtest(
    code: str = Query(pattern="^[0-9]{6}$"),
    start: date = date.min,
    end: date = date.max,
    fast: int = Query(5, ge=2, le=60),
    slow: int = Query(20, ge=3, le=250),
    capital: int = Query(100000, ge=1000, le=100000000),
    cost: float = Query(5, ge=0, le=200),
    slip: float = Query(3, ge=0, le=200),
    strategy: str = Query("ma", pattern="^(ma|breakout)$"),
):
    return service.backtest(code, start, end, fast, slow, capital, cost, slip, strategy)
