"""Application composition root. Uvicorn entrypoint remains app.main:app."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import desk, evidence, health, market, model_lab, research_actions, terminal
from app.api.http import configure_http
from app.config import settings
from app.jobs.collector import MarketCollector
from app.jobs.runtime import lifespan
from app.services.terminal import VERSION


def create_app(
    *, jobs_enabled: bool = settings.jobs_enabled, collector: MarketCollector | None = None
) -> FastAPI:
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    api = FastAPI(title="A 股强势信号雷达 API", version=VERSION, lifespan=lifespan)
    api.state.collector = collector if collector is not None else MarketCollector()
    api.state.jobs_enabled = jobs_enabled
    api.state.tasks = []
    configure_http(api)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    for module in (health, market, research_actions, evidence, model_lab, desk, terminal):
        api.include_router(module.router)
    return api


app = create_app()
