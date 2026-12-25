from datetime import date, timedelta
from unittest import TestCase
from unittest.mock import patch

import test_intraday
from fastapi.testclient import TestClient

from app.main import app
from app.models import predictive_model
from app.services import evidence, research
from app.storage import database


class Evidence(TestCase):
    setUp = test_intraday.Radar.setUp

    def seed(self, c):
        days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(31)]
        d = days[20]
        c.executemany("INSERT INTO sessions VALUES(?)", [(day,) for day in days])
        for code in ["600001", "600002", "600003", "600004"]:
            c.execute("INSERT INTO constituents VALUES(?,?,?,?)", (d, code, "电子", 10))
            c.execute(
                """INSERT INTO market_observations(trade_date,code,name,industry,exchange,price,
              previous_close,captured_at) VALUES(?,?,'测试','电子','SH',100,10,?)""",
                (d, code, d + "T14:59"),
            )
            for i, day in enumerate(days):
                price = 10 + i / 10 if i < 20 else 10 if i == 20 else 10.5
                if code == "600001" and i == 23:
                    price = 11
                c.execute(
                    "INSERT INTO bars(code,day,open,close,volume) VALUES(?,?,10,?,1)", (code, day, price)
                )
        for m, move, breadth, price in [(600, 1, 66, 10.2), (601, -1, 30, 11.8), (602, 1, 30, 10.7)]:
            c.execute("INSERT INTO mood VALUES(?,?,0,?,0,4,'sina','[0,0,4,0,0]')", (d, m, breadth))
            c.execute(
                """INSERT INTO pulse_log VALUES(?,?,5,'600001','样本','电子',?,?,3,1,6,NULL)""",
                (d, m, price, move),
            )
        return days

    def test_freeze_first_hit_and_separate_sides(self):
        with database.connection() as c:
            days = self.seed(c)
            data = evidence.brief(c)
            self.assertEqual(data["counts"], [1, 0, 1])
            self.assertEqual(data["low"][0]["hits"], 2)
            self.assertEqual(data["low"][0]["pos"], 10.5)
            self.assertEqual(data["low"][0]["regime"], "偏强")
            self.assertTrue(data["risk"][0]["high"])
            self.assertEqual(data["risk"][0]["regime"], "偏弱")
            self.assertIsNone(data["low"][0]["net"])
            c.execute("DELETE FROM bars WHERE day<?", (days[6],))
            self.assertEqual(evidence.brief(c)["unknown"], 1)
            self.assertEqual(evidence.brief(c)["low"], [])

    def test_relative_returns_and_no_future_benchmarks(self):
        with database.connection() as c:
            days = self.seed(c)

            def study(kind="low", phase="偏强"):
                return evidence.study(c, days[23], 5, "600001", kind, phase)["results"]

            self.assertIsNone(study()[1]["index"]["mean"])
            c.executemany("INSERT INTO benchmark VALUES(?,100,102)", [(d,) for d in days])
            result = study()
            self.assertEqual(result[1]["raw"]["mean"], 10)
            self.assertEqual(result[1]["index"]["mean"], 8)
            self.assertEqual(result[1]["sector"]["mean"], 5)
            self.assertEqual(result[1]["raw"]["n"], 1)
            self.assertEqual(result[2]["pending"], 1)
            self.assertEqual(study("down")[1]["raw"]["n"], 0)
            self.assertEqual(study("high", "偏弱")[1]["raw"]["n"], 1)
            c.execute("UPDATE bars SET close=9 WHERE code='600001' AND day=?", (days[22],))
            self.assertEqual(study()[1]["adverse"]["mean"], -10)
            c.execute("DELETE FROM bars WHERE code='600001' AND day=?", (days[22],))
            self.assertIsNone(study()[1]["adverse"]["mean"])
            self.assertEqual(study()[1]["raw"]["mean"], 10)
            c.execute("DELETE FROM constituents WHERE code='600004'")
            self.assertIsNone(study()[1]["sector"]["mean"])
            c.execute("UPDATE bars SET open=11 WHERE day=? AND code='600001'", (days[21],))
            self.assertEqual(study()[1]["limit"], 1)
            c.execute("DELETE FROM bars WHERE day=?", (days[21],))
            self.assertEqual(study()[1]["missing"], 1)
            self.assertEqual(study()[1]["raw"]["n"], 0)

    def test_net_requires_continuity_and_real_coverage(self):
        with database.connection() as c:
            day = self.seed(c)[20]
            for t in (597, 602):
                data = {
                    str(600000 + i): [0, 0, 0, t if i <= 3 else None, "eastmoney"] + [1] * 5
                    for i in range(1, 5)
                }
                c.execute("INSERT INTO archive VALUES(?,?,?)", (day, t, research.pack(data)))
            result = evidence.brief(c)
            self.assertEqual(result["flow"][0]["net"], 15)
            self.assertEqual(result["flow"][0]["covered"], 3)
            self.assertEqual(result["comparable"], 4)
            self.assertEqual(evidence.flows(c, day, 780, 5), ([], 0, 0))

    def test_date_weight_and_trend_gate(self):
        self.assertEqual(evidence.summarize([("d", 2), ("d", 2), ("e", 0)])["mean"], 1)
        self.assertIsNone(evidence.summarize([("d", 2)] * 40)["recent"])
        result = evidence.summarize([(str(i), i) for i in range(10, 30)])
        self.assertEqual((result["prior"], result["recent"]), (14.5, 24.5))

    def test_grouped_purged_folds(self):
        rows = [(i, i + 1) for _ in range(4) for i in range(30)]
        folds = list(predictive_model.date_folds(rows))
        self.assertEqual(len(folds), 5)
        for train, test in folds:
            self.assertLess(max(rows[i][1] for i in train), min(rows[i][0] for i in test))
            self.assertEqual(len(test), 4 * len(set(rows[i][0] for i in test)))
        records = [(d, d + 1, [1], 1) for d in range(30) for _ in range(10)]
        with patch.object(predictive_model, "_prepare_training_data", return_value=records):
            self.assertEqual(predictive_model.predictions()["meta"]["status"], "waiting")

    def test_empty_api_and_inputs(self):
        client = TestClient(app)
        self.assertIsNone(client.get("/api/v1/brief").json()["day"])
        self.assertEqual(client.get("/api/v1/study").json()["sampleDays"], 0)
        for query in ("w=4", "kind=invalid", "code=abc", "phase=test"):
            self.assertEqual(client.get("/api/v1/study?" + query).status_code, 422)

    def test_profile_excludes_ties_and_missing_minutes(self):
        with database.connection() as c:
            days = self.seed(c)
            for m in range(603, 611):
                c.execute("INSERT INTO mood VALUES(?,?,0,50,0,4,'sina','[]')", (days[20], m))
            c.execute("INSERT INTO mood VALUES(?,600,0,50,0,4,'sina','[]')", (days[21],))
            for code, m in [("600002", 600), ("600003", 610), ("600003", 607)]:
                c.execute(
                    "INSERT INTO pulse_log VALUES(?,?,5,?,'样本','电子',10,1,3,1,6,NULL)", (days[20], m, code)
                )
        r = evidence.profile("600001", 5)["records"][0]
        self.assertEqual((r["before"], r["same"], r["after"]), (0, 1, 1))
        with database.connection() as c:
            c.execute("DELETE FROM mood WHERE m=606")
        self.assertEqual(evidence.profile("600001", 5)["records"], [])
