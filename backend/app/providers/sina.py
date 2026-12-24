"""新浪公开行情接口的备用适配器。"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import httpx

from .eastmoney import CN_TZ, Quote, QuoteBatch, _is_limit_up, _is_main_board, _number


SINA_URL = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
PAGE_SIZE = 100  # 该接口会把单页数量限制为 100。
MAX_PAGES = 70
PAGE_CONCURRENCY = 10


class SinaProvider:
    """通过并发分页取得 hs_a 全市场，再在本地保留沪深主板。"""

    source_name = "sina-public-quote"

    async def fetch_main_board_quotes(self) -> QuoteBatch:
        timeout = httpx.Timeout(12.0, connect=5.0)
        semaphore = asyncio.Semaphore(PAGE_CONCURRENCY)
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AShareSignalLab/1.0)",
            "Referer": "https://finance.sina.com.cn/",
        }
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            pages = await asyncio.gather(
                *(self._fetch_page(client, semaphore, page) for page in range(1, MAX_PAGES + 1)),
                return_exceptions=True,
            )

        raw_items: list[dict[str, Any]] = []
        failures: list[str] = []
        for page_number, page in enumerate(pages, start=1):
            if isinstance(page, Exception):
                failures.append(f"第 {page_number} 页 {type(page).__name__}")
            else:
                raw_items.extend(page)
        if not raw_items:
            detail = "；".join(failures[:3]) or "空响应"
            raise RuntimeError(f"新浪备用行情源不可用（{detail}）")

        # 按代码去重，避免接口页边界在数据刷新瞬间重叠。
        unique_items = {
            str(item.get("code", "")): item
            for item in raw_items
            if str(item.get("code", ""))
        }
        quotes: list[Quote] = []
        for code, item in unique_items.items():
            name = str(item.get("name", "")).strip()
            if not name or not _is_main_board(code):
                continue
            pct_change = _number(item.get("changepercent"))
            previous_close = _number(item.get("settlement"))
            high_price = _number(item.get("high"))
            low_price = _number(item.get("low"))
            amplitude = None
            if previous_close and high_price is not None and low_price is not None:
                amplitude = (high_price - low_price) / previous_close * 100
            total_cap = _number(item.get("mktcap"))
            circulating_cap = _number(item.get("nmc"))
            quotes.append(
                Quote(
                    code=code,
                    name=name,
                    exchange="SSE" if code.startswith("6") else "SZSE",
                    industry=None,
                    price=_number(item.get("trade")),
                    pct_change=pct_change,
                    change_amount=_number(item.get("pricechange")),
                    open_price=_number(item.get("open")),
                    high_price=high_price,
                    low_price=low_price,
                    previous_close=previous_close,
                    volume=_number(item.get("volume")),
                    amount=_number(item.get("amount")),
                    turnover_rate=_number(item.get("turnoverratio")),
                    amplitude=amplitude,
                    total_cap=(total_cap / 10_000) if total_cap is not None else None,
                    circulating_cap=(circulating_cap / 10_000) if circulating_cap is not None else None,
                    is_gt5=(pct_change is not None and pct_change > 5.0),
                    is_limit_up=_is_limit_up(name, pct_change),
                )
            )
        if len(quotes) < 1000:
            raise RuntimeError(f"新浪备用源主板过滤后数量异常：{len(quotes)}")
        return QuoteBatch(captured_at=datetime.now(CN_TZ), quotes=quotes, source="sina")

    @staticmethod
    async def _fetch_page(
        client: httpx.AsyncClient, semaphore: asyncio.Semaphore, page: int
    ) -> list[dict[str, Any]]:
        params = {
            "page": page,
            "num": PAGE_SIZE,
            "sort": "symbol",
            "asc": 1,
            "node": "hs_a",
            "symbol": "",
            "_s_r_a": "page",
        }
        async with semaphore:
            response = await client.get(SINA_URL, params=params)
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, list):
            raise ValueError("响应不是股票列表")
        return payload

