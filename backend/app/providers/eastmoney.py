"""东方财富公开行情接口适配器。

该适配器只负责下载及标准化，不把第三方字段泄露给业务层。接口是公开网页所使用的
行情接口；生产商用前应按数据提供方的许可、频率和合规要求确认使用方式。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx

from ..config import settings

EASTMONEY_URLS = (
    "https://push2.eastmoney.com/api/qt/clist/get",
    "https://82.push2.eastmoney.com/api/qt/clist/get",
    "https://81.push2.eastmoney.com/api/qt/clist/get",
)
CN_TZ = ZoneInfo(settings.market_timezone)


@dataclass(frozen=True)
class Quote:
    code: str
    name: str
    exchange: str
    industry: str | None
    price: float | None
    pct_change: float | None
    change_amount: float | None
    open_price: float | None
    high_price: float | None
    low_price: float | None
    previous_close: float | None
    volume: float | None
    amount: float | None
    turnover_rate: float | None
    amplitude: float | None
    total_cap: float | None
    circulating_cap: float | None
    is_gt5: bool
    is_limit_up: bool
    main_net: float | None = None


@dataclass(frozen=True)
class QuoteBatch:
    captured_at: datetime
    quotes: list[Quote]
    source: str = "eastmoney"


def _number(value: Any) -> float | None:
    if value is None or value in {"-", "--", ""}:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _is_main_board(code: str) -> bool:
    # 过滤创业板（300/301）、科创板（688）、北交所等，仅保留沪深主板。
    return code.startswith(("600", "601", "603", "605", "000", "001", "002", "003"))


def _is_limit_up(name: str, pct_change: float | None) -> bool:
    if pct_change is None:
        return False
    # 主板普通股 10%，ST/*ST 5%。价格精度和除权会带来极小差异，给 0.03pct 容差。
    threshold = 4.97 if "ST" in name.upper() else 9.97
    return pct_change >= threshold


class EastmoneyProvider:
    source_name = "eastmoney-public-quote"

    async def fetch_main_board_quotes(self) -> QuoteBatch:
        params = {
            "pn": 1,
            # 此接口需要网页客户端标识 ut；同时请求足够大的单页，避免只拿到涨幅榜前 100 条。
            "pz": 50000,
            "po": 1,
            "np": 1,
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": 2,
            "invt": 2,
            "fid": "f12",
            # 沪深 A 股的网页行情集合；代码前缀在本地再次严格限定主板。
            "fs": "m:0+t:6,m:0+t:13,m:0+t:80,m:1+t:2,m:1+t:23",
            "fields": "f2,f3,f4,f5,f6,f7,f8,f12,f14,f15,f16,f17,f18,f20,f21,f23,f24,f25,f26,f100,f124,f62",
        }
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AShareSignalLab/1.0)",
            "Referer": "https://quote.eastmoney.com/",
        }
        # 东财节点失败时会快速切换到独立备用源，因此单节点不长时间阻塞刷新任务。
        timeout = httpx.Timeout(8.0, connect=4.0)
        items: list[dict[str, Any]] = []
        errors: list[str] = []
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            # 节点偶有临时 5xx；轮询同一公开服务的几个网页行情节点，避免单点失败。
            for endpoint in EASTMONEY_URLS:
                hostname = urlparse(endpoint).hostname or endpoint
                try:

                    async def page(n):
                        response = await client.get(endpoint, params={**params, "pn": n})
                        response.raise_for_status()
                        return response.json().get("data") or {}

                    first = await page(1)
                    rows = first.get("diff") or []
                    total = int(first.get("total") or len(rows))
                    if not rows or total > 10000 or total > len(rows) * 100:
                        raise ValueError("invalid page size")
                    # 部分节点限制每页条数。按固定代码顺序分页，避免行情变化导致跨页重复。
                    if total > len(rows):
                        params["pz"] = len(rows)
                        pages = (total + len(rows) - 1) // len(rows)
                        for n in range(2, pages + 1, 5):
                            parts = await asyncio.gather(*(page(i) for i in range(n, min(n + 5, pages + 1))))
                            for part in parts:
                                rows.extend(part.get("diff") or [])
                    unique = {r["f12"]: r for r in rows if _is_main_board(str(r.get("f12", "")))}
                    if len(unique) < 2500 or len(rows) < total:
                        raise ValueError("incomplete market")
                    items = list(unique.values())
                    break
                except (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError) as exc:
                    errors.append(f"{hostname}: {type(exc).__name__}")
        if not items:
            recent_errors = "；".join(errors[-3:]) or "未知上游错误"
            raise RuntimeError(f"公开行情源本轮不可用（{recent_errors}）")

        timestamp = self._timestamp_from(items)
        quotes: list[Quote] = []
        for item in items:
            code = str(item.get("f12", ""))
            name = str(item.get("f14", "")).strip()
            if not code or not name or not _is_main_board(code):
                continue
            pct_change = _number(item.get("f3"))
            quotes.append(
                Quote(
                    code=code,
                    name=name,
                    exchange="SSE" if code.startswith("6") else "SZSE",
                    industry=(str(item.get("f100", "")).strip() or None),
                    price=_number(item.get("f2")),
                    pct_change=pct_change,
                    change_amount=_number(item.get("f4")),
                    open_price=_number(item.get("f17")),
                    high_price=_number(item.get("f15")),
                    low_price=_number(item.get("f16")),
                    previous_close=_number(item.get("f18")),
                    volume=_number(item.get("f5")),
                    main_net=_number(item.get("f62")),
                    amount=_number(item.get("f6")),
                    turnover_rate=_number(item.get("f8")),
                    amplitude=_number(item.get("f7")),
                    total_cap=(_number(item.get("f20")) / 100_000_000)
                    if _number(item.get("f20")) is not None
                    else None,
                    circulating_cap=(_number(item.get("f21")) / 100_000_000)
                    if _number(item.get("f21")) is not None
                    else None,
                    is_gt5=(pct_change is not None and pct_change > 5.0),
                    is_limit_up=_is_limit_up(name, pct_change),
                )
            )
        if len(quotes) < 2500:
            raise RuntimeError(f"主板过滤后数量异常：{len(quotes)}")
        return QuoteBatch(captured_at=timestamp, quotes=quotes)

    @staticmethod
    def _timestamp_from(items: list[dict[str, Any]]) -> datetime:
        stamps = sorted(v for item in items if (v := _number(item.get("f124"))) and v > 1500000000)
        if not stamps:
            raise RuntimeError("东财缺少报价时间")
        return datetime.fromtimestamp(stamps[len(stamps) // 2], tz=CN_TZ)
