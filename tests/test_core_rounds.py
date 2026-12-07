"""维护边界回归：纯核心/假窗口，临时数据，无真实用户数据或网络。"""
import builtins
import concurrent.futures
import datetime as dt
import json
import math
import os
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import data as api
from core import cloud
from ui import study_daily


class PrecisionTests(unittest.TestCase):
    def test_frequent_heartbeat_preserves_fractional_seconds(self):
        data = api._default_data()
        start = dt.datetime(2026, 10, 10, 12)
        for _ in range(100):
            api.add_study_span(data, start, 1.2)
            api.add_study_span_key(data, start, 1.2, "math")
            start += dt.timedelta(seconds=1.2)
        self.assertEqual(api.get_study_seconds(data, "2026-10-10"), 120)
        self.assertEqual(api.get_study_by_key(data, "2026-10-10", "math"), 120)

    def test_subsecond_pause_resume_is_not_discarded(self):
        data = api._default_data()
        start = dt.datetime(2026, 10, 10, 12)
        for _ in range(10):
            api.add_study_span(data, start, 0.2)
            api.add_study_span_key(data, start, 0.2, "math")
            start += dt.timedelta(seconds=1)
        self.assertEqual(api.get_study_seconds(data, "2026-10-10"), 2)
        self.assertEqual(api.get_study_by_key(data, "2026-10-10", "math"), 2)

    def test_midnight_split_conserves_total_and_category(self):
        data = api._default_data()
        start = dt.datetime(2026, 10, 10, 23, 59, 59, 500000)
        api.add_study_span(data, start, 2)
        api.add_study_span_key(data, start, 2, "math")
        self.assertEqual(data["study_time"], {"2026-10-10": 0.5, "2026-10-11": 1.5})
        self.assertEqual(sum(data["study_time"].values()), 2)
        self.assertEqual(sum(d["math"] for d in data["study_by_key"].values()), 2)
        self.assertEqual(api.total_study_seconds(data), 2)
        self.assertEqual(api.month_study_seconds(data, 2026, 10), 2)
        self.assertEqual(api.week_study_seconds(data, "2026-10-11"), 2)

    def test_live_display_combines_saved_and_pending_fraction(self):
        data = api._default_data()
        data["study_time"]["2026-10-11"] = 0.5
        data["study_by_key"]["2026-10-11"] = {"math": 0.5}
        now = dt.datetime(2026, 10, 11, 12)
        for key in (None, "math"):
            self.assertEqual(api.study_view_seconds(data, "2026-10-11", key=key,
                now=now, start_dt=now - dt.timedelta(seconds=0.5), elapsed=0.5), 1)

    def test_history_stays_frozen_and_future_remains_zero(self):
        data = api._default_data()
        data["study_time"] = {"2026-10-10": 22.5, "2026-10-12": 50}
        now = dt.datetime(2026, 10, 11, 12)
        kwargs = dict(now=now, start_dt=now - dt.timedelta(seconds=5), elapsed=5)
        self.assertEqual(api.study_view_seconds(data, "2026-10-10", **kwargs), 22)
        self.assertEqual(api.study_view_seconds(data, "2026-10-11", **kwargs), 5)
        self.assertEqual(api.study_view_seconds(data, "2026-10-12", **kwargs), 0)
        self.assertEqual(data["study_time"]["2026-10-12"], 50)

    def test_fraction_survives_save_reload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "data.json")
            data = api._default_data()
            start = dt.datetime(2026, 10, 10, 12)
            api.add_study_span(data, start, 0.5)
            api.save_data(data, path)
            reloaded = api.load_data(path)
            api.add_study_span(reloaded, start, 0.5)
            self.assertEqual(api.get_study_seconds(reloaded, "2026-10-10"), 1)


class LoadingTests(unittest.TestCase):
    def test_task_tags_reach_filter_without_changing_source(self):
        data = api._default_data()
        api.add_task(data, "2026-10-11", "math", "复习第六章", "线性代数")
        before = json.dumps(data)
        item = api.get_items(data, "2026-10-11", "math")[0]
        self.assertEqual(item["tag"], "线性代数")
        self.assertEqual(json.dumps(data), before)

    def test_invalid_duration_does_not_break_stats_after_restore(self):
        data = api.sanitize_remote({
            "study_time": {"2026-10-01": math.nan, "2026-10-02": math.inf,
                           "2026-10-03": -20, "2026-10-04": True, "2026-10-05": 12.5},
            "study_by_key": {"2026-10-05": {"math": math.inf, "english": 12.5}},
        })
        self.assertEqual(data["study_time"], {"2026-10-05": 12.5})
        self.assertEqual(data["study_by_key"]["2026-10-05"], {"english": 12.5})
        self.assertEqual(api.total_study_seconds(data), 12)


