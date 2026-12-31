"""东方财富历史 K 线适配器，用于回填历史行情快照。"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx

from .eastmoney import CN_TZ, _number

logger = logging.getLogger(__name__)
HISTORY_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"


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


class EastmoneyHistoryProvider:
    source_name = "eastmoney-history-kline"

    def __init__(self) -> None:
        self.timeout = httpx.Timeout(12.0, connect=4.0)

    @staticmethod
    def _secid(code: str, exchange: str) -> str:
        return f"1.{code}" if exchange in ("SSE", "SH") else f"0.{code}"

    async def fetch_kline(
        self,
        code: str,
        name: str,
        exchange: str,
        industry: str | None,
        days: int,
        *,
        start_day: str | None = None,
        end_day: str | None = None,
    ) -> list[HistoricalQuote]:
        """获取单只股票最近 N 个交易日的日线数据。"""
        end = datetime.now(CN_TZ)
        # 多要一些日历天，覆盖节假日，最终只保留最后 N 条 K 线
        start = end - timedelta(days=days * 2 + 30)
        params = {
            "secid": self._secid(code, exchange),
            "klt": "101",
            "fqt": "0",
            "beg": start_day.replace("-", "") if start_day else start.strftime("%Y%m%d"),
            "end": end_day.replace("-", "") if end_day else end.strftime("%Y%m%d"),
            "lmt": str(days * 2),
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
            "ut": "fa5fd1943c7b386f172d6893dbfba107",
            "fltt": "2",
            "invt": "2",
            "fid": "f3",
        }
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AShareSignalLab/1.0)",
            "Referer": "https://quote.eastmoney.com/",
        }

        async with httpx.AsyncClient(timeout=self.timeout, headers=headers) as client:
            response = await client.get(HISTORY_URL, params=params)
            response.raise_for_status()
            payload = response.json()
            if "data" not in payload or payload.get("rc") not in (0, None):
                raise ValueError("invalid response")
            data = payload.get("data")
            if data and data.get("code", code) != code:
                raise ValueError("stock mismatch")
            if not data:
                logger.warning("东财 K 线无 data：%s %s", code, payload.get("rc"))
                return []
            klines = data.get("klines", [])
            if not klines:
                return []

            results: list[HistoricalQuote] = []
            for line in klines[-days:]:
                parts = line.split(",")
                if len(parts) < 11:
                    continue
                try:
                    trade_date = parts[0]
                    close = _number(parts[2])
                    pct_change = _number(parts[8])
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
                            change_amount=_number(parts[9]),
                            open_price=_number(parts[1]),
                            high_price=_number(parts[3]),
                            low_price=_number(parts[4]),
                            previous_close=previous_close,
                            volume=_number(parts[5]),
                            amount=_number(parts[6]),
                            turnover_rate=_number(parts[10]),
                            amplitude=_number(parts[7]),
                        )
                    )
                except (ValueError, IndexError):
                    continue
            if not results:
                raise ValueError("invalid kline format")
            return results
