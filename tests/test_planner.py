"""行动建议使用真实日期、预估与优先级；查询不能改变用户数据。"""
import copy
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import data as data_api
from core.planner import build_day_plan, action_plan_text

DAY = "2026-10-11"
NOW = dt.datetime(2026, 10, 11, 12)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.data = data_api._default_data()
        self.data["sections"] = [{"key": "math", "name": "数学"}, {"key": "en", "name": "英语"}]
        self.data["days"] = {DAY: {"math": [
            {"text": "真题", "est": 60, "pinned": True},
            {"text": "错题", "est": 25, "due": "13:00"},
            {"text": "已完成", "est": 40, "done": True},
        ], "en": [{"text": "单词", "est": 15, "due": "11:00"},
                   {"text": "阅读", "done": False}]}}

    def plan(self, **kwargs):
        return build_day_plan(self.data, DAY, now=NOW, **kwargs)

    def test_summary_counts_known_and_unknown_separately(self):
        p = self.plan()
        self.assertEqual((p["total"], p["completed"], len(p["pending"])), (5, 1, 4))
        self.assertEqual((p["estimated_minutes"], p["unknown_estimates"]), (100, 1))

    def test_pinned_then_due_keeps_real_indices(self):
        p = self.plan()
        self.assertEqual([r["text"] for r in p["pending"]], ["真题", "单词", "错题", "阅读"])
        self.assertEqual(p["pending"][2]["idx"], 1)

    def test_budget_selects_known_fit_without_changing_summary(self):
        p = self.plan(available_minutes=30)
        self.assertEqual(p["candidate"]["text"], "单词")
        self.assertEqual((len(p["pending"]), p["estimated_minutes"]), (4, 100))
        self.assertTrue(p["candidate"]["overdue"])

    def test_unknown_estimate_is_not_claimed_to_fit(self):
        p = self.plan(available_minutes=10)
        self.assertEqual(p["candidate"]["text"], "阅读")
        self.assertIsNone(p["candidate"]["estimated_minutes"])

    def test_no_fit_does_not_fabricate_a_short_task(self):
        self.data["days"][DAY]["en"].pop()
        self.assertIsNone(self.plan(available_minutes=10)["candidate"])

    def test_historical_and_future_queries_use_their_own_day(self):
        for date in ("2026-10-10", "2026-10-12"):
            self.data["days"][date] = {"math": [{"text": date, "due": "01:00"}]}
            p = build_day_plan(self.data, date, now=NOW)
            self.assertEqual(p["candidate"]["text"], date)
            self.assertFalse(p["candidate"]["overdue"])

    def test_recurring_schedule_is_counted_once(self):
        self.data["schedules"] = [{"id": "routine", "key": "en", "text": "听力",
                                    "freq": "daily", "start": DAY, "done_dates": [DAY]}]
        p = self.plan()
        self.assertEqual((p["total"], p["completed"]), (6, 2))

    def test_query_and_copy_preserve_user_data(self):
        before = copy.deepcopy(self.data)
        p = self.plan(available_minutes=15)
        text = action_plan_text(p)
        self.assertIn("真题", text)
        self.assertIn("单词", text)
        self.assertNotIn("[数学] 已完成", text)
        self.assertEqual(self.data, before)

    def test_invalid_estimates_and_deadlines_are_not_priority(self):
        for value in (True, -5, 0, float("inf"), float("nan"), "15"):
            with self.subTest(estimate=value):
                self.data["days"][DAY] = {"math": [{"text": "异常字段", "est": value, "due": "99:80"}]}
                p = self.plan()
                self.assertEqual(p["unknown_estimates"], 1)
                self.assertIsNone(p["candidate"]["due_minutes"])

    def test_empty_and_completed_days_have_no_recommendation(self):
        self.data["days"][DAY] = {}
        self.assertIsNone(self.plan()["candidate"])
        self.assertIn("还没有安排任务", action_plan_text(self.plan()))
        self.data["days"][DAY] = {"math": [{"text": "完成", "done": True}]}
        self.assertIsNone(self.plan()["candidate"])
        self.assertIn("全部完成", action_plan_text(self.plan()))


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    print(f"PLANNER: {result.testsRun} scenarios; success={result.wasSuccessful()}")
    sys.exit(0 if result.wasSuccessful() else 1)
