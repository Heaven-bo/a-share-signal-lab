"""AKShare 历史数据适配器，用于回填历史行情快照。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import akshare as ak

from ..config import settings
from .eastmoney import CN_TZ


@dataclass(frozen=True)
class HistoricalQuote:
    trade_date: str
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


class AkshareHistoryProvider:
    source_name = "akshare-history"

    def fetch_kline_sync(
        self,
        code: str,
        name: str,
        exchange: str,
        industry: str | None,
        days: int,
    ) -> list[HistoricalQuote]:
        """同步获取单只股票最近 N 个交易日的日线数据。"""
        end = datetime.now(CN_TZ)
        start = end - timedelta(days=days * 2 + 30)
        try:
            df = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=start.strftime("%Y%m%d"),
                end_date=end.strftime("%Y%m%d"),
                adjust="",
                timeout=20,
            )
        except Exception:
            return []

        if df.empty:
            return []

        df = df.tail(days)
        results: list[HistoricalQuote] = []
        for _, row in df.iterrows():
            try:
                trade_date = str(row["日期"])
                close = float(row["收盘"]) if row["收盘"] is not None else None
                pct_change = float(row["涨跌幅"]) if row["涨跌幅"] is not None else None
                previous_close = None
                if close is not None and pct_change is not None:
                    previous_close = close / (1 + pct_change / 100)
                results.append(
                    HistoricalQuote(
                        trade_date=trade_date,
                        code=code,
                        name=name,
                        exchange=exchange,
                        industry=industry,
                        price=close,
                        pct_change=pct_change,
                        change_amount=float(row["涨跌额"]) if row["涨跌额"] is not None else None,
                        open_price=float(row["开盘"]) if row["开盘"] is not None else None,
                        high_price=float(row["最高"]) if row["最高"] is not None else None,
                        low_price=float(row["最低"]) if row["最低"] is not None else None,
                        previous_close=previous_close,
                        volume=float(row["成交量"]) if row["成交量"] is not None else None,
                        amount=float(row["成交额"]) if row["成交额"] is not None else None,
                        turnover_rate=float(row["换手率"]) if row["换手率"] is not None else None,
                        amplitude=float(row["振幅"]) if row["振幅"] is not None else None,
                    )
                )
            except (ValueError, KeyError, TypeError):
                continue
        return results

    async def fetch_kline(
        self,
        code: str,
        name: str,
        exchange: str,
        industry: str | None,
        days: int,
    ) -> list[HistoricalQuote]:
        """在线程池中执行同步 AKShare 调用，避免阻塞事件循环。"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.fetch_kline_sync, code, name, exchange, industry, days)
