from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.contracts import Status
from app.api.dependencies import get_collector
from app.api.snapshot import snapshot
from app.config import settings
from app.jobs.collector import MarketCollector
from app.models.predictive_model import predictions
from app.services.industry_sync import sync_industries
from app.services.market.active import active_cap_insight
from app.services.market.insight import market_insight
from app.services.market.leaders import dragon_picks
from app.services.market.micro import micro_cap_insight
from app.services.market.overview import dashboard, overview, stock_signals

router = APIRouter(prefix="/api/v1", tags=["market"])


@router.get("/overview")
@snapshot
def get_overview():
    return overview()


@router.get("/dashboard")
@snapshot
def get_dashboard(window: int = Query(default=20, ge=2, le=250)) -> dict:
    return dashboard(window)


@router.get("/stocks")
@snapshot
def get_stocks(
    category: str = Query(default="all", pattern="^(all|limit_up|gainers_5)$"),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return stock_signals(category, limit)


@router.get("/dragon-picks")
@snapshot
def get_dragon_picks() -> dict:
    return dragon_picks()


@router.get("/micro-cap")
@snapshot
def get_micro_cap(
    threshold_billion: float = Query(default=50.0, ge=1.0, le=200.0),
    top_n: int = Query(default=10, ge=5, le=30),
) -> dict:
    return micro_cap_insight(threshold_billion=threshold_billion, top_n=top_n)


@router.get("/active-cap")
@snapshot
def get_active_cap(
    window: int = Query(default=20, ge=5, le=60),
    top_n: int = Query(default=10, ge=5, le=20),
) -> dict:
    return active_cap_insight(window=window, top_n=top_n)


@router.post("/backfill")
async def backfill_history(
    days: int = Query(default=10, ge=5, le=60), collector: MarketCollector = Depends(get_collector)
) -> dict:
    result = await collector.backfill(days)
    if result.get("status") == "failed":
        message = result.get("message", "历史回填失败")
        status_code = 409 if "正在执行" in message else 502
        raise HTTPException(status_code=status_code, detail=message)
    return result


@router.post("/refresh")
async def refresh_now(collector: MarketCollector = Depends(get_collector)) -> dict:
    result = await collector.refresh()
    if result.get("status") == "failed":
        raise HTTPException(status_code=502, detail=result.get("message", "行情源不可用"))
    return result


@router.get("/predictions")
@snapshot
def get_predictions() -> dict:
    return predictions()


@router.get("/market-insight")
@snapshot
def get_market_insight() -> dict:
    return market_insight()


@router.post("/sync-industries")
async def sync_stock_industries() -> dict:
    result = await sync_industries()
    if result.get("status") == "failed":
        raise HTTPException(status_code=502, detail=result.get("message", "行业同步失败"))
    return result


@router.get("/status", response_model=Status)
def get_status(collector: MarketCollector = Depends(get_collector)) -> dict:
    return {
        "refresh_seconds": settings.refresh_seconds,
        "last_error": collector.last_error,
        "source": collector.provider.source_name,
        "limit_up_rule": "普通主板股涨幅≥9.97%，ST/*ST 涨幅≥4.97%（按公开行情涨幅、含价格精度容差）",
        "universe": "沪深主板：600/601/603/605、000/001/002/003；不含创业板、科创板、北交所",
    }
