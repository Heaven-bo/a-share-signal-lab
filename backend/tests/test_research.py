import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, patch

import test_intraday
from fastapi.testclient import TestClient

from app.jobs import tasks
from app.main import app
from app.providers.eastmoney import CN_TZ
from app.services import research
from app.storage import database


class Research(TestCase):
    setUp = test_intraday.Radar.setUp

    def seed(self, c):
        for code in ("600001", "600002"):
            c.execute(
                """INSERT INTO market_observations
                        (trade_date,code,name,exchange,industry,price,captured_at)
                        VALUES(?,?,'样本','SSE','电力',10,?)""",
                (self.day, code, self.day),
            )
            c.executemany(
                "INSERT INTO minutes VALUES(?,?,?,?,?,?,?,?)",
                [
                    (
                        self.day,
                        m,
                        code,
                        m * 60,
                        1 if m == 610 else 0,
                        (m - 570) * 1000 + (50000 if m == 610 else 0),
                        m * 100,
                        "eastmoney",
                    )
                    for m in range(570, 611)
                ],
            )

    def test_windows_and_same_slot(self):
        with database.connection() as c:
            self.seed(c)
            research.snapshot(c, self.day, 610)
            self.assertEqual(c.execute("SELECT count(*) FROM pulse_log").fetchone()[0], 10)
            for d in range(1, 6):
                c.execute(
                    "INSERT INTO archive VALUES(?,?,?)",
                    (
                        f"2026-10-0{d}",
                        610,
                        research.pack({"600001": [0, 0, 0, 0, "eastmoney"] + [51000] * 5}),
                    ),
                )
            research.snapshot(c, self.day, 610)
            self.assertEqual(c.execute("SELECT count(*) FROM pulse_log").fetchone()[0], 5)
            self.assertEqual(c.execute("SELECT count(*) FROM rotations").fetchone()[0], 0)
            c.execute("DELETE FROM minutes WHERE m=608")
            research.snapshot(c, self.day, 610)
            self.assertFalse(c.execute("SELECT 1 FROM pulse_log").fetchone())

    def test_calendar(self):
        with database.connection() as c:
            self.seed(c)
            research.snapshot(c, self.day, 610)
            days = [
                "2026-10-28",
                "2026-10-29",
                "2026-10-30",
                "2026-11-02",
                "2026-11-03",
                "2026-11-04",
                "2026-11-05",
                "2026-11-06",
                "2026-11-09",
                "2026-11-10",
                "2026-11-11",
            ]
            c.executemany("INSERT INTO sessions VALUES(?)", [(d,) for d in days])
            c.executemany(
                "INSERT INTO bars(code,day,close) VALUES('600001',?,?)",
                [(d, 10 + i) for i, d in enumerate(days)],
            )
            research.settle(c, days[3])
            self.assertEqual(c.execute("SELECT count(*) FROM outcomes").fetchone()[0], 10)
            research.settle(c, days[-1])
            research.settle(c, days[-1])
        result = research.report(3, "600001")
        self.assertEqual([x["mean"] for x in result["outcomes"]], [10, 30, 50, 100])
        self.assertEqual(result["sectors"][0]["first"], 610)
        self.assertEqual(result["profile"][0]["n"], 1)
        self.assertEqual(research.report(3, "600002")["outcomes"], [])

    def test_history_and_watch(self):
        with database.connection() as c:
            self.seed(c)
        client = TestClient(app)
        path = "/api/v1/research"
        self.assertEqual(client.post(path + "/favorite?code=600001").status_code, 403)
        client.headers.update({"X-Radar": "1"})
        self.assertEqual(client.post(path + "/favorite?code=600001").status_code, 200)
        self.assertEqual(client.get(path).json()["watch"][0]["code"], "600001")
        self.assertEqual(client.post(path + "/history?years=5").status_code, 200)
        client.post(path + "/history?action=pause")
        provider = AsyncMock()
        self.assertFalse(asyncio.run(tasks.history_step(provider)))
        client.post(path + "/history?years=5")
        provider.fetch_kline.return_value = [
            SimpleNamespace(
                trade_date=(datetime.now(CN_TZ).date() - timedelta(days=30)).isoformat(),
                price=10,
                volume=2,
                amount=4,
                open_price=9,
                high_price=10,
                low_price=8,
                pct_change=1,
            )
        ]
        asyncio.run(tasks.history_step(provider))
        self.assertEqual(client.get(path + "/bars?code=600001").json()[0]["close"], 10)
        self.assertEqual(provider.fetch_kline.await_args.args[-1], 1251)

    def test_alert(self):
        with database.connection() as c:
            self.seed(c)
            research.snapshot(c, self.day, 610)
            c.execute("INSERT INTO favorites VALUES('600001')")
        with (
            patch.object(tasks, "HOOK", "https://example.invalid"),
            patch.object(tasks, "datetime") as clock,
            patch.object(tasks.httpx, "AsyncClient") as client,
        ):
            clock.now.return_value = datetime(2026, 10, 28, 10, 10, tzinfo=CN_TZ)
            post = client.return_value.__aenter__.return_value.post
            post.return_value = SimpleNamespace(is_success=True, json=lambda: {"errcode": 0})
            asyncio.run(tasks.notify(self.day, 610))
            asyncio.run(tasks.notify(self.day, 610))
            self.assertEqual(post.await_count, 1)
            self.assertNotIn("600002", str(post.await_args))
