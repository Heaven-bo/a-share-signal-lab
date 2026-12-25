from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .analytics import active_cap_insight, dashboard, dragon_picks, market_insight, micro_cap_insight, stock_signals
from .industry_sync import sync_industries
from .predictive_model import predictions
from .collector import MarketCollector
from .config import settings
from .database import initialize_database
from .evidence import router as evidence_router
from .model_lab import router as lab_router, schedule
from .desk import router as desk_router
from .tasks import maintenance, router
from .terminal import VERSION, router as terminal_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
collector = MarketCollector()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    task = asyncio.create_task(collector.run_forever(), name="market-collector")
    worker = asyncio.create_task(maintenance(), name="history")
    lab = asyncio.create_task(schedule(), name="model-lab")
    try:
        yield
    finally:
        task.cancel()
        worker.cancel()
        lab.cancel()
        await asyncio.gather(task, worker, lab, return_exceptions=True)


app = FastAPI(
    title="A 股强势信号雷达 API",
    version=VERSION,
    description="沪深主板涨停及涨幅超过 5% 股票的实时采集和历史复盘 API。",
    lifespan=lifespan,
)
app.include_router(router)
app.include_router(evidence_router)
app.include_router(lab_router)
app.include_router(desk_router)
app.include_router(terminal_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/dashboard")
def get_dashboard(window: int = Query(default=20, ge=2, le=250)) -> dict:
    return dashboard(window)


@app.get("/api/v1/stocks")
def get_stocks(
    category: str = Query(default="all", pattern="^(all|limit_up|gainers_5)$"),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return stock_signals(category, limit)


@app.get("/api/v1/dragon-picks")
def get_dragon_picks() -> dict:
    return dragon_picks()


@app.get("/api/v1/micro-cap")
def get_micro_cap(
    threshold_billion: float = Query(default=50.0, ge=1.0, le=200.0),
    top_n: int = Query(default=10, ge=5, le=30),
) -> dict:
    return micro_cap_insight(threshold_billion=threshold_billion, top_n=top_n)


@app.get("/api/v1/active-cap")
def get_active_cap(
    window: int = Query(default=20, ge=5, le=60),
    top_n: int = Query(default=10, ge=5, le=20),
) -> dict:
    return active_cap_insight(window=window, top_n=top_n)


@app.post("/api/v1/backfill")
async def backfill_history(days: int = Query(default=10, ge=5, le=60)) -> dict:
    result = await collector.backfill(days)
    if result.get("status") == "failed":
        message = result.get("message", "历史回填失败")
        status_code = 409 if "正在执行" in message else 502
        raise HTTPException(status_code=status_code, detail=message)
    return result


@app.post("/api/v1/refresh")
async def refresh_now() -> dict:
    result = await collector.refresh()
    if result.get("status") == "failed":
        raise HTTPException(status_code=502, detail=result.get("message", "行情源不可用"))
    return result


@app.get("/api/v1/predictions")
def get_predictions() -> dict:
    return predictions()


@app.get("/api/v1/market-insight")
def get_market_insight() -> dict:
    return market_insight()


@app.post("/api/v1/sync-industries")
async def sync_stock_industries() -> dict:
    result = await sync_industries()
    if result.get("status") == "failed":
        raise HTTPException(status_code=502, detail=result.get("message", "行业同步失败"))
    return result


@app.get("/api/v1/status")
def get_status() -> dict:
    return {
        "refresh_seconds": settings.refresh_seconds,
        "last_error": collector.last_error,
        "source": collector.provider.source_name,
        "limit_up_rule": "普通主板股涨幅≥9.97%，ST/*ST 涨幅≥4.97%（按公开行情涨幅、含价格精度容差）",
        "universe": "沪深主板：600/601/603/605、000/001/002/003；不含创业板、科创板、北交所",
    }
