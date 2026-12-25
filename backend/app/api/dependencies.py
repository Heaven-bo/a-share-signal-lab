from fastapi import Header, HTTPException, Request

from app.jobs.collector import MarketCollector


def get_collector(request: Request) -> MarketCollector:
    return request.app.state.collector


def require_action(x_radar: str = Header("")) -> None:
    if x_radar != "1":
        raise HTTPException(403, "缺少操作标识")
