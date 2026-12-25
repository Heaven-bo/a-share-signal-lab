from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app.services import desk
from app.services.market.overview import dashboard, stock_signals
from app.storage import database


class SnapshotCounts(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        settings = replace(database.settings, database_path=tmp.name + "/prices.db")
        self.enterContext(patch.object(database, "settings", settings))
        database.initialize_database()

    def quote(self, c, code, pct, name="样本", volume=100, price=11):
        c.execute(
            """INSERT OR REPLACE INTO market_observations
        (trade_date,code,name,exchange,industry,price,pct_change,volume,high_price,previous_close,captured_at)
        VALUES('2026-10-21',?,?,'SH','电子',?,?,?,11,10,'2026-10-21T14:00:00+08:00')""",
            (code, name, price, pct, volume),
        )

    def test_reopened_and_resealed(self):
        with database.connection() as c:
            self.quote(c, "600001", 10)
            c.execute("""INSERT INTO daily_signals(trade_date,code,name,is_limit_up,is_gt5,first_seen_at,last_seen_at)
            VALUES('2026-10-21','600001','样本',1,1,'10:00','10:00')""")
        self.assertEqual(dashboard()["today"]["limit_up_count"], 1)
        with database.connection() as c:
            self.quote(c, "600001", 6, price=10.6)
        snapshot = dashboard()
        self.assertTrue(desk.screen()["items"][0]["broken"])
        self.assertEqual(snapshot["today"]["limit_up_count"], 0)
        self.assertEqual(snapshot["today"]["gainers_5_ex_limit_up"], 1)
        self.assertEqual(snapshot["history"][-1]["limit_up_count"], 0)
        self.assertEqual(snapshot["sectors"][0]["limit_up_count"], 0)
        self.assertEqual(stock_signals("limit_up")["items"], [])
        with database.connection() as c:
            self.assertEqual(c.execute("SELECT is_limit_up FROM daily_signals").fetchone()[0], 1)
            self.quote(c, "600001", 10)
        self.assertEqual(dashboard()["today"]["limit_up_count"], 1)
        self.assertEqual(desk.screen()["items"][0]["streak"], 1)

    def test_snapshot_without_signal_rows(self):
        with database.connection() as c:
            self.quote(c, "600001", 9.97)
            self.quote(c, "600002", 4.97, "*st样本")
            self.quote(c, "600003", 6)
            self.quote(c, "600004", 10, volume=0)
            self.quote(c, "600005", 10, price=None)
            self.quote(c, "600006", None)
        board = desk.screen()
        expected = {r["code"] for r in board["items"] if r["streak"]}
        self.assertEqual(expected, {"600001", "600002"})
        data = dashboard()
        self.assertEqual(data["today"]["limit_up_count"], len(expected))
        self.assertEqual(data["today"]["captured_at"], board["captured_at"])
        self.assertEqual(data["today"]["gainers_5_ex_limit_up"], 1)
        self.assertEqual({r["code"] for r in data["signals"] if r["is_limit_up"]}, expected)
        self.assertEqual({r["code"] for r in stock_signals("limit_up")["items"]}, expected)

    def test_dashboard_does_not_truncate_large_ladder(self):
        with database.connection() as c:
            for code in range(600001, 600103):
                self.quote(c, str(code), 10)
        self.assertEqual(len(dashboard()["signals"]), 102)
        self.assertEqual(len(stock_signals("limit_up", 10)["items"]), 10)
