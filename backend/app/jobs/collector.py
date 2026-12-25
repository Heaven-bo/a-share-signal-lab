from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.config import settings
from app.jobs.tasks import analyze
from app.providers import AkshareHistoryProvider, HistoricalQuote, MarketDataProvider
from app.services.desk import match, save_opening
from app.services.intraday import record
from app.storage.database import connection

logger = logging.getLogger(__name__)
CN_TZ = ZoneInfo(settings.market_timezone)


class MarketCollector:
    def __init__(self) -> None:
        self.provider = MarketDataProvider()
        self._lock = asyncio.Lock()
        self._backfill_lock = asyncio.Lock()
        self.last_error: str | None = None

    async def refresh(self) -> dict[str, object]:
        """下载一轮全主板行情，并原子更新行情与信号快照。"""
        if self._lock.locked():
            return {"status": "skipped", "reason": "上一轮采集仍在执行"}
        async with self._lock:
            started = datetime.now(CN_TZ)
            with connection() as conn:
                cursor = conn.execute(
                    "INSERT INTO refresh_runs(started_at, status, source) VALUES (?, 'running', ?)",
                    (started.isoformat(), self.provider.source_name),
                )
                run_id = cursor.lastrowid
            try:
                batch = await self.provider.fetch_main_board_quotes()
                if len(batch.quotes) < 2500:
                    raise RuntimeError("主板行情覆盖不足，保留上次快照")
                trade_date = batch.captured_at.date().isoformat()
                captured_at = batch.captured_at.isoformat()
                if 565 <= started.hour * 60 + started.minute < 570:
                    with connection() as conn:
                        n = save_opening(conn, batch) if started.date() == batch.captured_at.date() else 0
                        if not n:
                            raise RuntimeError("无有效竞价样本")
                        conn.execute(
                            """UPDATE refresh_runs SET source=?,trade_date=?,completed_at=?,
                           status='opening',stock_count=? WHERE id=?""",
                            (batch.source, trade_date, datetime.now(CN_TZ).isoformat(), n, run_id),
                        )
                    return dict(status="opening", stock_count=n)
                signals = [quote for quote in batch.quotes if quote.is_gt5 or quote.is_limit_up]
                with connection() as conn:
                    latest = conn.execute(
                        "SELECT MAX(captured_at) FROM market_observations WHERE trade_date=?", (trade_date,)
                    ).fetchone()[0]
                    if latest and datetime.fromisoformat(latest).replace(
                        tzinfo=None
                    ) > batch.captured_at.replace(tzinfo=None):
                        raise RuntimeError("报价早于已有快照，跳过过期批次")
                    record(conn, batch)
                    conn.executemany(
                        """
                        INSERT INTO market_observations (
                            trade_date, code, name, exchange, industry, price, pct_change,
                            change_amount, open_price, high_price, low_price, previous_close,
                            volume, amount, turnover_rate, amplitude, total_cap, circulating_cap, captured_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(trade_date, code) DO UPDATE SET
                            name=excluded.name, exchange=excluded.exchange, industry=COALESCE(excluded.industry, market_observations.industry),
                            price=excluded.price, pct_change=excluded.pct_change,
                            change_amount=excluded.change_amount, open_price=excluded.open_price,
                            high_price=excluded.high_price, low_price=excluded.low_price,
                            previous_close=excluded.previous_close, volume=excluded.volume,
                            amount=excluded.amount, turnover_rate=excluded.turnover_rate,
                            amplitude=excluded.amplitude, total_cap=excluded.total_cap,
                            circulating_cap=excluded.circulating_cap, captured_at=excluded.captured_at
                        """,
                        [
                            (
                                trade_date,
                                q.code,
                                q.name,
                                q.exchange,
                                q.industry,
                                q.price,
                                q.pct_change,
                                q.change_amount,
                                q.open_price,
                                q.high_price,
                                q.low_price,
                                q.previous_close,
                                q.volume,
                                q.amount,
                                q.turnover_rate,
                                q.amplitude,
                                q.total_cap,
                                q.circulating_cap,
                                captured_at,
                            )
                            for q in batch.quotes
                        ],
                    )
                    conn.executemany(
                        """
                        INSERT INTO daily_signals (
                            trade_date, code, name, industry, is_gt5, is_limit_up, first_seen_at,
                            last_seen_at, latest_price, latest_pct_change, highest_pct_change, latest_amount
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(trade_date, code) DO UPDATE SET
                            name=excluded.name, industry=COALESCE(excluded.industry, daily_signals.industry),
                            is_gt5=MAX(daily_signals.is_gt5, excluded.is_gt5),
                            is_limit_up=MAX(daily_signals.is_limit_up, excluded.is_limit_up),
                            last_seen_at=excluded.last_seen_at, latest_price=excluded.latest_price,
                            latest_pct_change=excluded.latest_pct_change,
                            highest_pct_change=MAX(daily_signals.highest_pct_change, excluded.highest_pct_change),
                            latest_amount=excluded.latest_amount
                        """,
                        [
                            (
                                trade_date,
                                q.code,
                                q.name,
                                q.industry,
                                int(q.is_gt5),
                                int(q.is_limit_up),
                                captured_at,
                                captured_at,
                                q.price,
                                q.pct_change,
                                q.pct_change,
                                q.amount,
                            )
                            for q in signals
                        ],
                    )
                    # 新浪等 fallback 源不返回行业，用该股票历史上最近一次非空行业回填
                    conn.execute(
                        """
                        UPDATE market_observations
                        SET industry = (
                            SELECT industry FROM market_observations AS mo2
                            WHERE mo2.code = market_observations.code
                              AND mo2.industry IS NOT NULL AND mo2.industry != ''
                            ORDER BY mo2.trade_date DESC
                            LIMIT 1
                        )
                        WHERE (industry IS NULL OR industry = '') AND trade_date = ?
                        """,
                        (trade_date,),
                    )
                    conn.execute(
                        """
                        UPDATE daily_signals
                        SET industry = (
                            SELECT mo.industry FROM market_observations mo
                            WHERE mo.trade_date = daily_signals.trade_date AND mo.code = daily_signals.code
                              AND mo.industry IS NOT NULL AND mo.industry != ''
                            LIMIT 1
                        )
                        WHERE (industry IS NULL OR industry = '') AND trade_date = ?
                        """,
                        (trade_date,),
                    )
                    conn.execute(
                        """
                        UPDATE refresh_runs
                        SET source=?, trade_date=?, completed_at=?, status='success', stock_count=?, signal_count=?, message=NULL
                        WHERE id=?
                        """,
                        (
                            batch.source,
                            trade_date,
                            datetime.now(CN_TZ).isoformat(),
                            len(batch.quotes),
                            len(signals),
                            run_id,
                        ),
                    )
                try:
                    if 0 <= (datetime.now(CN_TZ) - batch.captured_at).total_seconds() <= 120:
                        with connection() as conn:
                            conn.execute("BEGIN IMMEDIATE")
                            match(conn, batch)
                except Exception:
                    logger.exception("模拟委托处理失败")
                await analyze(batch.captured_at)
                self.last_error = None
                logger.info(
                    "采集成功：%s，主板 %s 只，信号 %s 只", trade_date, len(batch.quotes), len(signals)
                )
                return {
                    "status": "success",
                    "trade_date": trade_date,
                    "stock_count": len(batch.quotes),
                    "signal_count": len(signals),
                    "captured_at": captured_at,
                }
            except Exception as exc:  # 保留上一轮可用快照
                message = str(exc)
                self.last_error = message
                # 行情网页接口的 5xx/TLS 短暂失败不影响 Web 服务，保留上一轮数据并等待下一轮刷新。
                logger.warning("行情采集本轮失败，已保留上一轮快照：%s", message)
                with connection() as conn:
                    conn.execute(
                        "UPDATE refresh_runs SET completed_at=?, status='failed', message=? WHERE id=?",
                        (datetime.now(CN_TZ).isoformat(), message[:500], run_id),
                    )
                return {"status": "failed", "message": message}

    async def run_forever(self) -> None:
        while True:
            if self._is_collection_window():
                await self.refresh()
            interval = settings.refresh_seconds
            await asyncio.sleep(interval - (datetime.now(CN_TZ).timestamp() - 10) % interval)

    @staticmethod
    def _is_collection_window() -> bool:
        now = datetime.now(CN_TZ)
        m = now.hour * 60 + now.minute
        with connection() as c:
            day = now.date().isoformat()
            end = c.execute("SELECT max(day) FROM sessions").fetchone()[0]
            if end and end >= day and not c.execute("SELECT 1 FROM sessions WHERE day=?", (day,)).fetchone():
                return False
        return now.weekday() < 5 and (565 <= m <= 690 or 780 <= m <= 900)

    async def backfill(self, days: int = 10) -> dict[str, object]:
        """根据已有样本，回填每只股票的近 N 个交易日日线快照。"""
        if self._backfill_lock.locked():
            return {"status": "failed", "message": "已有历史回填任务正在执行"}
        async with self._backfill_lock:
            days = max(5, min(60, days))
            with connection() as conn:
                rows = conn.execute(
                    """
                    SELECT code, name, exchange, MAX(industry) AS industry
                    FROM market_observations
                    GROUP BY code
                    """
                ).fetchall()
                universe = [dict(row) for row in rows]

            if not universe:
                return {"status": "failed", "message": "当前没有股票样本，请先完成一次实时采集。"}

            provider = AkshareHistoryProvider()
            semaphore = asyncio.Semaphore(1)
            request_delay = 0.5
            all_quotes: list[HistoricalQuote] = []
            failed = 0
            failures: list[str] = []
            processed = 0
            total = len(universe)

            async def fetch_one(stock: dict[str, Any]) -> None:
                nonlocal failed, processed
                async with semaphore:
                    try:
                        quotes = await provider.fetch_kline(
                            stock["code"],
                            stock["name"],
                            stock["exchange"],
                            stock.get("industry"),
                            days,
                        )
                        if not quotes:
                            # 空响应可能是被限流，等待后重试一次
                            await asyncio.sleep(2.0)
                            quotes = await provider.fetch_kline(
                                stock["code"],
                                stock["name"],
                                stock["exchange"],
                                stock.get("industry"),
                                days,
                            )
                        all_quotes.extend(quotes)
                    except Exception as exc:
                        failed += 1
                        failures.append(f"{stock['code']}: {type(exc).__name__}")
                    finally:
                        processed += 1
                        if processed % 100 == 0 or processed == total:
                            logger.info(
                                "历史回填进度：%s/%s，已收集 %s 条快照", processed, total, len(all_quotes)
                            )
                        await asyncio.sleep(request_delay)

            await asyncio.gather(*(fetch_one(stock) for stock in universe))

            # 日线回填会带有 15:00 时间戳，不能让它提前覆盖今天的分钟采集。
            today = datetime.now(CN_TZ).date().isoformat()
            all_quotes = [q for q in all_quotes if q.trade_date < today]
            if not all_quotes:
                return {"status": "failed", "message": "未获取到任何历史 K 线数据"}

            with connection() as conn:
                conn.executemany(
                    """
                    INSERT INTO market_observations (
                        trade_date, code, name, exchange, industry, price, pct_change,
                        change_amount, open_price, high_price, low_price, previous_close,
                        volume, amount, turnover_rate, amplitude, captured_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(trade_date, code) DO UPDATE SET
                        name=excluded.name, exchange=excluded.exchange, industry=excluded.industry,
                        price=excluded.price, pct_change=excluded.pct_change,
                        change_amount=excluded.change_amount, open_price=excluded.open_price,
                        high_price=excluded.high_price, low_price=excluded.low_price,
                        previous_close=excluded.previous_close, volume=excluded.volume,
                        amount=excluded.amount, turnover_rate=excluded.turnover_rate,
                        amplitude=excluded.amplitude, captured_at=excluded.captured_at
                    """,
                    [
                        (
                            q.trade_date,
                            q.code,
                            q.name,
                            q.exchange,
                            q.industry,
                            q.price,
                            q.pct_change,
                            q.change_amount,
                            q.open_price,
                            q.high_price,
                            q.low_price,
                            q.previous_close,
                            q.volume,
                            q.amount,
                            q.turnover_rate,
                            q.amplitude,
                            f"{q.trade_date}T15:00:00+08:00",
                        )
                        for q in all_quotes
                    ],
                )

            logger.info(
                "历史回填完成：%s 只股票，共 %s 条快照，失败 %s 只",
                len(universe),
                len(all_quotes),
                failed,
            )
            return {
                "status": "success",
                "days": days,
                "stocks": len(universe),
                "inserted": len(all_quotes),
                "failed": failed,
                "sample_failures": failures[:5],
            }
