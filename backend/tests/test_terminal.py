import unittest

import test_intraday
from fastapi.testclient import TestClient

from app.main import app
from app.services import terminal
from app.storage import database


class Terminal(unittest.TestCase):
    setUp = test_intraday.Radar.setUp

    def test_directory_and_cycle(self):
        with database.connection() as c:
            for i in range(2):
                c.execute(
                    """INSERT INTO market_observations
                        (trade_date,code,name,exchange,industry,captured_at)
                        VALUES(?,?,?,'SSE','电子',?)""",
                    (self.day, str(600000 + i), "生益" + str(i), self.day),
                )
            for i, score in enumerate([40, 50, 45, 62]):
                c.execute(
                    "INSERT INTO mood VALUES(?,601,?,50,1,3200,'eastmoney','[]')",
                    (f"2026-10-{25 + i}", score),
                )
        client = TestClient(app)
        self.assertEqual(len(client.get("/api/v1/symbols").json()), 2)
        last = client.get("/api/v1/cycle").json()["trend"][-1]
        self.assertEqual((last["phase"], last["delta"]), ("回暖", 17))
        self.assertEqual(client.get("/api/v1/version").json()["version"], terminal.VERSION)

    def test_leaders(self):
        rows = [
            dict(code=code, name=code, industry="电子", m=m, move=move, w=w, multiple=3)
            for code, m, move, w in [
                ("A", 600, 1, 1),
                ("A", 600, 1, 3),
                ("B", 605, 1, 1),
                ("B", 606, 1, 1),
                ("C", 607, -1, 1),
                ("D", 620, 1, 1),
            ]
        ]
        leaders = terminal.leadership(rows)
        self.assertEqual(len(leaders), 3)
        self.assertEqual((leaders[0]["code"], leaders[0]["following"], leaders[0]["times"]), ("A", 1, 1))
        self.assertEqual(terminal.phase(54, -12), "退潮")

    def test_next_open_and_cost(self):
        rows = [
            dict(day=str(i), open=v, close=v, low=v - 1, high=v + 1)
            for i, v in enumerate([8, 9, 10, 11, 12, 7, 6, 8])
        ]
        for strategy in ("ma", "breakout"):
            r = terminal.simulate(rows, "0", "9", 2, 3, 100000, 5, 3, strategy)
            buy, sell = r["trades"][:2]
            self.assertEqual((buy["signal"], buy["day"]), ("3", "4"))
            self.assertEqual(buy["qty"] % 100, 0)
            self.assertGreater(buy["price"], 12)
            self.assertLess(sell["pnl"], 0)
            self.assertLess(r["drawdown"], 0)
            self.assertEqual(r["win"], 0)
        rows[4].update(high=12, low=12)
        r = terminal.simulate(rows, "0", "4", 2, 3, 100000, 5, 3, "ma")
        self.assertEqual((r["skipped"], r["holding"]), (1, 0))

    def test_bar_source(self):
        client = TestClient(app)
        path = "/api/v1/backtest?code=600000"
        self.assertEqual(client.get(path).status_code, 422)
        with database.connection() as c:
            for i in range(1, 27):
                c.execute(
                    """INSERT INTO bars(code,day,open,high,low,close,volume)
                  VALUES('600000',?,?,?,1,?,1000)""",
                    (f"2026-10-{i:02}", i, i + 1, i),
                )
        self.assertEqual(client.get(path + "&fast=20&slow=10").status_code, 422)
        self.assertEqual(len(client.get(path).json()["curve"]), 5)
