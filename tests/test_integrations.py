import copy
import datetime as dt
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from integrations import dispatch, query, read_snapshot, read_stream
from integrations.calendar import render_agenda
from integrations.http_local import create_server

TODAY = "2026-02-28"
SECRET = "canary-content-for-tests"
FIXTURE = {"study_time": {TODAY: 145.8}, "settings": {"key": SECRET},
           "days": {TODAY: {"life": [{"text": "=1+1", "note": SECRET, "done": True}]}},
           "schedules": [{"id": "s1", "text": "整理周计划", "start": "2026-01-31",
                          "freq": "monthly", "done_dates": [TODAY]}],
           "diary": {TODAY: "写下今天的进度"}}


class IntegrationTests(unittest.TestCase):
    def test_aggregates_are_private_and_do_not_mutate(self):
        baseline = copy.deepcopy(FIXTURE)
        for name, expected in (("focus", {"seconds": 145}),
                               ("tasks", {"total": 1, "completed": 1}),
                               ("schedules", {"total": 1, "completed": 1})):
            self.assertEqual(query(FIXTURE, name, TODAY)["rows"], [{"date": TODAY, **expected}])
            self.assertNotIn(SECRET, json.dumps(query(FIXTURE, name, TODAY)))
        self.assertEqual(FIXTURE, baseline)

    def test_date_ranges_and_missing_values(self):
        self.assertEqual(query({}, "focus", "2026-02-27", TODAY)["rows"],
                         [{"date": "2026-02-27", "seconds": 0}, {"date": TODAY, "seconds": 0}])
        for first, last in (("not a date", TODAY), (TODAY, "2025-01-01"),
                            (TODAY, "2028-01-01"), ("20260228", TODAY)):
            with self.assertRaises(ValueError):
                query({}, "focus", first, last)

    def test_reviews_and_agenda_explicit_opt_in(self):
        for name in ("reviews", "agenda"):
            with self.assertRaises(PermissionError):
                query(FIXTURE, name, TODAY)
        rows = query(FIXTURE, "agenda", TODAY, allow_private_text=True)["rows"]
        self.assertEqual([row["kind"] for row in rows], ["task", "schedule"])
        self.assertNotIn(SECRET, json.dumps(rows))
        self.assertEqual(len({row["uid"] for row in rows}), 2)
        self.assertEqual(query(FIXTURE, "reviews", TODAY, allow_private_text=True)["rows"][0]["text"],
                         "写下今天的进度")

    def test_calendar_escapes_and_folds_utf8(self):
        rows = query(FIXTURE, "agenda", TODAY, allow_private_text=True)["rows"]
        rows[0]["title"] = "测试" * 80 + ",;\nX: spoof"
        output = render_agenda(rows, now=dt.datetime(2026, 2, 28, tzinfo=dt.timezone.utc))
        self.assertEqual(output.count("BEGIN:VEVENT"), 2)
        self.assertIn("DTSTART;VALUE=DATE:20260228\r\n", output)
        self.assertIn("DTEND;VALUE=DATE:20260301\r\n", output)
        self.assertNotIn("\r\nX:", output)
        self.assertTrue(all(len(s.encode("utf-8")) <= 75 for s in output.split("\r\n")))

    def test_dispatch_and_bad_snapshots(self):
        seen = []
        self.assertEqual(dispatch(FIXTURE, "focus", TODAY,
                                  sink=lambda value: seen.append(value) or "accepted"), "accepted")
        self.assertEqual(seen[0]["schema_version"], "1.0")
        with self.assertRaises(ValueError):
            read_stream(io.BytesIO(b"[]"))

    def test_cli_pipe_manifest_csv_and_no_overwrite(self):
        cli = [sys.executable, "-m", "integrations"]
        listing = json.loads(subprocess.check_output([*cli, "list"], encoding="utf-8"))
        self.assertTrue(next(item for item in listing["datasets"]
                             if item["name"] == "agenda")["private_text"])
        raw = json.dumps(FIXTURE).encode("utf-8")
        args = [*cli, "export", "agenda", "--input", "-", "--start", TODAY,
                "--format", "csv", "--allow-private-text"]
        csv = subprocess.check_output(args, input=raw).decode()
        self.assertIn("'=1+1", csv)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "existing.csv"
            p.write_text("unchanged")
            result = subprocess.run([*args, "--output", str(p)], input=raw, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(p.read_text(), "unchanged")

    def test_loopback_auth_and_private_views_blocked(self):
        token = "fixture-only-" * 4
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "fixture.json"
            path.write_text(json.dumps(FIXTURE), encoding="utf-8")
            self.assertEqual(read_snapshot(path), FIXTURE)
            with create_server(path, token) as server:
                self.assertEqual(server.server_address[0], "127.0.0.1")
                runner = threading.Thread(target=server.serve_forever, daemon=True)
                runner.start()
                origin = f"http://127.0.0.1:{server.server_port}"
                def call(path, headers=None):
                    with urlopen(Request(origin + path, headers=headers or {}), timeout=3) as r:
                        return json.load(r)
                auth = {"Authorization": "Bearer " + token}
                try:
                    for route, headers, status in (("/v1/datasets", {}, 401),
                            (f"/v1/reviews?start={TODAY}", auth, 404),
                            ("/v1/datasets", {**auth, "Origin": "https://example.invalid"}, 403),
                            (f"/v1/focus?start={TODAY}&start={TODAY}", auth, 400)):
                        with self.assertRaises(HTTPError) as ctx:
                            call(route, headers)
                        self.assertEqual(ctx.exception.code, status)
                        ctx.exception.close()
                    self.assertEqual(call(f"/v1/focus?start={TODAY}", auth)["rows"][0]["seconds"], 145)
                finally:
                    server.shutdown()
                    runner.join()
