"""按所选日期整理行动建议；纯读取，不改任务顺序或学习记录。"""
import datetime as dt
import math

from core import data as data_api


def _estimate(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return math.ceil(value)


def build_day_plan(data, date, available_minutes=None, now=None):
    """置顶优先，其次截止时间；时间筛选只作用于建议，不改变全天合计。

    未填写预估的任务可以作为候选，但明确标明尚不能判断是否适合时间预算。
    日程与普通任务统一统计，索引沿用 get_items 的原始索引。
    """
    now = now or dt.datetime.now()
    budget = _estimate(available_minutes)
    items = []
    for section in data.get("sections") or []:
        key = section.get("key", "")
        for item in data_api.get_items(data, date, key):
            row = dict(item)
            row.update(key=key, section=section.get("name", key),
                       estimated_minutes=_estimate(item.get("est")))
            due = data_api._hm_minutes(item.get("due"))
            row["due_minutes"] = due
            row["overdue"] = (date == now.date().isoformat() and not item.get("done")
                              and due is not None and due < now.hour * 60 + now.minute)
            items.append(row)
    pending = [item for item in items if not item.get("done")]
    pending.sort(key=lambda item: (not item.get("pinned", False),
                                  item["due_minutes"] if item["due_minutes"] is not None else 1440))
    estimates = [item["estimated_minutes"] for item in pending
                 if item["estimated_minutes"] is not None]
    eligible = [item for item in pending if budget is None or (
        item["estimated_minutes"] is not None and item["estimated_minutes"] <= budget)]
    uncertain = [item for item in pending if item["estimated_minutes"] is None]
    candidate = next(iter(eligible), None)
    if candidate is None and uncertain:
        candidate = uncertain[0]
    # Greedy, visible order: keep priority and avoid suggesting overlapping work.
    # Unknown estimates remain separate and are never claimed to fit a budget.
    timebox = []
    remaining = budget
    if budget is not None:
        for item in pending:
            estimate = item["estimated_minutes"]
            if estimate is not None and estimate <= remaining:
                timebox.append(item)
                remaining -= estimate
                if len(timebox) == 3:
                    break
    return dict(date=date, total=len(items), completed=len(items) - len(pending),
                pending=pending, estimated_minutes=sum(estimates),
                unknown_estimates=len(pending) - len(estimates),
                available_minutes=budget, candidate=candidate,
                timebox=timebox, timebox_minutes=(budget - remaining if budget is not None else 0),
                remaining_minutes=remaining)


def action_plan_text(plan):
    """完整待办顺序供用户复制；不会受卡片搜索或时间预算截断。"""
    lines = [f"潼讯便签 · {plan['date']} 行动清单",
             f"已完成 {plan['completed']}/{plan['total']} · 待办预估 {plan['estimated_minutes']} 分钟"]
    if plan["unknown_estimates"]:
        lines.append(f"另有 {plan['unknown_estimates']} 项未填预估，未计入以上时长")
    for item in plan["pending"]:
        parts = []
        if item.get("pinned"):
            parts.append("置顶")
        if item["due_minutes"] is not None:
            parts.append(f"截止 {item['due']}")
        est = item["estimated_minutes"]
        parts.append(f"约 {est} 分钟" if est is not None else "未填预估")
        title = " ".join(str(item.get("text", "")).splitlines())
        lines.append(f"□ [{item['section']}] {title}（{' · '.join(parts)}）")
    if not plan["pending"]:
        lines.append("这天的任务已全部完成。" if plan["total"] else "这天还没有安排任务。")
    return "\n".join(lines)
