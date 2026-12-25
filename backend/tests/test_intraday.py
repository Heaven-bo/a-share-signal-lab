import asyncio
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.jobs.collector import CN_TZ, MarketCollector
from app.providers.eastmoney import Quote, QuoteBatch
from app.services import intraday
from app.services.market.insight import market_insight
from app.storage import database


class Radar(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        settings = replace(
            database.settings, database_path=str(self.path / "test.db"), tick_dir=temp.name, keep_days=2
        )
        for mod in [database, intraday]:
            mock = patch.object(mod, "settings", settings)
            mock.start()
            self.addCleanup(mock.stop)
        database.initialize_database()
        database.initialize_database()
        self.day = "2026-10-28"

    def sample(self, conn, minute, source="eastmoney", day=28):
        quotes = []
        for i in range(3):
            code = str(600000 + i)
            conn.execute(
                """INSERT OR IGNORE INTO market_observations
                (trade_date,code,name,exchange,industry,captured_at) VALUES(?,?,?,'SH','电网',?)""",
                (self.day, code, code, self.day),
            )
            quotes.append(
                SimpleNamespace(
                    code=code,
                    pct_change=(1 if i == 1 else -1) if minute >= 4 else 0,
                    amount=100000000 * (1 + minute) if not i else 1000 * (1 + minute + 4 * (minute >= 4)),
                    main_net=None if i == 2 else 200 * minute,
                )
            )
        intraday.record(
            conn, QuoteBatch(datetime(2026, 10, day, 9, 30 + minute, tzinfo=CN_TZ), quotes, source)
        )

    def test_spikes(self):
        folder = self.path / self.day
        folder.mkdir()
        (folder / "0933.csv").write_text("code,side,amount\n600001,B,900\n600001,S,100\n")
        with database.connection() as conn:
            for m in [0, 1, 2, 3, 4, 4]:
                self.sample(conn, m)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM minutes").fetchone()[0], 15)
            result = intraday.rank(conn, self.day)
            self.assertEqual(result["by_industry"][0]["hits"], 2)
            stocks = result["top_stocks"]
            self.assertEqual([s["code"] for s in stocks], ["600001", "600002"])
            self.assertEqual(stocks[0]["main_net"], 200)
            self.assertEqual(stocks[0]["tick_net"], 800)
            self.assertEqual(stocks[0]["multiple"], 5)
            self.assertIsNone(stocks[1]["tick_net"])
            self.assertIsNone(stocks[1]["main_net"])

    def test_gaps(self):
        with database.connection() as conn:
            for m in [0, 1, 2, 4]:
                self.sample(conn, m)
            self.assertFalse(intraday.rank(conn, self.day)["top_stocks"])
            self.sample(conn, 3)
            self.sample(conn, 4, "sina")
            self.assertFalse(intraday.rank(conn, self.day)["top_stocks"])
            conn.execute("UPDATE minutes SET m=780 WHERE m=574")
            self.assertFalse(intraday.rank(conn, self.day)["top_stocks"])
            for day in [29, 30]:
                self.sample(conn, 1, day=day)
            self.assertEqual(conn.execute("SELECT MIN(day) FROM minutes").fetchone()[0], "2026-10-29")

    def test_full(self):
        self.assertEqual(market_insight()["meta"]["status"], "waiting")
        collector = MarketCollector()
        quotes = [
            Quote(
                str(600000 + i),
                "样本",
                "SH",
                "行业",
                10,
                1,
                0,
                10,
                10,
                10,
                10,
                100,
                20000,
                1,
                1,
                100,
                100,
                False,
                False,
            )
            for i in range(3000)
        ]
        for m in range(5):
            for i, q in enumerate(quotes):
                spike = m == 4 and i < 3
                quotes[i] = replace(
                    q, pct_change=1.5 if spike else 1, amount=q.amount + (4000 if spike else 1000)
                )
            collector.provider.fetch_main_board_quotes = AsyncMock(
                return_value=QuoteBatch(datetime(2026, 10, 28, 10, m, tzinfo=CN_TZ), quotes)
            )
            r = asyncio.run(collector.refresh())
            self.assertEqual(r["status"], "success", r)
        self.assertEqual(len(market_insight()["capital_flow"]["top_stocks"]), 3)

    def test_paged_quotes(self):
        import httpx

        from app.providers.eastmoney import EastmoneyProvider

        def respond(request):
            start = (int(request.url.params["pn"]) - 1) * 100
            rows = [
                dict(
                    f12=str(600000 + i + (1000 if i >= 2000 else 0)),
                    f14="测试",
                    f62=0 if i == 0 else "-",
                    f124=1793151000,
                )
                for i in range(start, start + 100)
            ]
            return httpx.Response(200, json={"data": {"total": 2500, "diff": rows}})

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch("app.providers.eastmoney.httpx.AsyncClient", return_value=client):
            batch = asyncio.run(EastmoneyProvider().fetch_main_board_quotes())
        self.assertEqual(len(batch.quotes), 2500)
        self.assertEqual(batch.quotes[0].main_net, 0)
        self.assertIsNone(batch.quotes[1].main_net)
