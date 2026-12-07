# -*- coding: utf-8 -*-
"""课表/日程导入与存档导出。"""
import csv
import os
import re
import datetime as dt

from .data import FREQ_NAMES, get_items, get_schedules, guess_section, parse_date_value


def read_table(path):
    """读取 xlsx/csv,返回 (表头list, 数据行list[list[原始值]])。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("未找到 openpyxl,无法读取 Excel 文件") from exc
        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    elif ext == ".csv":
        rows = None
        for enc in ("utf-8-sig", "gbk", "utf-16"):
            try:
                with open(path, "r", encoding=enc, newline="") as f:
                    rows = [list(r) for r in csv.reader(f)]
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        if rows is None:
            raise RuntimeError("无法识别 CSV 编码")
    else:
        raise RuntimeError("仅支持 .xlsx / .csv 文件")
    rows = [[c for c in r] for r in rows
            if any(c is not None and str(c).strip() for c in r)]
    if not rows:
        return [], []
    return [str(h).strip() if h is not None else "" for h in rows[0]], rows[1:]


def map_columns(headers, rows):
    def find(names):
        for i, h in enumerate(headers):
            if h and any(n in h for n in names):
                return i
        return None

    date_i, time_i = find(["日期", "date"]), find(["时间", "开始", "start"])
    tag_i = find(["分类", "科目", "类别", "类型"])
    content_i = find(["内容", "事项", "任务", "安排", "标题", "待办", "活动", "名称", "日程"])
    if content_i is None:  # 取非空文本最多的一列兜底
        best, best_n = None, 0
        for i in range(len(headers)):
            if i in (date_i, time_i, tag_i):
                continue
            n = sum(1 for r in rows if i < len(r) and str(r[i]).strip())
            if n > best_n:
                best, best_n = i, n
        content_i = best
    if date_i is None:  # 按内容特征兜底识别日期列
        for i in range(len(headers)):
            if i == content_i:
                continue
            cells = [r[i] for r in rows if i < len(r) and str(r[i]).strip()]
            if cells and \
               sum(1 for c in cells if parse_date_value(c, dt.date.today())[0]) >= len(cells) * 0.5:
                date_i = i
                break
    if time_i is None:
        for i in range(len(headers)):
            if i in (date_i, content_i):
                continue
            cells = [str(r[i]).strip() for r in rows if i < len(r) and str(r[i]).strip()]
            if cells and sum(1 for c in cells if re.match(r"^\d{1,2}[:：点]", c)) >= len(cells) * 0.6:
                time_i = i
                break
    return {"date": date_i, "time": time_i, "content": content_i, "tag": tag_i}


def _valid_hm(s):
    """严格校验时间串必须是合法 "HH:MM"(00-23:00-59);非法返回 None。

    parse_date_value 对认不出的日期串会把原文当时间返回(如 2026/13/45),
    时:/点:分正则也不做 24/60 越界检查——都在这一道闸拦下。"""
    if not s:
        return None
    m = re.match(r"^(\d{1,2}):(\d{1,2})$", s)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h:02d}:{mi:02d}" if (h < 24 and mi < 60) else None


def normalize_import_rows(headers, rows, fallback_date, sections):
    """表格行 → [{date,time,content,key}],按科目列/关键词预填分类。"""
    cols = map_columns(headers, rows)
    name_to_key = {s["name"]: s["key"] for s in sections}
    tag_to_key = {}
    for s in sections:
        for t in s.get("tags", []):
            tag_to_key[t] = s["key"]
    valid_keys = {s["key"] for s in sections}
    fallback_key = sections[0]["key"] if sections else "course"
    out = []
    for r in rows:
        def cell(i):
            return r[i] if i is not None and i < len(r) else None

        content = cell(cols["content"])
        content = str(content).strip() if content is not None else ""
        if not content:
            continue
        d, t = parse_date_value(cell(cols["date"]), fallback_date)
        _, t2 = parse_date_value(cell(cols["time"]), fallback_date)
        raw_tag = str(cell(cols["tag"])).strip() if cell(cols["tag"]) is not None else ""
        if raw_tag in name_to_key:
            key = name_to_key[raw_tag]
        elif raw_tag in tag_to_key:
            key = tag_to_key[raw_tag]
        else:
            key = guess_section(f"{raw_tag} {content}")
        if key not in valid_keys:
            # 猜测规则可能命中已被用户删除/改名的项目(如 course),
            # 落到不存在的 key 会成为界面不可见的孤儿任务,统一兜回第一项目
            key = fallback_key
        out.append({"date": d or fallback_date.isoformat(),
                    "time": _valid_hm(t) or _valid_hm(t2) or "",
                    "content": content, "key": key})
    return out






def export_excel(data, path):
    """导出 xlsx:Sheet1 长期日程清单,Sheet2 每日完成记录(含日程)。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="4A3780")
    wk = "一二三四五六日"
    sec_name = {s["key"]: s["name"] for s in data["sections"]}

    ws = wb.active
    ws.title = "长期日程"
    ws.append(["内容", "分类", "频率", "星期", "开始日期", "截止日期", "完成天数"])
    for c in ws[1]:
        c.font, c.fill = head_font, head_fill
    for s in get_schedules(data):
        weeks = "".join(wk[i] for i in s.get("weekdays", [])) \
            if s.get("freq") == "weekly" else ""
        ws.append([s["text"], sec_name.get(s.get("key"), ""),
                   FREQ_NAMES.get(s.get("freq"), ""), weeks,
                   s.get("start", ""), s.get("end") or "长期",
                   len(s.get("done_dates", []))])

    ws2 = wb.create_sheet("每日记录")
    ws2.append(["日期", "分类", "内容", "完成", "完成时间", "备注"])
    for c in ws2[1]:
        c.font, c.fill = head_font, head_fill
    dates = sorted(set(list(data.get("days", {}).keys()) +
                       [d for s in get_schedules(data)
                        for d in s.get("done_dates", [])]))
    for date in dates:
        for sec in data["sections"]:
            for it in get_items(data, date, sec["key"]):
                ws2.append([date, sec["name"],
                            ("🔁 " if it["kind"] == "schedule" else "") + it["text"],
                            "✓" if it["done"] else "",
                            it.get("done_at", ""), it.get("note", "")])

    for col, w in zip("ABCDEFG", (36, 18, 10, 12, 14, 14, 10)):
        ws.column_dimensions[col].width = w
    for col, w in zip("ABCDEF", (12, 18, 40, 8, 10, 30)):
        ws2.column_dimensions[col].width = w
    for _ws in (ws, ws2):  # 任务文本以 = 开头会被 Excel 当公式,还原为纯文本
        for row in _ws.iter_rows():
            for c in row:
                if c.data_type == "f":
                    c.data_type = "s"
    wb.save(path)
