import json
import zlib
from unittest import TestCase
from unittest.mock import patch

import test_evidence
import test_intraday
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import evidence, research, research_actions
from app.storage import database


class QueryRegression(TestCase):
    setUp = test_intraday.Radar.setUp
    seed = test_evidence.Evidence.seed

    def test_overview_and_cache_revision(self):
        with TestClient(create_app(jobs_enabled=False)) as api:
            self.assertIsNone(api.get("/api/v1/overview").json()["today"])
            with database.connection() as c:
                self.seed(c)
            compact = api.get("/api/v1/overview")
            self.assertNotIn("signals", compact.json())
            self.assertEqual(len(compact.json()["trend"]), 3)
            self.assertEqual(compact.json()["today"], api.get("/api/v1/dashboard").json()["today"])
            again = api.get("/api/v1/overview")
            self.assertEqual(again.content, compact.content)
            self.assertEqual(again.headers["x-snapshot-cache"], "hit")
            self.assertNotEqual(again.headers["x-request-id"], compact.headers["x-request-id"])
            with database.connection() as c:
                c.execute("UPDATE market_observations SET volume=10, pct_change=10")
            self.assertEqual(api.get("/api/v1/overview").json()["today"]["limit_up_count"], 4)
            with patch("app.api.evidence.service.get_brief", side_effect=RuntimeError):
                self.assertEqual(api.get("/api/v1/brief").status_code, 500)
            self.assertEqual(api.get("/api/v1/brief").status_code, 200)

    def test_first_hit_and_scope(self):
        with database.connection() as c:
            days = self.seed(c)
            daily = evidence.prices(c, days[0], days[-1])
            rows = evidence.signals(c, days[20], 5, days[:20], daily)
            for kind in ["up", "down", "low", "high", "early"]:
                expected = [r["m"] for r in rows if evidence.matches(r, kind)]
                actual = evidence.study_rows(c, days[20], 5, "", kind, "", days[:20], daily)
                self.assertEqual([r["m"] for r in actual], expected)
                full = evidence.study(c, days[-1], 5, "", kind, "")
                single = evidence.study(c, days[-1], 5, "600001", kind, "")
                self.assertEqual(full, single)

    def test_minute_playback_archive_formats(self):
        row = [34500, 3.8, 1080, None, "sina", None, 1, 3, 4, 5]
        data = {"600002": [0] * 10, "600001": row, "600003": [1] * 10}
        with database.connection() as c:
            frames = [research.pack(data), zlib.compress(json.dumps(data).encode()), research.pack({})]
            for m, frame in enumerate(frames, 575):
                c.execute("INSERT INTO archive VALUES(?,?,?)", (self.day, m, frame))
        result = research_actions.minutes(self.day, "600001")
        self.assertEqual([r["m"] for r in result], [575, 576])
        for r in result:
            self.assertEqual((r["pct"], r["net"], r["speed"][5]), (3.8, None, 3))
        self.assertEqual(research_actions.minutes(self.day, "600004"), [])
