"""自动选择实时行情源。"""

from __future__ import annotations

from .eastmoney import EastmoneyProvider, QuoteBatch
from .sina import SinaProvider


class MarketDataProvider:
    """优先使用全量单请求行情；失败时自动切换到独立的分页备用源。"""

    source_name = "eastmoney-with-sina-fallback"

    def __init__(self) -> None:
        self.eastmoney = EastmoneyProvider()
        self.sina = SinaProvider()

    async def fetch_main_board_quotes(self) -> QuoteBatch:
        try:
            return await self.eastmoney.fetch_main_board_quotes()
        except RuntimeError as eastmoney_error:
            try:
                return await self.sina.fetch_main_board_quotes()
            except RuntimeError as sina_error:
                raise RuntimeError(
                    f"全部公开行情源不可用（东财：{eastmoney_error}；新浪：{sina_error}）"
                ) from sina_error

