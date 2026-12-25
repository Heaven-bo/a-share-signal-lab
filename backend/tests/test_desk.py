from dataclasses import replace
from datetime import datetime
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app.services import desk
from app.storage import database


class Desk(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(database, "settings", replace(database.settings, database_path=tmp.name + "/d.db"))
        p.start()
        self.addCleanup(p.stop)
        database.initialize_database()
        database.initialize_database()
        with database.connection() as c:
            for i in range(1, 22):
                d = f"2026-10-{i:02}"
                c.execute("INSERT INTO sessions VALUES(?)", (d,))
                c.execute(
                    """INSERT INTO market_observations
                    (trade_date,code,name,exchange,industry,price,volume,pct_change,high_price,
                     low_price,open_price,previous_close,captured_at)
                    VALUES(?,'600001','样本','SSE','电子',?,500,?,11,9,10,10,?)""",
                    (d, 10 + i / 100, 10 if i >= 20 else 0, d + "T15:00:00+08:00"),
                )

    def test_ladder(self):
        result = desk.screen()
        self.assertEqual(result["promotion"], 100)
        self.assertEqual(result["items"][0]["streak"], 2)
        self.assertTrue(result["items"][0]["known"])
        with database.connection() as c:
            c.execute("UPDATE market_observations SET price=10,pct_change=0 WHERE trade_date='2026-10-21'")
            for m in (600, 601):
                c.execute(
                    "INSERT INTO pulse_log(day,m,w,code,move,multiple) VALUES('2026-10-21',?,5,'600001',1,3)",
                    (m,),
                )
        item = desk.screen()["items"][0]
        self.assertTrue(item["broken"])
        self.assertTrue(item["quiet"])
        self.assertEqual(desk.chart("600001")[-1]["hits"], 2)
        self.assertEqual(desk.quality()["total"], 1)

    def batch(self, d, h=10, m=30):
        q = SimpleNamespace(
            code="600001",
            price=10,
            name="样本",
            volume=100,
            pct_change=2,
            amount=10000,
            industry="电子",
            open_price=10.2,
            previous_close=10,
        )
        return SimpleNamespace(
            captured_at=datetime(2026, 10, d, h, m, tzinfo=desk.CN_TZ), source="eastmoney", quotes=[q]
        )

    def test_opening(self):
        with database.connection() as c:
            self.assertEqual(desk.save_opening(c, self.batch(19, 9, 25)), 1)
            self.assertEqual(desk.save_opening(c, self.batch(20, 9, 28)), 1)
            self.assertEqual(desk.save_opening(c, self.batch(20, 9, 30)), 0)
        r = desk.opening()["items"][0]
        self.assertEqual((r["gap"], r["ratio"]), (2, 1))

    def test_heat(self):
        with database.connection() as c:
            for m in (600, 601, 780):
                c.execute("INSERT INTO mood(day,m) VALUES('2026-10-21',?)", (m,))
                c.execute("INSERT INTO rotations VALUES('2026-10-21',?,5,'电子',3,8,?,NULL,0)", (m, m))
        result = desk.heat(5)["items"][0]["cells"]
        self.assertEqual((result[2]["m"], result[8]["m"]), (601, 780))

    def test_paper(self):
        desk.order("600001", "buy", 100)
        with self.assertRaises(desk.ServiceError):
            desk.order("600001", "buy", 100)
        with database.connection() as c:
            c.execute("UPDATE paper SET stamp='2026-10-20T09:00:00+08:00'")
            desk.match(c, self.batch(20))
            desk.match(c, self.batch(20))
            cash, pos = desk.book(c, "2026-10-20")
            self.assertLess(cash, 99000)
            self.assertEqual((pos["600001"]["qty"], pos["600001"]["available"]), (100, 0))
            self.assertEqual(desk.book(c, "2026-10-21")[1]["600001"]["available"], 100)
        desk.order("600001", "sell", 100)
        desk.cancel(2)
        self.assertEqual(desk.portfolio()["orders"][0]["state"], "已撤销")