class DailyHeartbeatTests(unittest.TestCase):
    def window(self):
        start = dt.datetime(2026, 10, 10, 23, 59, 40).timestamp()
        return types.SimpleNamespace(data_store=api._default_data(),
            study_running=True, study_start_timestamp=start,
            study_start_dt=dt.datetime.fromtimestamp(start), _last_tick_ts=start + 29,
            current_date="2026-10-09", _update_timer_pill=mock.Mock(),
            _schedule_study_tick=mock.Mock(), after=mock.Mock())

    def test_save_failure_retry_never_double_counts(self):
        win = self.window()
        end = win.study_start_timestamp + 30
        with mock.patch.object(api, "save_data", side_effect=[OSError("locked"), None]):
            with self.assertRaises(OSError):
                study_daily.checkpoint(win, end)
            study_daily.checkpoint(win, end + 1)
        self.assertEqual(sum(win.data_store["study_time"].values()), 31)
        self.assertEqual(win.data_store["study_time"], {"2026-10-10": 20, "2026-10-11": 11})

    def test_failed_save_preserves_heartbeat_and_retries_next_tick(self):
        win = self.window()
        end = win.study_start_timestamp + 30
        with mock.patch.object(study_daily.time, "time", side_effect=[end, end + 1]), \
                mock.patch.object(api, "save_data", side_effect=[OSError("locked"), None]) as save:
            with self.assertRaises(OSError):
                study_daily.tick(win)
            self.assertEqual(win.after.call_count, 1)
            study_daily.tick(win)
        self.assertEqual(save.call_count, 2)
        self.assertEqual(win.after.call_count, 2)
        self.assertEqual(sum(win.data_store["study_time"].values()), 31)

    def test_paint_failure_preserves_heartbeat(self):
        win = self.window()
        win.study_running = False
        win._update_timer_pill.side_effect = RuntimeError("destroyed label")
        with self.assertRaises(RuntimeError):
            study_daily.tick(win)
        win.after.assert_called_once_with(1000, win._schedule_study_tick)

    def test_gap_retry_excludes_sleep_duration(self):
        win = self.window()
        end = win._last_tick_ts + 3600
        with mock.patch.object(api, "save_data", side_effect=[OSError("locked"), None]):
            with self.assertRaises(OSError):
                study_daily.checkpoint(win, end)
            win._last_tick_ts = end
            study_daily.checkpoint(win, end + 1)
        self.assertEqual(sum(win.data_store["study_time"].values()), 30)


class SnapshotTests(unittest.TestCase):
    def test_manual_and_background_backups_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            filename = "data_20261011_120000.json"
            barrier = threading.Barrier(8)
            def racing_open(path, mode="r", *args, **kwargs):
                # Force the old check-then-open race; atomic temporary publishing
                # does not open the final path in truncate mode.
                if os.path.basename(path) == filename and mode == "w":
                    barrier.wait(timeout=10)
                return builtins.open(path, mode, *args, **kwargs)
            with mock.patch.object(cloud, "onedrive_root", return_value=folder), \
                    mock.patch.object(cloud, "_snap_name", return_value=filename), \
                    mock.patch.object(cloud, "open", racing_open, create=True):
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                    paths = list(pool.map(lambda n: cloud.onedrive_backup({"revision": n}), range(8)))
                self.assertEqual(len(set(paths)), 8)
                self.assertEqual({cloud.onedrive_restore(p)["revision"] for p in paths}, set(range(8)))

    def test_failed_write_leaves_no_broken_snapshot(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(cloud, "onedrive_root", return_value=folder):
            good = cloud.onedrive_backup({"revision": 1})
            original_open = builtins.open
            original_fdopen = os.fdopen
            class BrokenWriter:
                def __init__(self, writer):
                    self.writer = writer
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    self.writer.close()
                def write(self, value):
                    self.writer.write(value[:3])
                    raise OSError("disk full")
            def bad_open(path, mode="r", *args, **kwargs):
                handle = original_open(path, mode, *args, **kwargs)
                return BrokenWriter(handle) if mode == "w" else handle
            def bad_fdopen(fd, *args, **kwargs):
                return BrokenWriter(original_fdopen(fd, *args, **kwargs))
            with mock.patch.object(cloud, "open", bad_open, create=True), \
                    mock.patch.object(cloud.os, "fdopen", bad_fdopen):
                with self.assertRaises(OSError):
                    cloud.onedrive_backup({"revision": 2})
            self.assertEqual([s["path"] for s in cloud.onedrive_backups()], [good])
            self.assertEqual(os.listdir(cloud.backup_dir()), [os.path.basename(good)])


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    print(f"CORE ROUND SCENARIOS: {result.testsRun}; PASSED: {result.wasSuccessful()}")
    sys.exit(0 if result.wasSuccessful() else 1)
