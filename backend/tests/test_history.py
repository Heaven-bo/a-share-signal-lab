import asyncio
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, patch

import httpx
import test_intraday
from fastapi.testclient import TestClient

from app.jobs import history
from app.main import create_app
from app.providers.bao_history import parse_rows
from app.providers.eastmoney import CN_TZ
from app.providers.history import EastmoneyHistoryProvider
from app.services.research_actions import history as control
from app.storage import database
from app.storage import history as db


class Downloads(TestCase):
    def setUp(self):
        test_intraday.Radar.setUp(self)
        self.today = datetime.now(CN_TZ).date()
        self.days = [(self.today - timedelta(days=n)).isoformat() for n in (3, 2, 1)]
        self.now = int(time.time())
        self.p = AsyncMock()
        self.b = AsyncMock()
        with database.connection() as c:
            c.execute(
                """INSERT INTO market_observations(trade_date,code,name,exchange,captured_at)
                        VALUES(?,'600001','测试','SSE',?)""",
                (self.day, self.day),
            )
            c.executemany("INSERT INTO sessions VALUES(?)", [(d,) for d in self.days])
            c.execute("INSERT INTO history_ipo VALUES('600001',?)", (self.days[0],))
        control()

    def quote(self, day, price=10):
        return SimpleNamespace(
            trade_date=day,
            price=price,
            open_price=10,
            high_price=11,
            low_price=9,
            volume=10,
            amount=10000,
            pct_change=1,
        )

    def step(self, delta=0):
        self.now += delta
        with patch.object(history.time, "time", return_value=self.now):
            return asyncio.run(history.history_step(self.p, self.b))

    def state(self):
        with database.connection() as c:
            return tuple(c.execute("SELECT state,rows FROM history_queue").fetchone())

    def test_limited_then_backup_and_resume(self):
        req = httpx.Request("GET", "https://example.invalid")
        response = httpx.Response(429, request=req, headers={"Retry-After": "1200"})
        self.p.fetch_kline.side_effect = httpx.HTTPStatusError("private", request=req, response=response)
        self.b.fetch_kline.return_value = [self.quote(d) for d in self.days]
        self.step()
        self.assertEqual(self.state(), ("pending", 0))
        control(action="pause")
        self.assertFalse(self.step(10))
        control(action="resume")
        database.initialize_database()
        self.step()
        self.assertEqual(self.state(), ("done", 3))
        self.assertEqual(self.p.fetch_kline.await_count, 1)
        self.assertEqual(self.b.fetch_kline.await_count, 1)
        status = db.status()
        self.assertIn("429", status["errors"][0]["reason"])
        self.assertNotIn("private", str(status))
        self.assertEqual(status["sources"][0]["cooldown"], self.now - 10 + 1200)

    def test_single_bar_not_complete_and_exact_increment(self):
        self.p.fetch_kline.return_value = [
            self.quote(self.days[0]),
            self.quote(self.today.isoformat()),
            self.quote(self.days[1], -1),
        ]
        self.b.fetch_kline.return_value = [self.quote(self.days[0], 11), self.quote(self.days[2])]
        self.step()
        self.assertEqual(self.state(), ("pending", 1))
        self.assertFalse(self.step(1))
        self.step(6)
        self.assertEqual(self.state(), ("partial", 2))
        self.assertEqual(self.b.fetch_kline.await_args.kwargs["start_day"], self.days[1])
        self.assertEqual(db.status()["issues"][0]["first_gap"], self.days[1])
        self.step(3)
        control(action="repair")
        self.p.fetch_kline.return_value = [self.quote(self.days[1])]
        self.step()
        self.assertEqual(
            self.p.fetch_kline.await_args.kwargs, dict(start_day=self.days[1], end_day=self.days[1])
        )
        self.assertEqual(self.state(), ("done", 3))
        self.step(3)
        control()
        self.step()
        self.assertEqual(self.p.fetch_kline.await_count, 2)
        with database.connection() as c:
            self.assertEqual([r[0] for r in c.execute("SELECT close FROM bars")], [10, 10, 10])

    def test_retry_budget_and_manual_retry(self):
        self.p.fetch_kline.side_effect = TimeoutError()
        self.b.fetch_kline.return_value = []
        for n in range(4):
            self.step(40)
        self.assertEqual(self.state(), ("failed", 0))
        self.assertEqual(self.p.fetch_kline.await_count + self.b.fetch_kline.await_count, 4)
        self.step(40)
        self.assertFalse(db.status()["active"])
        control(action="retry")
        self.assertEqual(self.state(), ("pending", 0))
        self.assertEqual(db.status()["issues"], [])
        self.assertEqual(len(db.status()["errors"]), 4)

    def test_both_sources_cool_and_single_probe(self):
        with database.connection() as c:
            for source in db.SOURCES:
                for _ in range(5):
                    db.record_source(c, source, self.now, "请求超时")
        self.assertFalse(self.step(899))
        self.assertEqual(self.state(), ("pending", 0))
        self.p.fetch_kline.side_effect = TimeoutError()
        self.step(1)
        self.assertEqual(self.p.fetch_kline.await_count, 1)
        self.assertEqual(db.status()["sources"][0]["cooldown"], self.now + 900)
        self.b.fetch_kline.return_value = [self.quote(d) for d in self.days]
        self.step(31)
        self.assertEqual(self.state(), ("done", 3))
        self.assertEqual(db.status()["sources"][1]["streak"], 0)

    def test_unconfirmed_calendar_and_status_api(self):
        with database.connection() as c:
            c.execute("DELETE FROM sessions")
        self.p.fetch_kline.return_value = [self.quote(self.days[0])]
        self.step()
        self.assertEqual(self.state(), ("partial", 1))
        with TestClient(create_app(jobs_enabled=False)) as client:
            url = "/api/v1/research/history"
            self.assertIsNone(client.get(url).json()["issues"][0]["expected"])
            self.assertEqual(client.post(url + "?action=repair").status_code, 403)
            self.assertEqual(client.post(url + "?action=repair", headers={"X-Radar": "1"}).status_code, 409)

    def test_bao_volume_adjustment_and_suspension(self):
        record = dict(
            code="sh.600001",
            date=self.days[0],
            open="10",
            high="11",
            low="9",
            close="10",
            volume="1000",
            amount="10000",
            tradestatus="1",
            pctChg="2",
            adjustflag="3",
        )
        with self.assertRaises(ValueError):
            parse_rows("600001", "测试", "SSE", None, [dict(record, adjustflag="2")])
        rows = parse_rows(
            "600001",
            "测试",
            "SSE",
            None,
            [record, dict(record, date=self.days[1], tradestatus="0"), dict(record, date=self.days[2])],
        )
        self.assertEqual((rows[0].volume, rows[0].amount), (10, 10000))
        self.p.fetch_kline.return_value = []
        self.b.fetch_kline.return_value = rows
        self.step()
        self.step(6)
        self.assertEqual(self.state(), ("done", 2))
        with database.connection() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM bars").fetchone()[0], 2)

    def test_eastmoney_range_and_http_error(self):
        p = EastmoneyHistoryProvider()
        with patch("app.providers.history.httpx.AsyncClient") as client:
            get = client.return_value.__aenter__.return_value.get
            req = httpx.Request("GET", "https://example.invalid")
            get.return_value = httpx.Response(
                200,
                request=req,
                json={
                    "rc": 0,
                    "data": {"code": "600001", "klines": [self.days[0] + ",10,10,11,9,10,10000,20,2,0.2,1"]},
                },
            )
            rows = asyncio.run(
                p.fetch_kline(
                    "600001", "测试", "SSE", None, 751, start_day=self.days[0], end_day=self.days[-1]
                )
            )
            self.assertEqual(get.await_args.kwargs["params"]["beg"], self.days[0].replace("-", ""))
            self.assertEqual(rows[0].price, 10)
            get.return_value = httpx.Response(429, request=req)
            with self.assertRaises(httpx.HTTPStatusError):
                asyncio.run(p.fetch_kline("600001", "测试", "SSE", None, 751))

    def test_migrate_in_progress(self):
        import sqlite3
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp, sqlite3.connect(":memory:") as c:
            for f in sorted(database.MIGRATIONS.glob("*.sql"))[:3]:
                (Path(tmp) / f.name).write_bytes(f.read_bytes())
            database.migrate(c, Path(tmp))
            c.executemany(
                "INSERT INTO history_queue VALUES(?,3,?,?)",
                [("600001", "done", 1), ("600002", "failed", 0), ("600003", "pending", 0)],
            )
            c.execute("INSERT INTO history_state VALUES(1,1)")
            c.execute("INSERT INTO bars(code,day,close) VALUES('600001','2026-09-01',10)")
            c.commit()
            database.migrate(c)
            self.assertEqual(
                c.execute("SELECT state,rows FROM history_queue ORDER BY code").fetchall(),
                [("partial", 1), ("failed", 0), ("pending", 0)],
            )
            self.assertTrue(db.active(c))
            self.assertEqual(c.execute("SELECT close FROM bars").fetchone()[0], 10)

    def test_isolated_backup_process(self):
        import os

        from app.providers.bao_history import BaoHistory

        # Deterministic SDK stub, including its normally noisy stdout and IPC frames >64 KiB.
        (self.path / "baostock.py").write_text("""
from types import SimpleNamespace
def login():
    print('login success')
    return SimpleNamespace(error_code='0')
def logout():
    print('logout success')
def query_history_k_data_plus(code,fields,**kwargs):
    assert kwargs['adjustflag']=='3'
    class Result:
        error_code='0'
        def next(self):
            return self.count>0
        def get_row_data(self):
            self.count-=1
            return [code,kwargs['start_date'],'10','11','9','10','2','1000','10000','1','3']
    result=Result()
    result.fields=fields.split(',')
    result.count=1250
    return result
""")

        async def run():
            backup = BaoHistory()
            try:
                for code in ("600001", "000001"):
                    rows = await backup.fetch_kline(
                        code, "样本", "SSE", None, 1251, start_day=self.days[0], end_day=self.days[2]
                    )
                    self.assertEqual((len(rows), rows[0].code, rows[0].volume), (1250, code, 10))
            finally:
                await backup.close()

        with patch.dict(os.environ, {"PYTHONPATH": str(self.path)}):
            asyncio.run(run())

    def test_calendar_fallback_and_listing(self):
        days = [(self.today - timedelta(days=i)).isoformat() for i in range(1600)]
        self.b.request.return_value = (days, {"sh.600001": self.days[1], "sz.600002": "1999-01-01"})
        asyncio.run(history.metadata(self.b, self.today))
        with database.connection() as c:
            self.assertEqual(db.coverage(c, "600001", 3, self.today).expected, 2)
            self.assertEqual(db.coverage(c, "600002", 3, self.today).expected, 750)
        self.b.request.side_effect = TimeoutError()
        asyncio.run(history.metadata(self.b, self.today))
        self.assertIn("超时", db.status()["metadata"])
        with database.connection() as c:
            self.assertEqual(db.coverage(c, "600001", 3, self.today).expected, 2)
