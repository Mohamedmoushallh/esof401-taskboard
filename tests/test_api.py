import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import main


class TaskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(main, "DATABASE", Path(tmp.name) / "test.db"))
        main.requests_by_status.clear()
        main.duration_seconds = 0
        self.client = self.enterContext(TestClient(main.app))

    def test_health(self):
        result = self.client.get("/health")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "ok")

    def test_lifecycle(self):
        r = self.client.post("/tasks", json={"title": "  Check Ali's notes  "})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["title"], "Check Ali's notes")
        self.assertEqual(self.client.get("/tasks").json(), [r.json()])
        url = "/tasks/" + str(r.json()["id"])
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get("/tasks").json(), [])
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_invalid_input(self):
        for title in ("   ", "a" * 121, None):
            self.assertEqual(self.client.post("/tasks", json={"title": title}).status_code, 422)
        self.assertEqual(self.client.get("/tasks").json(), [])

    def test_metrics_exclude_probes(self):
        self.client.get("/health")
        self.client.get("/metrics")
        self.client.get("/tasks")
        self.client.delete("/tasks/900")
        r = self.client.get("/metrics")
        self.assertIn("text/plain", r.headers["content-type"])
        self.assertIn('task_http_requests_total{code="200"} 1', r.text)
        self.assertIn('task_http_requests_total{code="404"} 1', r.text)
        self.assertIn("task_duration_seconds_count 2\n", r.text)
        self.assertGreater(main.duration_seconds, 0)

    def test_storage_failure_is_logged(self):
        with patch.object(main, "DATABASE", main.DATABASE.parent), self.assertLogs("taskboard", "ERROR") as logs:
            self.assertEqual(self.client.get("/health").status_code, 503)
            self.assertEqual(self.client.get("/tasks").status_code, 500)
        events = [json.loads(r.getMessage()) for r in logs.records]
        self.assertEqual(events[0]["status"], 503)
        self.assertEqual(events[-1]["status"], 500)


if __name__ == "__main__":
    unittest.main()
