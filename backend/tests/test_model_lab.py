import json
import zlib
from datetime import date, datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import test_intraday
from fastapi.testclient import TestClient

from app.main import app
from app.models import factors, learning
from app.providers.eastmoney import CN_TZ
from app.services import model_lab, research
from app.storage import database


class ModelLab(TestCase):
    setUp = test_intraday.Radar.setUp

    def seed(self, n=85, total=80):
        days = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(n)]
        rng = np.random.default_rng(712)
        with database.connection() as c:
            c.executemany("INSERT INTO sessions VALUES(?)", [(day,) for day in days])
            rows = []
            for j in range(total):
                prev = 30
                for d in days:
                    op = prev * (1 + rng.normal(0, 0.01))
                    move = np.clip(rng.normal(0, 4), -9, 9)
                    cl = prev * (1 + move / 100)
                    rows.append(
                        (
                            str(600000 + j),
                            d,
                            op,
                            max(op, cl) + 0.1,
                            min(op, cl) - 0.1,
                            cl,
                            float(move),
                            100,
                            1e6 + j,
                        )
                    )
                    prev = cl
            c.executemany("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?)", rows)
        return days

    def test_sources_and_cutoff(self):
        days = self.seed(65, 40)
        with database.connection() as c:
            d = days[60]
            c.execute(
                """INSERT INTO market_observations(trade_date,code,name,exchange,price,volume,
                      turnover_rate,captured_at) VALUES(?,'600000','A','SH',999,1,8,?)""",
                (d, d + "T14:59"),
            )
            c.execute("INSERT INTO pulse_log VALUES(?,600,5,'600000','A','电子',10,1,3,1,6,2000)", (d,))
            c.execute("INSERT INTO mood VALUES(?,900,1,54,0,40,'eastmoney','[]')", (d,))
            c.execute(
                "INSERT INTO archive VALUES(?,900,?)",
                (d, research.pack({"600000": [0, 1, 100000, 500, "eastmoney", 0, 0, 1000, 0, 0]})),
            )
            c.executemany(
                "INSERT INTO constituents VALUES(?,?,'电子',10)", [(d, str(600000 + k)) for k in range(5)]
            )
            c.execute("INSERT INTO rotations VALUES(?,600,5,'电子',2,4,1,10,3)", (d,))
            p = factors.panel(c, days)
            a, valid = factors.features(c, p, 60)
            self.assertEqual(a.shape, (40, 81))
            self.assertEqual(len(set(factors.NAMES)), 81)
            self.assertTrue(valid.all())
            self.assertTrue(np.isnan(a[0, -13]))
            self.assertTrue(np.isfinite(a[0, -12]))
            self.assertEqual(a[0, -8], 3)
            self.assertEqual(a[0, -4], 1)
            self.assertEqual(a[0, -1], 0.5)
            self.assertTrue(np.isnan(a[1, -1]))
            p.values[:, 61:] = 1e7
            b, _ = factors.features(c, p, 60)
            np.testing.assert_equal(a, b)
            c.execute("UPDATE market_observations SET captured_at=?", (d + "T15:01",))
            self.assertEqual(factors.panel(c, days).values[3, 60, 0], 999)

    def test_labels_and_no_shift(self):
        days = self.seed(8, 35)
        with database.connection() as c:
            p = factors.panel(c, days)
        p.values[:4] = 10
        p.values[3, 3, 0] = 9.1
        p.values[3, 5, 0] = 10.5
        p.values[3, 4, 1] = np.nan
        p.values[0, 1, 2] = 11
        y = factors.outcome(p, 0)
        self.assertAlmostEqual(y[1][0], 5)
        self.assertAlmostEqual(y[2][0], -9)
        self.assertTrue(np.isnan(y[0][1]) and np.isnan(y[0][2]))
        self.assertIsNone(factors.outcome(p, 3))

    def test_date_purge_and_ties(self):
        dates = np.repeat(np.arange(70), 4)
        for train, test in learning.splits(dates):
            self.assertLess(dates[train].max() + 5, dates[test].min())
            self.assertEqual(len(test) % 4, 0)
        np.testing.assert_equal(learning.percentile([1, 1, 1]), [50, 50, 50])

    def test_real_models_and_archive(self):
        days = self.seed(95)
        at = datetime.fromisoformat(days[89] + "T16:05").replace(tzinfo=CN_TZ)
        self.assertIn("研究完成", model_lab.run_lab(at))
        client = TestClient(app)
        body = client.get("/api/v1/lab").json()
        self.assertEqual(body["current"]["mode"], "live")
        self.assertEqual(body["report"]["status"], "research")
        self.assertEqual(len(body["coverage"]), 81)
        self.assertGreaterEqual(len(body["report"]["folds"]), 3)
        for f in body["report"]["folds"]:
            self.assertLess(f["labelEnd"], f["start"])
        self.assertEqual(body["tracking"]["days"], 0)
        self.assertEqual(len(body["items"][0]["values"]), 81)
        self.assertIsNone(body["items"][0]["ret"])
        self.assertIn("只核对", model_lab.run_lab(at))
        model_lab.settle(days[:94])
        with database.connection() as c:
            records = c.execute("SELECT * FROM lab_runs").fetchall()
            self.assertEqual(len(records), 1)
            self.assertIsNone(records[0]["settled"])
            weights = json.loads(zlib.decompress(records[0]["artifact"]))["models"]
            self.assertIn("tree", weights["risk"])
            self.assertIn("weights", weights["early"])
            self.assertIn("tree", weights["trend"])
            self.assertEqual(len(weights["odd"]["trees"]), 64)
        model_lab.settle(days)
        risk = client.get("/api/v1/lab?task=risk").json()
        self.assertEqual(risk["current"]["target"], days[94])
        self.assertEqual(risk["tracking"]["days"], 1)
        self.assertIsNotNone(risk["items"][0]["ret"])
        with database.connection() as c:
            c.execute("UPDATE lab_runs SET mode='replay'")
            self.assertEqual(model_lab.tracking(c, "risk", learning.VERSION)["days"], 0)

    def test_input_and_insufficient_data(self):
        client = TestClient(app)
        self.assertEqual(client.post("/api/v1/lab/run").status_code, 403)
        with patch.object(model_lab, "start", return_value=False):
            self.assertEqual(client.post("/api/v1/lab/run", headers={"X-Radar": "1"}).status_code, 409)
        for suffix in ("task=bad", "code=aaa", "run=-1"):
            self.assertEqual(client.get("/api/v1/lab?" + suffix).status_code, 422)
        self.assertIn("日历", model_lab.run_lab(datetime.now(CN_TZ)))
        self.seed(32, 40)
        self.assertIn("训练样本", model_lab.run_lab(datetime.now(CN_TZ)))
        self.assertEqual(client.get("/api/v1/lab").json()["runs"], [])

    def test_home_gate(self):
        report = json.dumps({k: dict(auc=0.58, lr=0.53) for k in learning.TASKS})
        with database.connection() as c:
            for i in range(20):
                run = c.execute(
                    """INSERT INTO lab_runs(day,version,mode,settled,report)
                    VALUES(?,?,'live','done',?)""",
                    (f"2025-09-{i + 1:02d}", learning.VERSION, report),
                ).lastrowid
                c.execute("INSERT INTO lab_daily VALUES(?,'early',50,50,.2,.3,10)", (run,))
                c.execute("INSERT INTO lab_daily VALUES(?,'trend',50,50,.3,.2,10)", (run,))
                c.execute("INSERT INTO lab_daily VALUES(?,'risk',50,50,.2,.3,9)", (run,))
        self.assertEqual([x["task"] for x in model_lab.verified()], ["early"])
        with database.connection() as c:
            c.execute("UPDATE lab_runs SET mode='replay' WHERE id=1")
        self.assertEqual(model_lab.verified(), [])
