import ast
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import test_intraday
from fastapi.testclient import TestClient

from app.main import create_app
from app.storage import database


class Architecture(TestCase):
    setUp = test_intraday.Radar.setUp

    def test_public_contract(self):
        paths = create_app(jobs_enabled=False).openapi()["paths"]
        expected = json.loads(Path(__file__).with_name("v15_contract.json").read_text())
        actual = {
            verb.upper() + " " + path: [
                [x["in"], x["name"], x["required"], {k: v for k, v in x["schema"].items() if k != "title"}]
                for x in item.get("parameters", [])
            ]
            for path, ops in paths.items()
            for verb, item in ops.items()
        }
        for key, value in expected.items():
            self.assertEqual(sorted(actual[key]), sorted(value), key)

    def test_factory_and_errors(self):
        a = create_app(jobs_enabled=False)
        b = create_app(jobs_enabled=False)
        self.assertIsNot(a.state.collector, b.state.collector)
        with TestClient(a) as client:
            self.assertEqual(a.state.tasks, [])
            self.assertEqual(client.get("/readyz").status_code, 200)
            response = client.get("/api/v1/desk/heat?w=2")
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["request_id"], response.headers["x-request-id"])
            self.assertEqual(client.post("/api/v1/desk/cancel?id=1").status_code, 403)
            for path in ("active-cap", "micro-cap", "market-insight", "stocks", "dashboard", "dragon-picks"):
                self.assertEqual(client.get("/api/v1/" + path).status_code, 200, path)

    def test_upgrade_keeps_existing_rows(self):
        with database.connection() as c:
            c.execute("DROP TABLE schema_migrations")
            c.execute("INSERT INTO favorites VALUES('600001')")
            c.execute("INSERT INTO paper(id,qty) VALUES(5,100)")
            c.execute("INSERT INTO lab_runs(id,version) VALUES(7,'legacy')")
        database.initialize_database()
        database.initialize_database()
        with database.connection() as c:
            self.assertEqual(c.execute("SELECT code FROM favorites").fetchone()[0], "600001")
            self.assertEqual(c.execute("SELECT qty FROM paper WHERE id=5").fetchone()[0], 100)
            self.assertEqual(c.execute("SELECT version FROM lab_runs WHERE id=7").fetchone()[0], "legacy")
            self.assertEqual(c.execute("SELECT count(*) FROM schema_migrations").fetchone()[0], 2)
            self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_migration_rollback(self):
        with TemporaryDirectory() as tmp, sqlite3.connect(":memory:") as c:
            (Path(tmp) / "001.sql").write_text("CREATE TABLE example(id INTEGER);\nBAD SQL;\n")
            with self.assertRaises(sqlite3.Error), c:
                database.migrate(c, Path(tmp))
            self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name='example'").fetchone())

    def test_dependencies(self):
        root = Path(__file__).parents[1] / "app"
        for area in ("models", "storage", "services"):
            for path in (root / area).rglob("*.py"):
                imports = [
                    n.module or ""
                    for n in ast.walk(ast.parse(path.read_text()))
                    if isinstance(n, ast.ImportFrom)
                ]
                self.assertFalse(
                    any(x.startswith(("app.api", "fastapi", "app.main")) for x in imports), str(path)
                )
