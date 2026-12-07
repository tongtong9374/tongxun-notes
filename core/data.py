# -*- coding: utf-8 -*-
"""核心数据层:读写 data.json 与任务操作。

契约(UI层只能通过这些函数读写数据):
- 所有函数为纯函数(除 load/save 落盘),不依赖 GUI
- data.json 格式向后兼容,用户已有数据不可破坏
"""
import calendar
import copy
import datetime as dt
import json
import math
import os
import re
import time
import uuid

APP_NAME = "潼讯便签2.0"
APP_VERSION = "2.0.1"
_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 合并版数据目录 = 1.x 原目录(用户全部真实数据所在,经 junction 实体存
# OneDrive\潼讯便签同步 自动云同步)。经典界面与 2.0 界面共用同一份数据。
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                        "KaoyanNotes")
DATA_FILE = os.path.join(DATA_DIR, "data.json")
ONEDRIVE_SYNC_DIRNAME = "潼讯便签同步"


def onedrive_root():
    """探测 OneDrive 本地根目录;找不到返回 None。"""
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        p = os.environ.get(var)
        if p and os.path.isdir(p):
            return p
    return None


def _default_data_dir():
    """默认数据目录(与 DATA_DIR 的初始算法保持一致,供重定向判别)。"""
    return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")),
                        "KaoyanNotes")


def ensure_data_dir():
    """确保 DATA_DIR 在位:优先 junction 到 OneDrive 实体目录,失败退回普通目录。

    DATA_DIR 已存在时不做任何事(无论 junction 还是普通目录,绝不擅自迁移)。
    DATA_DIR 被重定向(≠当前环境的默认目录,如测试临时目录)时只建普通目录,
    绝不 junction——否则测试写入会经链接穿透进用户真实 OneDrive 数据
    (2026-09-25 "冒烟测试任务"污染真实库事故的根因)。"""
    if os.path.isdir(DATA_DIR):
        return
    if os.path.normcase(os.path.abspath(DATA_DIR)) != \
            os.path.normcase(os.path.abspath(_default_data_dir())):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
        except OSError:
            pass
        return
    root = onedrive_root()
    target = os.path.join(root, ONEDRIVE_SYNC_DIRNAME) if root else None
    if target:
        try:
            os.makedirs(target, exist_ok=True)
            # mklink /J 无需管理员;junction 让两台电脑经 OneDrive 自动一致
            r = os.system(f'cmd /c mklink /J "{DATA_DIR}" "{target}"')
            if r == 0 and os.path.isdir(DATA_DIR):
                return
        except OSError:
            pass
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
    except OSError:
        pass

DEFAULT_SECTIONS = [
    {"key": "course",   "name": "课程·实验",      "color": "#FFD166", "tags": ["课程", "实验"]},
    {"key": "math",     "name": "数学",           "color": "#6FB3FF", "tags": ["高等数学", "线性代数"]},
    {"key": "english",  "name": "英语",           "color": "#7BDC9E", "tags": ["英语单词", "英语阅读", "英语作文"]},
    {"key": "politics", "name": "政治",           "color": "#FF9E7D", "tags": ["政治"]},
    {"key": "major",    "name": "专业课·化工原理", "color": "#B79CFF", "tags": ["化工原理"]},
]

GUESS_RULES = [  # 顺序敏感:专业课/化工原理 必须在含"课"的规则之前;"化工"过宽会误伤实验课
    ("major",   r"化工原理|专业课"),
    ("math",    r"高等数学|高数|线性代数|线代|数学"),
    ("english", r"英语|单词|阅读|作文|长难句|语法|真题"),
    ("politics", r"政治|肖四|肖八|肖秀荣|马原|毛中特|史纲|思修"),
    ("course",  r"实验|课程|上课|讲座|实习|课"),
]


_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _is_seconds(v):
    """学习秒数合法值:有限的非负数字(排除 bool/NaN/Infinity)。"""
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and v >= 0 and (not isinstance(v, float) or math.isfinite(v)))


def _sanitize_days(days):
    """净化 days 结构:{日期:{项目key:[任务dict,...]}}。

    非字典日期值/非列表任务表/非字典任务项剔除;合法数据原样通过。"""
    out = {}
    for date, day in days.items():
        if not isinstance(day, dict):
            continue
        clean = {}
        for key, tasks in day.items():
            if isinstance(tasks, list):
                clean[key] = [t for t in tasks if isinstance(t, dict)]
        out[date] = clean
    return out


def _sanitize_sections(sections):
    """净化项目列表:非字典项剔除,key/name 缺失补默认,色值非法换预设。

    UI 的 lerp_hex/文字色解析不容错,必须在数据入口把住。合法数据原样通过。"""
    out = []
    for i, s in enumerate(sections):
        if not isinstance(s, dict):
            continue
        s = dict(s)
        if not isinstance(s.get("key"), str) or not s["key"]:
            s["key"] = f"s_legacy_{i}"
        if not isinstance(s.get("name"), str) or not s["name"]:
            s["name"] = f"项目{i + 1}"
        if not isinstance(s.get("color"), str) or not _COLOR_RE.match(s["color"]):
            s["color"] = DEFAULT_SECTIONS[i % len(DEFAULT_SECTIONS)]["color"]
        out.append(s)
    return out or [dict(x) for x in DEFAULT_SECTIONS]


def _default_data():
    return {"sections": [dict(s) for s in DEFAULT_SECTIONS],
            "days": {},
            "schedules": [],
            "reminders": [],
            "majors": [],
            "trash": [],
            "study_time": {},
            "study_by_key": {},
            "study_log": {},
            "test_records": [],
            "sleep_records": {},
            "diary": {},
            "settings": {}}


def _adopt(data, saved):
    """把载入的 saved dict 逐键消毒后并入 data(load_data 与云端恢复共用)。

    结构不对的键保持默认,不让脏数据进内存。"""
    if isinstance(saved.get("sections"), list) and saved["sections"]:
        data["sections"] = _sanitize_sections(saved["sections"])
    if isinstance(saved.get("days"), dict):
        data["days"] = _sanitize_days(saved["days"])
    if isinstance(saved.get("schedules"), list):
        data["schedules"] = saved["schedules"]
    if isinstance(saved.get("reminders"), list):
        data["reminders"] = saved["reminders"]
    if isinstance(saved.get("majors"), list):
        data["majors"] = saved["majors"]
    if isinstance(saved.get("trash"), list):
        # 回收站逐条消毒:与 days/sections 同等入口把关。畸形记录会让
        # 回收站对话框打不开、restore 先 pop 后崩导致条目丢失(审查发现2)
        data["trash"] = [
            t for t in saved["trash"]
            if isinstance(t, dict)
            and isinstance(t.get("date"), str)
            and isinstance(t.get("key"), str)
            and t.get("kind") in ("task", "schedule")
            and isinstance(t.get("item"), dict)
        ]
        # 旧格式记录补唯一 id(按 id 还原,防下标错位);id 冲突/缺失一并兜底
        seen = set()
        for t in data["trash"]:
            rid = t.get("id")
            if not isinstance(rid, str) or not rid or rid in seen:
                rid = f"tr_{uuid.uuid4().hex[:12]}"
                t["id"] = rid
            seen.add(rid)
    if isinstance(saved.get("study_time"), dict):
        data["study_time"] = {k: v for k, v in
                              saved["study_time"].items()
                              if _is_seconds(v)}
    if isinstance(saved.get("study_by_key"), dict):
        data["study_by_key"] = {
            d: {k: v for k, v in day.items() if _is_seconds(v)}
            for d, day in saved["study_by_key"].items()
            if isinstance(day, dict)}
    if isinstance(saved.get("study_log"), dict):
        data["study_log"] = {
            d: [x for x in segs if isinstance(x, dict)
                and isinstance(x.get("start"), str)
                and isinstance(x.get("end"), str)]
            for d, segs in saved["study_log"].items()
            if isinstance(d, str) and isinstance(segs, list)}
    if isinstance(saved.get("test_records"), list):
        data["test_records"] = saved["test_records"]
    if isinstance(saved.get("sleep_records"), dict):
        data["sleep_records"] = saved["sleep_records"]
    if isinstance(saved.get("diary"), dict):
        data["diary"] = {k: v[:2000] for k, v in saved["diary"].items()
                         if isinstance(k, str) and isinstance(v, str)}
    if isinstance(saved.get("settings"), dict):
        data["settings"] = saved["settings"]
    return data


def load_data(path=None):
    path = path or DATA_FILE  # 调用时解析,允许测试重定向
    if path == DATA_FILE:
        ensure_data_dir()
    data = _default_data()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            _adopt(data, saved)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError, AttributeError):
            try:
                os.replace(path, path + ".bad")  # 损坏文件留档,不覆盖
            except OSError:
                pass
    return data


def sanitize_remote(remote):
    """云端恢复入口:不可信 remote 按载入同款规则消毒,返回全键数据。

    settings 不采用(恢复时保留本机设置,由调用方回填)。"""
    data = _default_data()
    if isinstance(remote, dict):
        _adopt(data, remote)
    data["settings"] = {}
    return data


def save_data(data, path=None):
    path = path or DATA_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    for i in range(3):  # 杀软/网盘会短暂锁住 data.json,稍等重试
        try:
            os.replace(tmp, path)
            return
        except OSError:
            if i == 2:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            time.sleep(0.05 * (i + 1))


def get_day(data, date):
    return data["days"].setdefault(date, {})


def add_task(data, date, key, text, tag=""):
    get_day(data, date).setdefault(key, []).append(
        {"text": text, "tag": tag, "done": False})


def now_hm():
    """当前时间 HH:MM,作为完成时间默认值。"""
    return dt.datetime.now().strftime("%H:%M")


def add_done_task(data, date, key, text, start_at=""):
    """添加一条已完成任务(完成时间=现在,可选开始时间),返回新任务下标。

    计数器"结束项目":正在做的事直接以完成态落进当天卡片。"""
    add_task(data, date, key, text)
    tasks = get_day(data, date).get(key) or []
    idx = len(tasks) - 1
    toggle_task(data, date, key, idx, now_hm(), start_at=start_at)
    return idx


# ── 今日学习计时(按自然日累计秒数;0 点后自动记入新一天) ──

def get_study_seconds(data, date):
    """某天累计学习秒数(无记录返回 0)。"""
    return int(data.get("study_time", {}).get(date, 0) or 0)


def study_view_seconds(data, date, key=None, now=None, start_dt=None, elapsed=0):
    """所选日时长：未来为零，已存记录加该日实际发生的未落盘区间。"""
    now = now or dt.datetime.now()
    if date > now.date().isoformat():
        return 0
    # 已保存的小数尾数与未落盘区间合并后再取整，不能各自截断。
    seconds = ((data.get("study_time", {}).get(date, 0) or 0) if key is None
               else (data.get("study_by_key", {}).get(date, {}).get(key, 0) or 0))
    if start_dt is not None and elapsed > 0:
        seconds += sum(seg for iso, seg in _iter_span_days(start_dt, elapsed)
                       if iso == date)
    return max(0, int(seconds))


def set_study_seconds(data, date, seconds):
    """把某天学习时长设为绝对值(手动修正/回填);seconds=None 清除该日记录。"""
    st = data.setdefault("study_time", {})
    if seconds is None:
        st.pop(date, None)
    else:
        st[date] = max(0, int(seconds))
    return st.get(date, 0)


def total_study_seconds(data):
    """全部日期学习时长之和(秒)。"""
    return int(sum(v for v in data.get("study_time", {}).values() if v))


def month_study_seconds(data, year, month):
    """某年某月学习秒数之和(按日期 YYYY-MM 前缀匹配)。"""
    prefix = f"{year:04d}-{month:02d}"
    return int(sum(v for d, v in (data.get("study_time") or {}).items()
                   if str(d).startswith(prefix) and v))


def add_study_seconds(data, date, delta):
    """给某天累计学习秒数;delta 可为负(修正),总数不小于 0。"""
    st = data.setdefault("study_time", {})
    # 秒级心跳并非恰好相隔一秒。保留微秒精度，避免每拍截掉尾数；
    # 展示入口统一取整，数据文件本来就兼容浮点秒数。
    st[date] = max(0, round((st.get(date, 0) or 0) + delta, 6))
    return st[date]


def add_study_span(data, start_dt, delta):
    """把一段学习时长按自然日切分累计(跨 0 点各归各天)。

    start_dt 为该段起点(datetime),delta 为秒数。
    注意:本函数只保证"记对哪一天",不判断"该不该记"——
    系统休眠/挂起造成的断档必须由调用方(各窗口的计时器)先行剔除,
    见 STUDY_GAP_LIMIT(2026-10-03 通宵挂机 8 小时被整段记进当天的事故)。"""
    if delta <= 0:
        return
    for date_iso, seg in _iter_span_days(start_dt, delta):
        add_study_seconds(data, date_iso, seg)


# 心跳断档阈值(秒):计时节拍为秒级,断档超过此值只可能是系统休眠/挂起
# 或节拍中断,该段墙钟时间不应记作学习时长。
STUDY_GAP_LIMIT = 300


def _iter_span_days(start_dt, delta):
    """把 [start_dt, +delta) 按自然日切分,依次产出 (日期iso, 该日秒数)。"""
    cur, remaining = start_dt, float(delta)
    while remaining > 0:
        next_mid = dt.datetime.combine(cur.date() + dt.timedelta(days=1),
                                       dt.time.min)
        seg = min(remaining, (next_mid - cur).total_seconds())
        yield cur.date().isoformat(), seg
        cur = next_mid
        remaining -= seg


# ── 学习时长按项目分摊(全局计时切换归属项目) ──

def get_study_by_key(data, date, key):
    """某天某项目分得的学习秒数(无记录返回 0)。"""
    return int(data.get("study_by_key", {}).get(date, {}).get(key, 0) or 0)


def add_study_span_key(data, start_dt, delta, key):
    """把一段学习时长按自然日切分记到指定项目(key 为 None 时不记)。"""
    if delta <= 0 or not key:
        return
    skb = data.setdefault("study_by_key", {})
    for date_iso, seg in _iter_span_days(start_dt, delta):
        day = skb.setdefault(date_iso, {})
        day[key] = max(0, round((day.get(key, 0) or 0) + seg, 6))


def add_study_by_key_seconds(data, date, key, delta):
    """手动给某天某项目一次性增减分摊秒数(整段归属当天,不切分)。"""
    skb = data.setdefault("study_by_key", {})
    day = skb.setdefault(date, {})
    day[key] = max(0, round((day.get(key, 0) or 0) + delta, 6))
    return day[key]


# ── 起居记录(每天起床/睡觉时间,手动输入) ──

def get_sleep_record(data, date):
    """某天起居记录 {"wake": "HH:MM", "sleep": "HH:MM"};无则 {}。"""
    rec = data.get("sleep_records", {}).get(date)
    return dict(rec) if isinstance(rec, dict) else {}


def set_sleep_record(data, date, wake=None, sleep=None):
    """保存某天起床/睡觉时间(HH:MM 或 None 清除该字段);两个字段都空则删除整条。"""
    recs = data.setdefault("sleep_records", {})
    rec = dict(recs.get(date) or {})
    if wake:
        rec["wake"] = wake
    else:
        rec.pop("wake", None)
    if sleep:
        rec["sleep"] = sleep
    else:
        rec.pop("sleep", None)
    if rec:
        recs[date] = rec
    else:
        recs.pop(date, None)


# ── 测试计时记录(秒表式:记录时长与时刻,可改备注) ──

def get_test_records(data):
    return data.setdefault("test_records", [])


def add_test_record(data, date, elapsed, note=""):
    """elapsed 为 "H:MM:SS" 字符串。"""
    rec = {"date": date, "at": now_hm(), "elapsed": elapsed, "note": note}
    get_test_records(data).append(rec)
    return rec


def set_test_record_note(data, idx, note):
    recs = get_test_records(data)
    if 0 <= idx < len(recs):
        recs[idx]["note"] = note


def remove_test_record(data, idx):
    recs = get_test_records(data)
    if 0 <= idx < len(recs):
        recs.pop(idx)


def format_hms(seconds):
    """秒 → "H:MM:SS"(小时不补零)。"""
    s = max(0, int(seconds))
    h, r = divmod(s, 3600)
    m, sec = divmod(r, 60)
    return f"{h}:{m:02d}:{sec:02d}"


def toggle_task(data, date, key, idx, time=None, note="", start_at=""):
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks):
        t = tasks[idx]
        # get 容错:旧版本搬运产生的任务可能没有 done 键
        t["done"] = not t.get("done", False)
        if t["done"]:
            t["done_at"] = time or now_hm()  # 完成时间,可选
            if start_at:
                t["start_at"] = start_at     # 开始时间,可选
            else:
                t.pop("start_at", None)
            if note:
                t["note"] = note             # 完成备注,可选
            else:
                t.pop("note", None)
        else:
            t.pop("done_at", None)
            t.pop("start_at", None)
            t.pop("note", None)


def set_task_start(data, date, key, idx, time):
    """修改/清除已完成任务的开始时间(time=None 清除)。"""
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks) and tasks[idx].get("done"):
        if time:
            tasks[idx]["start_at"] = time
        else:
            tasks[idx].pop("start_at", None)


def set_task_time(data, date, key, idx, time):
    """修改/清除已完成任务的完成时间(time=None 清除)。"""
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks) and tasks[idx].get("done"):
        if time:
            tasks[idx]["done_at"] = time
        else:
            tasks[idx].pop("done_at", None)


def set_task_note(data, date, key, idx, note):
    """修改/清除已完成任务的备注(note 为空 = 清除)。"""
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks) and tasks[idx].get("done"):
        if note:
            tasks[idx]["note"] = note
        else:
            tasks[idx].pop("note", None)


def edit_task(data, date, key, idx, text):
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks):
        tasks[idx]["text"] = text


def delete_task(data, date, key, idx):
    tasks = get_day(data, date).get(key) or []
    if 0 <= idx < len(tasks):
        del tasks[idx]


# ---------------- 长期日程 ----------------
# 频率: "once"(仅当天) / "daily"(每天) / "weekly"(每周, 需 weekdays 列表 0=周一..6=周日)
# 结构: {"id", "key", "text", "freq", "weekdays", "start", "end"(可为None), "done_dates": []}

FREQ_NAMES = {"once": "仅今天", "daily": "每天", "weekly": "每周", "monthly": "每月"}


def get_schedules(data):
    return data.setdefault("schedules", [])


def add_schedule(data, key, text, freq, start, end=None, weekdays=None):
    """新增日程, 返回新条目。start/end 为 ISO 日期串; once 时 end 自动等于 start。"""
    if freq == "once":
        end = start
        weekdays = []
    elif freq == "weekly":
        weekdays = sorted(set(weekdays or []))
        if not weekdays:  # 没选周几 → 默认开始日期那天的周几
            weekdays = [dt.date.fromisoformat(start).weekday()]
    else:
        weekdays = []
    item = {
        "id": f"sch_{dt.datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "key": key, "text": text, "freq": freq, "weekdays": weekdays,
        "start": start, "end": end, "done_dates": [],
    }
    get_schedules(data).append(item)
    return item


def update_schedule(data, sid, key, text, freq, start, end=None, weekdays=None):
    """按 id 编辑日程: 只改定义字段, 保留 id/done_dates/done_times/notes。

    规范化与 add_schedule 一致; 找不到该 id 返回 False。"""
    if freq == "once":
        end = start
        weekdays = []
    elif freq == "weekly":
        weekdays = sorted(set(weekdays or []))
        if not weekdays:  # 没选周几 → 默认开始日期那天的周几
            weekdays = [dt.date.fromisoformat(start).weekday()]
    else:
        weekdays = []
    for s in get_schedules(data):
        if s.get("id") == sid:
            s["key"] = key
            s["text"] = text
            s["freq"] = freq
            s["weekdays"] = weekdays
            s["start"] = start
            s["end"] = end
            return True
    return False


def add_schedule_from_task(data, parsed, frequency, start, end=None):
    """Three interfaces share quick recurring entry, including task definition fields."""
    freq = {"每天": "daily", "每周": "weekly", "每月": "monthly"}.get(frequency)
    if freq is None or not parsed.get("text"):
        return None
    weekdays = [dt.date.fromisoformat(start).weekday()] if freq == "weekly" else None
    item = add_schedule(data, parsed["key"], parsed["text"], freq, start, end, weekdays)
    for field in ("due", "est", "pinned"):
        if parsed.get(field):
            item[field] = parsed[field]
    return item


def schedule_occurs(item, date):
    """判断日程 item 在 date(ISO串) 这天是否出现。"""
    if date < item.get("start", date):
        return False
    end = item.get("end")
    if end and date > end:
        return False
    freq = item.get("freq", "once")
    if freq == "once":
        return date == item.get("start")
    if freq == "daily":
        return True
    if freq == "weekly":
        return dt.date.fromisoformat(date).weekday() in item.get("weekdays", [])
    if freq == "monthly":
        try:
            current = dt.date.fromisoformat(date)
            start = dt.date.fromisoformat(item["start"])
        except (ValueError, TypeError, KeyError):
            return False
        # Keep the original day as the anchor: January 31 -> February 28 -> March 31.
        target_day = min(start.day, calendar.monthrange(current.year, current.month)[1])
        return current.day == target_day
    return False


def get_schedules_for(data, date, key=None):
    """返回 date 当天出现的日程列表(可按分类 key 过滤)。"""
    return [s for s in get_schedules(data)
            if (key is None or s.get("key") == key) and schedule_occurs(s, date)]


def is_schedule_done(item, date):
    return date in item.get("done_dates", [])


def toggle_schedule(data, sid, date, time=None, note=""):
    for s in get_schedules(data):
        if s["id"] == sid:
            dd = s.setdefault("done_dates", [])
            times = s.setdefault("done_times", {})  # {日期: 完成时间}
            notes = s.setdefault("notes", {})       # {日期: 完成备注}
            if date in dd:
                dd.remove(date)
                times.pop(date, None)
                notes.pop(date, None)
            else:
                dd.append(date)
                times[date] = time or now_hm()
                if note:
                    notes[date] = note
                else:
                    notes.pop(date, None)
            return


def set_schedule_time(data, sid, date, time):
    """修改/清除日程在某天的完成时间(time=None 清除)。"""
    for s in get_schedules(data):
        if s["id"] == sid and date in s.get("done_dates", []):
            times = s.setdefault("done_times", {})
            if time:
                times[date] = time
            else:
                times.pop(date, None)
            return


# ---------------- 定时提醒 ----------------
# 结构: {"id", "key"(大项目), "time"(HH:MM), "enabled"(bool)}


def get_reminders(data):
    return data.setdefault("reminders", [])


def add_reminder(data, key, time):
    item = {"id": f"rem_{dt.datetime.now().strftime('%Y%m%d%H%M%S%f')}",
            "key": key, "time": time, "enabled": True}
    get_reminders(data).append(item)
    return item


def delete_reminder(data, rid):
    lst = get_reminders(data)
    lst[:] = [r for r in lst if r["id"] != rid]


# ---------------- 全局搜索 / 统计 / 打卡 ----------------

def search_all(data, keyword):
    """全局搜索:所有日期的任务 + 长期日程定义。
    返回 [{date, key, name, text, done, kind, idx/sid}],按日期升序。"""
    kw = (keyword or "").lower().strip()
    if not kw:
        return []
    sec_name = {s["key"]: s["name"] for s in data["sections"]}
    out = []
    for date in sorted(data.get("days", {})):
        for key, tasks in data["days"][date].items():
            for i, t in enumerate(tasks):
                # get 容错:异常/旧版数据可能缺 text 键,搜索不应崩
                if any(kw in str(t.get(field, "")).lower() for field in ("text", "note", "tag")):
                    out.append({"date": date, "key": key,
                                "name": sec_name.get(key, key),
                                "text": t.get("text", ""), "done": t.get("done", False),
                                "kind": "task", "idx": i})
    for s in get_schedules(data):
        if kw in s["text"].lower() or any(kw in str(note).lower() for note in s.get("notes", {}).values()):
            out.append({"date": s.get("start", ""), "key": s.get("key", ""),
                        "name": sec_name.get(s.get("key"), ""), "text": s["text"],
                        "done": False, "kind": "schedule", "sid": s["id"]})
    return out


def _day_done(data, iso):
    day = data.get("days", {}).get(iso, {})
    if any(t.get("done") for ts in day.values() for t in ts):
        return True
    return any(iso in s.get("done_dates", []) for s in get_schedules(data))


def streak_days(data, today=None):
    """连续打卡天数:截至今天,每天完成≥1项(任务或日程)记 1 天。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    streak = 0
    while _day_done(data, d.isoformat()):
        streak += 1
        d -= dt.timedelta(days=1)
    return streak


def last_days_stats(data, n=14, today=None):
    """最近 n 天(含今天)的 [(date, total, done)],旧→新。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    out = []
    for off in range(n - 1, -1, -1):
        iso = (d - dt.timedelta(days=off)).isoformat()
        total = done = 0
        for sec in data["sections"]:
            for it in get_items(data, iso, sec["key"]):
                total += 1
                done += 1 if it["done"] else 0
        out.append((iso, total, done))
    return out


def week_done(data, today=None):
    """本周(周一至今)已完成任务+日程数,与 day_stats/热力图同口径。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    monday = d - dt.timedelta(days=d.weekday())
    total = 0
    for off in range((d - monday).days + 1):
        iso = (monday + dt.timedelta(days=off)).isoformat()
        for sec in data["sections"]:
            for it in get_items(data, iso, sec["key"]):
                total += 1 if it["done"] else 0
    return total


def set_diary(data, date, text):
    """写入某日复盘;空白文本=清除该日条目。调用方自行 save_data。"""
    text = (text or "").strip()
    if text:
        data["diary"][date] = text[:2000]
    else:
        data["diary"].pop(date, None)
    return text


def diary_streak(data, today=None):
    """连续复盘天数:今天没写则从昨天起算(宽容跨零点),空数据 0。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    diary = data.get("diary") or {}
    if not diary.get(d.isoformat()):
        d -= dt.timedelta(days=1)
    n = 0
    while diary.get(d.isoformat()):
        n += 1
        d -= dt.timedelta(days=1)
    return n


def week_study_seconds(data, today=None):
    """本周(周一至今)学习总秒数,study_time 存秒。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    monday = d - dt.timedelta(days=d.weekday())
    study = data.get("study_time") or {}
    total = 0
    for off in range((d - monday).days + 1):
        total += study.get((monday + dt.timedelta(days=off)).isoformat()) or 0
    return int(total)


def week_pomodoro_count(data, today=None):
    """本周(周一起)完成且文本以「🍅 专注」开头的任务数(与今日专注同口径)。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    monday = d - dt.timedelta(days=d.weekday())
    n = 0
    for off in range((d - monday).days + 1):
        day = (monday + dt.timedelta(days=off)).isoformat()
        for tasks in (data.get("days", {}).get(day) or {}).values():
            for t in tasks or []:
                if (isinstance(t, dict) and t.get("done")
                        and str(t.get("text", "")).startswith("🍅 专注")):
                    n += 1
    return n


def week_review_text(data, today=None):
    """生成本周复盘草稿(纯文本):概要行 + 本周各日复盘摘录(日期升序)。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    monday = d - dt.timedelta(days=d.weekday())
    done = week_done(data, d.isoformat())
    study = week_study_seconds(data, d.isoformat())
    diary = data.get("diary") or {}
    lines = [f"本周(周一起)完成 {done} 项,学习 {study // 60} 分钟,"
             f"番茄专注 {week_pomodoro_count(data, d.isoformat())} 次,"
             f"连续打卡 {streak_days(data, d.isoformat())} 天。"]
    for off in range((d - monday).days + 1):
        day = (monday + dt.timedelta(days=off)).isoformat()
        if diary.get(day):
            # 行尾附当日学习分钟(有记录才显示),复盘时一眼看到当天投入
            mins = int(data.get("study_time", {}).get(day) or 0) // 60
            suffix = f"（学习 {mins} 分钟）" if mins else ""
            lines.append(f"{day[5:]} {diary[day]}{suffix}")
    return "\n".join(lines)


def study_streak(data, today=None):
    """连续学习天数:今天没学则从昨天起算(宽容跨零点),study_time>0 记 1 天。"""
    d = dt.date.fromisoformat(today or dt.date.today().isoformat())
    study = data.get("study_time") or {}

    def has(x):
        return (study.get(x.isoformat()) or 0) > 0

    if not has(d):
        d -= dt.timedelta(days=1)
    n = 0
    while has(d):
        n += 1
        d -= dt.timedelta(days=1)
    return n


def _hm_minutes(s):
    """"HH:MM" → 当日分钟数;非法返回 None。"""
    try:
        h, m = str(s).split(":")
        h, m = int(h), int(m)
    except (ValueError, AttributeError):
        return None
    if 0 <= h <= 23 and 0 <= m <= 59:
        return h * 60 + m
    return None


def task_minutes(data, date):
    """该日任务区间耗时合计(分钟):仅计有 start_at+done_at 的完成任务;
    结束<开始按跨零点(+24h);非法时间忽略;日程不计。"""
    total = 0
    day = (data.get("days") or {}).get(date) or {}
    for tasks in day.values():
        for t in tasks or []:
            if not t.get("done"):
                continue
            a = _hm_minutes(t.get("start_at", ""))
            b = _hm_minutes(t.get("done_at", ""))
            if a is None or b is None:
                continue
            diff = b - a
            if diff < 0:
                diff += 24 * 60
            total += diff
    return total


def peak_hour(data):
    """全部完成任务 done_at 的小时分布众数:(hour, count) 或 None(无数据)。

    仅统计普通任务(日程 done_times 不计);非法 done_at 忽略;
    次数并列取更早的小时(双端同口径)。"""
    counts = {}
    for tasks in (data.get("days") or {}).values():
        for ts in (tasks or {}).values():
            for t in ts or []:
                if not t.get("done") or not t.get("done_at"):
                    continue
                try:
                    h = int(str(t["done_at"]).split(":")[0])
                except (ValueError, TypeError, IndexError):
                    continue
                if 0 <= h <= 23:
                    counts[h] = counts.get(h, 0) + 1
    if not counts:
        return None
    h, n = min(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return h, n


# 热力图色阶阈值(双端同口径):0 / 1-2 / 3-4 / 5-7 / 8+
# 色阶颜色随主题走,见 ui/themes.py 各主题的 heat_colors 键


def heatmap_level(n):
    """当日完成数 → 色阶 0-4,阈值见 HEAT_COLORS 注释。"""
    if n <= 0:
        return 0
    if n <= 2:
        return 1
    if n <= 4:
        return 2
    if n <= 7:
        return 3
    return 4


def heatmap_days(data, weeks=15, today=None):
    """近 weeks 周每日完成数,按周列、周一开头对齐。
    返回 weeks 列,每列 7 项:(iso, count) 或 None(未来日期/补空)。
    口径与 achievement_stats 一致:任务+长期日程。"""
    t = dt.date.fromisoformat(today or dt.date.today().isoformat())
    monday = t - dt.timedelta(days=t.weekday())
    start = monday - dt.timedelta(days=(weeks - 1) * 7)
    counts = {}
    for date, day in data.get("days", {}).items():
        n = sum(1 for ts in day.values() for x in ts if x.get("done"))
        if n:
            counts[date] = counts.get(date, 0) + n
    for s in get_schedules(data):
        for date in s.get("done_dates", []):
            counts[date] = counts.get(date, 0) + 1
    cols = []
    for w in range(weeks):
        col = []
        for dow in range(7):
            d = start + dt.timedelta(days=w * 7 + dow)
            if d > t:
                col.append(None)
            else:
                iso = d.isoformat()
                col.append((iso, counts.get(iso, 0)))
        cols.append(col)
    return cols


# ---------------- 回收站 ----------------
# 结构: {"date", "key", "kind": "task"/"schedule", "item": 原任务/原日程对象}

TRASH_MAX = 50


def push_trash(data, date, key, kind, item):
    lst = data.setdefault("trash", [])
    lst.append({"id": f"tr_{uuid.uuid4().hex[:12]}", "date": date, "key": key,
                "kind": kind, "item": item})
    del lst[:max(0, len(lst) - TRASH_MAX)]


def get_trash(data):
    return data.setdefault("trash", [])


def _restore_at(data, lst, i):
    """还原 lst[i](调用方保证下标有效);畸形记录移出返回 None,不静默丢。"""
    rec = lst[i]
    if not (isinstance(rec, dict)
            and rec.get("kind") in ("task", "schedule")
            and isinstance(rec.get("item"), dict)
            and isinstance(rec.get("date"), str)
            and isinstance(rec.get("key"), str)):
        lst.pop(i)
        return None
    rec = lst.pop(i)
    if rec["kind"] == "task":
        get_day(data, rec["date"]).setdefault(rec["key"], []).append(rec["item"])
    else:
        get_schedules(data).append(rec["item"])
    return rec


def restore_trash(data, i):
    """恢复第 i 条回收站记录,返回其描述;失败返回 None。

    先完整校验再 pop:畸形记录(pop 后 rec["kind"] 才崩)会把条目从回收站
    移走却没恢复成任务——坏记录改为移出并返回 None,绝不再丢。"""
    lst = get_trash(data)
    if not (0 <= i < len(lst)):
        return None
    return _restore_at(data, lst, i)


def restore_trash_by_id(data, rec_id):
    """按唯一 id 恢复回收站记录(UI 应优先用它,避免快照下标错位:
    渲染后列表被裁剪或另一窗口删除时,下标会还原到别的条目)。
    返回记录描述;找不到/畸形返回 None。"""
    if not isinstance(rec_id, str):
        return None
    lst = get_trash(data)
    for i, rec in enumerate(lst):
        if isinstance(rec, dict) and rec.get("id") == rec_id:
            return _restore_at(data, lst, i)
    return None


# ---------------- 主要项目(大项目 → 小项,勾掉自动转主页已完成任务) ----------------
# 结构: {"id", "name", "target_key"(勾掉后转入的主页分类key,空=第一个分类),
#        "items": [{"text", "done", "done_at"}]}
# 大项目不占主页卡片界面,在独立窗口管理(🎯)。


def get_majors(data):
    return data.setdefault("majors", [])


def add_major(data, name):
    item = {"id": f"maj_{dt.datetime.now().strftime('%Y%m%d%H%M%S%f')}",
            "name": name, "target_key": "", "items": []}
    get_majors(data).append(item)
    return item


def delete_major(data, mid):
    lst = get_majors(data)
    lst[:] = [m for m in lst if m["id"] != mid]


def find_major(data, mid):
    for m in get_majors(data):
        if m["id"] == mid:
            return m
    return None


def add_major_item(data, mid, text):
    m = find_major(data, mid)
    if m is not None:
        it = {"text": text, "done": False, "done_at": ""}
        m["items"].append(it)
        return it


def delete_major_item(data, mid, idx):
    m = find_major(data, mid)
    if m is not None and 0 <= idx < len(m["items"]):
        del m["items"][idx]


def set_major_target(data, mid, key):
    """提前选择:勾掉小项后自动转入主页哪个分类。"""
    m = find_major(data, mid)
    if m is not None:
        m["target_key"] = key


def set_major_goal(data, mid, goal):
    """设定大项目目标数(goal,完成小项目标);0/None/脏值清除。"""
    m = find_major(data, mid)
    if m is None:
        return
    try:
        goal = int(goal)
    except (TypeError, ValueError):
        goal = 0
    if goal > 0:
        m["goal"] = goal
    else:
        m.pop("goal", None)


def toggle_major_item(data, mid, idx, time=None):
    """勾掉/取消小项。勾掉返回 {"text","done_at"} 供 UI 转入主页;找不到返回 None。"""
    m = find_major(data, mid)
    if m is None or not (0 <= idx < len(m["items"])):
        return None
    it = m["items"][idx]
    it["done"] = not it["done"]
    if it["done"]:
        it["done_at"] = time or now_hm()
    else:
        it["done_at"] = ""
    return {"text": it["text"], "done": it["done"], "done_at": it.get("done_at", "")}


# ---------------- 搬运 / 逾期 / 每日一句 ----------------

def carry_over(data, date_from, date_to, key):
    """复制未完成任务，清理旧完成痕迹；重复点击跳过已有的相同副本。"""
    if date_from == date_to:
        return 0
    src = (data.get("days", {}).get(date_from) or {}).get(key) or []
    destination = (data.get("days", {}).get(date_to) or {}).get(key) or []
    def pending_copy(task):
        result = {k: copy.deepcopy(v) for k, v in task.items()
                  if k not in ("done", "done_at", "start_at", "note", "pinned")}
        result["done"] = False
        return result
    # Retain meaningful differences (tag, deadline, estimate); do not merge merely by title.
    existing = [pending_copy(t) for t in destination]
    n = 0
    for t in src:
        if not t.get("done"):
            nt = pending_copy(t)
            if nt in existing:
                continue
            get_day(data, date_to).setdefault(key, []).append(nt)
            existing.append(nt)
            n += 1
    return n


def move_task(data, date_from, date_to, key, idx):
    """把 date_from 某分类第 idx 条任务搬到 date_to(顺延=搬家,非复制)。

    清完成痕迹(done/done_at/start_at),保留 text/tag/pinned/due/note 等
    定义字段;新位置必须带 done=False 键,否则勾选时 KeyError。
    下标越界(含负数)返回 False 不动数据,成功返回 True。"""
    tasks = get_day(data, date_from).get(key) or []
    if not (0 <= idx < len(tasks)):
        return False
    t = tasks.pop(idx)
    t["done"] = False
    t.pop("done_at", None)
    t.pop("start_at", None)
    get_day(data, date_to).setdefault(key, []).append(t)
    return True


def parse_routine_lines(lines, sections):
    """例行模板文本行 → [{text,key}](夜班2 dev33,classic 与组件树对话框共用)。

    空行与 # 注释行跳过;「任务文本 @分类」@分类可省略(默认第一个分类);
    @分类匹配:精确 → 前缀 → 兜第一个分类。"""
    out = []
    for raw in lines:
        line = (raw or "").strip()
        if not line or line.startswith("#"):
            continue
        text, q = line, ""
        if "@" in line:
            text, q = line.split("@", 1)
            text, q = text.strip(), q.strip()
        if not text:
            continue
        key = None
        for s in sections:  # 精确匹配优先
            if s["name"] == q:
                key = s["key"]
                break
        if key is None and q:
            for s in sections:  # 前缀匹配
                if s["name"].startswith(q):
                    key = s["key"]
                    break
        if key is None:
            key = sections[0]["key"] if sections else None
        if key:
            out.append({"text": text, "key": key})
    return out


def countdown_text(settings, today=None):
    """考研倒计时 (文案, 紧迫级别)；未设置/日期非法返回 None。
    级别: normal(>30天)/soon(>7天)/critical(>0)/today/done。
    桌面挂件与主窗徽章共用；颜色由调用方按各自主题映射(夜班2 dev35)。"""
    exam = (settings or {}).get("exam_date")
    if not exam:
        return None
    try:
        days = (dt.date.fromisoformat(exam)
                - (dt.date.fromisoformat(today) if today else dt.date.today())
                ).days
    except ValueError:
        return None
    if days > 30:
        return "距考研 %d 天" % days, "normal"
    if days > 7:
        return "距考研 %d 天" % days, "soon"
    if days > 0:
        return "距考研仅 %d 天!" % days, "critical"
    if days == 0:
        return "今天考研,加油!", "today"
    return "考研必胜!", "done"


COUNTDOWN_LEVEL_COLORS = {
    # 浅色/深色双值,组件树挂件直接取用;classic 原生实现保持不变
    "normal": ("#6D5BD0", "#A5B4FC"),
    "soon": ("#D97706", "#FBBF24"),
    "critical": ("#DC2626", "#F87171"),
    "today": ("#DC2626", "#F87171"),
    "done": ("#059669", "#34D399"),
}


def ensure_daily_routine(data, date):
    """把 settings.daily_routine=[{text,key}] 的例行任务补进 date 当天。

    幂等:按 text+key 查重,该日已有同文本任务则跳过;key 不在当前分类时
    兜第一个分类(同导入孤儿 key 教训);模板空/非列表/无分类返回 0。
    返回补入条数;调用方负责 save_data 与刷新。"""
    routine = (data.get("settings") or {}).get("daily_routine")
    if not isinstance(routine, list):
        return 0
    sections = data.get("sections") or []
    if not sections:
        return 0
    valid = {s.get("key") for s in sections}
    fallback = sections[0]["key"]
    n = 0
    for item in routine:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        key = item.get("key")
        if key not in valid:
            key = fallback
        tasks = get_day(data, date).get(key) or []
        if any(t.get("text") == text for t in tasks):
            continue
        add_task(data, date, key, text)
        n += 1
    return n


def _valid_hm_str(v):
    """宽松 HH:MM 校验(允许 24:00 这类边界写法交由展示层处理)。"""
    if not isinstance(v, str) or ":" not in v:
        return False
    h, _, m = v.partition(":")
    return h.isdigit() and m.isdigit() and 0 <= int(h) <= 24 and 0 <= int(m) <= 59


def add_study_segment(data, date, start, end, key):
    """记录一段学习时间段(study_log[日期] += {start,end,key})。

    归开始日;跨零点的段由调用方拆分或以 23:59 截尾。
    key 允许为空串(未分项目)。start/end 均为 HH:MM。"""
    if not (_valid_hm_str(start) and _valid_hm_str(end)):
        return False
    log = data.setdefault("study_log", {})
    log.setdefault(date, []).append(
        {"start": start, "end": end, "key": key or ""})
    return True


def get_study_log(data, date):
    """某天的学习时间段列表(按 start 排序;无记录返回 [])。"""
    segs = data.get("study_log", {}).get(date) or []
    return sorted((s for s in segs if isinstance(s, dict)),
                  key=lambda s: str(s.get("start", "")))


def is_overdue(task, now_hm=None, viewing_today=True):
    """未完成且已过当天截止时间(仅查看今天时判定)。"""
    due = task.get("due")
    if not viewing_today or not due or task.get("done"):
        return False
    return (now_hm or dt.datetime.now().strftime("%H:%M")) > due


QUOTES = [
    "慢慢来,比较快。",
    "你今天的努力,是幸运的伏笔。",
    "自律不是束缚,而是自由的地基。",
    "把眼前的这一页看完,就是最短的路。",
    "别慌,月亮也正在大海的某处迷茫。",
    "种一棵树最好的时间是十年前,其次是现在。",
    "坚持的意义,是让放弃变得可惜。",
    "现在的你,会感谢昨天没有放弃的自己。",
    "效率低没关系,千万别停。",
    "考研就像在黑屋子里洗衣服,天亮之前别停手。",
    "每一天的积累,都在为录取通知书投票。",
    "不怕慢,只怕站。",
    "真正的差距,是别人在你看不见的时候也在努力。",
    "目标不是用来仰望的,是用来拆成今天一页的。",
]


def get_quote(date=None, offset=0):
    """每日一句:按日期确定性轮换,同一天始终同一句;offset 供手动换句。"""
    d = (date or dt.date.today().isoformat()).replace("-", "")
    return QUOTES[(sum(int(c) for c in d) + offset) % len(QUOTES)]


def get_quote_for(data, date=None):
    """每日一句(含用户手动换句偏移,仅对指定日期生效)。"""
    d = date or dt.date.today().isoformat()
    off = int((data.get("settings") or {}).get(f"quote_off_{d}", 0))
    return get_quote(d, off)


def shuffle_quote(data, date=None):
    """手动换一句:偏移 +1(循环),并清理其他日期的偏移键防无界膨胀。"""
    d = date or dt.date.today().isoformat()
    s = data.setdefault("settings", {})
    old = int(s.get(f"quote_off_{d}", 0))
    for k in [k for k in s if k.startswith("quote_off_") and k != f"quote_off_{d}"]:
        del s[k]
    s[f"quote_off_{d}"] = old + 1
    return get_quote(d, old + 1)


def set_schedule_note(data, sid, date, note):
    """修改/清除日程在某天的备注(note 为空 = 清除)。"""
    for s in get_schedules(data):
        if s["id"] == sid and date in s.get("done_dates", []):
            notes = s.setdefault("notes", {})
            if note:
                notes[date] = note
            else:
                notes.pop(date, None)
            return


def delete_schedule(data, sid):
    lst = get_schedules(data)
    lst[:] = [s for s in lst if s["id"] != sid]


def get_items(data, date, key):
    """统一视图: 当天某分类的普通任务 + 日程, 供 UI 渲染。
    每项: {"kind", "text", "done", "idx"(task) 或 "sid"(schedule),
           "freq", "done_at"(完成时间), "note"(完成备注), "pinned"(置顶)}
    置顶任务排在最前;idx 始终是原始数组下标,排序不影响按 idx 操作。"""
    items = []
    tasks = list(enumerate((data.get("days", {}).get(date) or {}).get(key) or []))
    for i, t in sorted(tasks, key=lambda p: 0 if p[1].get("pinned") else 1):
        items.append({"kind": "task", "text": t.get("text", ""), "done": t.get("done", False),
                      "idx": i, "freq": "", "done_at": t.get("done_at", ""),
                      "note": t.get("note", ""), "tag": t.get("tag", ""),
                      "pinned": t.get("pinned", False),
                      "due": t.get("due", ""), "start_at": t.get("start_at", ""),
                      "est": t.get("est")})
    for s in get_schedules_for(data, date, key):
        items.append({"kind": "schedule", "text": s.get("text", ""),
                      "done": is_schedule_done(s, date), "sid": s["id"],
                      "freq": s.get("freq", "once"),
                      "done_at": s.get("done_times", {}).get(date, ""),
                      "note": s.get("notes", {}).get(date, ""),
                      "due": s.get("due", ""), "est": s.get("est"),
                      "pinned": s.get("pinned", False), "tag": s.get("tag", "")})
    return items


def day_stats(data, date):
    """(总数, 完成数) 含日程。"""
    total = done = 0
    for sec in data["sections"]:
        for it in get_items(data, date, sec["key"]):
            total += 1
            done += 1 if it["done"] else 0
    return total, done


def should_celebrate(data, date):
    """彩带庆祝判定(三代共用,纯函数不写数据):
    看的是今天、当天有任务、且全部完成、今天还没庆祝过 → True。"""
    if date != dt.date.today().isoformat():
        return False
    total, done = day_stats(data, date)
    if not total or done < total:
        return False
    return not data.get("settings", {}).get("celebrated_" + date)


def mark_celebrated(data, date):
    """落当天庆祝标记;顺带清理 60 天前的旧标记,settings 不无界膨胀。"""
    settings = data.setdefault("settings", {})
    cutoff = (dt.date.today() - dt.timedelta(days=60)).isoformat()
    stale = [k for k in settings
             if k.startswith("celebrated_") and k[len("celebrated_"):] < cutoff]
    for k in stale:
        del settings[k]
    settings["celebrated_" + date] = True


def guess_section(text):
    for key, pat in GUESS_RULES:
        if re.search(pat, text):
            return key
    return "course"


def apply_import_rows(data, items):
    """导入行落库(Excel/CSV 导入共用):逐条 add_task,带时间则补 due。
    items = [{date, time, content, key}](importer.normalize_import_rows 产物)。
    返回导入条数。"""
    n = 0
    for it in items:
        add_task(data, it["date"], it["key"], it["content"])
        if it.get("time"):
            tasks = get_day(data, it["date"]).get(it["key"]) or []
            if tasks:
                tasks[-1]["due"] = it["time"]
        n += 1
    return n


# ---------------- 快捷录入语法 ----------------
# 输入框支持:任务内容 @分类 #21:00(@ 自动归类,# 设当天截止)。


def parse_quick_entry(text, sections, default_key):
    """解析快捷语法,返回 (纯文本, 目标key, 当天截止HH:MM或"")。

    @分类:名称精确匹配优先,其次前缀匹配;无匹配则原样保留在文本里。
    #时间:HH:MM / HHMM / HH点MM;非法(如 25:00)原样保留。"""
    due = ""
    key = default_key
    m = re.search(r"#\s*(\d{1,2})(?:\s*[:：点]\s*(\d{1,2})|(\d{2}))?(?=\s|$)(?!\s*[:：点])",
                  text)
    if m:
        h = int(m.group(1))
        mi = int(m.group(2) or m.group(3) or 0)
        if h < 24 and mi < 60:
            due = f"{h:02d}:{mi:02d}"
            text = text[:m.start()] + " " + text[m.end():]
    m = re.search(r"@\s*([^\s@#]+)", text)
    if m:
        token = m.group(1)
        match = None
        for s in sections:
            if s["name"] == token:
                match = s["key"]
                break
        if match is None:
            for s in sections:
                if s["name"].startswith(token):
                    match = s["key"]
                    break
        if match:
            key = match
            text = text[:m.start()] + " " + text[m.end():]
    return re.sub(r"\s+", " ", text).strip(), key, due


def parse_task_input(text, sections, default_key):
    """完整任务输入解析(三代 UI 共用,语义与 classic _add_task 一致):
    快捷语法 @分类/#HH:MM + `任务 *`置顶 + `任务 ~45`预估分钟。
    返回 {text, key, due, pinned, est}。
    置顶与预估与书写顺序无关(sim8 演练发现:`*` 写在 ~ 前时旧顺序判不出置顶)。"""
    text, key, due = parse_quick_entry(text, sections, default_key)
    text = text.rstrip()
    est = None
    m_est = re.search(r"\s~(\d{1,4})$", text)
    if m_est:
        est = int(m_est.group(1))
        text = text[:m_est.start()].rstrip()
    pinned = text.endswith(" *")
    if pinned:
        text = text[:-2].rstrip()
        m_est = re.search(r"\s~(\d{1,4})$", text)
        if m_est:  # `任务 ~45 *` 写序:剥掉置顶符后尾部还剩预估
            est = int(m_est.group(1))
            text = text[:m_est.start()].rstrip()
    return {"text": text, "key": key, "due": due,
            "pinned": pinned, "est": est}


def add_task_full(data, date, default_key, text, est=None):
    """按完整语法解析并添加一条任务;空解析文本返回 None(不添加)。
    est 参数优先于语法预估;调用方自行 save_data。"""
    p = parse_task_input(text, data.get("sections") or [], default_key)
    if not p["text"]:
        return None
    add_task(data, date, p["key"], p["text"])
    tasks = get_day(data, date).get(p["key"]) or []
    if tasks:
        if p["due"]:
            tasks[-1]["due"] = p["due"]
        if p["pinned"]:
            tasks[-1]["pinned"] = True
        eff_est = est or p["est"]
        if eff_est:
            tasks[-1]["est"] = eff_est
    return p


# ---------------- 成就徽章 ----------------
# 口径:任务与长期日程的完成都计入;streak 用连续打卡口径。

ACH_DEFS = [
    ("streak3", "🔥", "初燃", "连续打卡 3 天", "streak", 3),
    ("streak7", "🔥", "一周不断", "连续打卡 7 天", "streak", 7),
    ("streak21", "🔥", "三周习惯", "连续打卡 21 天", "streak", 21),
    ("streak60", "🔥", "两月如一", "连续打卡 60 天", "streak", 60),
    ("streak100", "🔥", "百日征程", "连续打卡 100 天", "streak", 100),
    ("total50", "🏅", "五十而立", "累计完成 50 项", "total", 50),
    ("total200", "🏅", "二百斩", "累计完成 200 项", "total", 200),
    ("total500", "🏅", "五百大关", "累计完成 500 项", "total", 500),
    ("total1000", "🏅", "千项斩", "累计完成 1000 项", "total", 1000),
    ("day5", "⚡", "小丰收", "单日完成 5 项", "day", 5),
    ("day10", "⚡", "大丰收", "单日完成 10 项", "day", 10),
    ("day20", "⚡", "爆发日", "单日完成 20 项", "day", 20),
    ("active7", "📅", "初见坚持", "有完成记录 7 天", "active", 7),
    ("active30", "📅", "月度战友", "有完成记录 30 天", "active", 30),
    ("active100", "📅", "百日同行", "有完成记录 100 天", "active", 100),
    ("diary7", "📝", "复盘初心", "累计复盘 7 天", "diary", 7),
    ("diary30", "📝", "吾日三省", "累计复盘 30 天", "diary", 30),
]


def achievement_stats(data):
    """成就统计口径:(累计完成, 最高单日, 有完成记录的天数)。"""
    day_counts = {}
    total = 0
    for date, day in data.get("days", {}).items():
        n = sum(1 for tasks in day.values() for t in tasks if t.get("done"))
        if n:
            day_counts[date] = day_counts.get(date, 0) + n
            total += n
    for s in data.get("schedules", []):
        for date in s.get("done_dates", []):
            day_counts[date] = day_counts.get(date, 0) + 1
            total += 1
    best = max(day_counts.values(), default=0)
    active = sum(1 for c in day_counts.values() if c > 0)
    return total, best, active


def compute_achievements(data, today=None):
    """成就列表: [(id, 图标, 名称, 描述, 已达成, 进度文本)]。"""
    total, best, active = achievement_stats(data)
    cur = {"streak": streak_days(data, today), "total": total,
           "day": best, "active": active,
           "diary": len(data.get("diary") or {})}
    out = []
    for aid, icon, name, desc, kind, need in ACH_DEFS:
        v = cur[kind]
        out.append((aid, icon, name, desc, v >= need, f"{v}/{need}"))
    return out


def new_achievements(data):
    """已达成但尚未提醒过的成就(达成横幅用);统计页展示不走这里。"""
    toasted = set(data.get("settings", {}).get("ach_toasted") or [])
    return [a for a in compute_achievements(data) if a[4] and a[0] not in toasted]


def mark_achievements_toasted(data, ids):
    """把成就 id 记入已提醒名单(settings.ach_toasted,不无界膨胀——id 固定集)。"""
    settings = data.setdefault("settings", {})
    toasted = set(settings.get("ach_toasted") or [])
    settings["ach_toasted"] = sorted(toasted | set(ids))


def timeline_rows(data):
    """全部学习时间段行(日期升序): [日期, 开始, 结束, 分类, 时长(分钟)]。
    CSV 导出与时间线视图共用(夜班2 dev30)。"""
    names = {s["key"]: s["name"] for s in data.get("sections", [])}
    rows = []
    for date in sorted(data.get("study_log", {})):
        for seg in get_study_log(data, date):
            s_m = _hm_minutes(seg.get("start", ""))
            e_m = _hm_minutes(seg.get("end", ""))
            mins = (max(0, e_m - s_m)
                    if s_m is not None and e_m is not None else "")
            rows.append([date, seg.get("start", ""), seg.get("end", ""),
                         names.get(seg.get("key"), "未分项目"), mins])
    return rows


def study_csv_rows(data):
    """学习时长 CSV 行(日期升序): [日期, 学习分钟]。"""
    return [[iso, get_study_seconds(data, iso) // 60]
            for iso in sorted(data.get("study_time", {}))]


def diary_csv_rows(data):
    """复盘 CSV 行(日期升序): [日期, 复盘内容]。"""
    diary = data.get("diary", {})
    return [[date, diary[date]] for date in sorted(diary)]


def health_report_text(data):
    """完整数据体检报告(纯文本,TXT 导出用;口径与 health_summary 一致,
    补充任务/学习/测试/起居分区;夜班2 dev37 自 classic 移植)。"""
    today = dt.date.today().isoformat()
    lines = ["潼讯便签 · 数据体检报告",
             f"生成时间:{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ""]
    try:
        size_txt = f"{os.path.getsize(DATA_FILE) / 1024:.1f} KB"
    except OSError:
        size_txt = "未知"
    hs = dict(health_summary(data))
    lines += ["【存储】",
              f"数据文件:{DATA_FILE}({size_txt})",
              f"自动备份:{hs.get('自动备份', '0 份')}",
              f"回收站:{hs.get('回收站', '0 条')}",
              f"复盘:{hs.get('复盘', '0 天')}",
              f"学习日志:{hs.get('学习日志', '0 天')}",
              f"学习:{hs.get('学习', '0 天')}", ""]
    all_total = all_done = 0
    for day_tasks in data.get("days", {}).values():
        for tasks in day_tasks.values():
            all_total += len(tasks)
            all_done += sum(1 for t in tasks if t.get("done"))
    today_tasks = data.get("days", {}).get(today, {})
    t_total = sum(len(v) for v in today_tasks.values())
    t_done = sum(1 for v in today_tasks.values() for t in v if t.get("done"))
    lines += ["【任务】",
              f"项目数:{len(data.get('sections', []))}",
              f"今日任务:完成 {t_done} / 共 {t_total}",
              f"全部任务:完成 {all_done} / 共 {all_total}"
              f"(覆盖 {len(data.get('days', {}))} 天)",
              f"连续全勤打卡:{hs.get('连续打卡', '0 天')}", ""]
    total_sec = total_study_seconds(data)
    today_sec = get_study_seconds(data, today)
    lines += ["【学习】",
              f"今日学习:{today_sec // 60} 分钟",
              f"累计学习:{total_sec // 3600} 小时 {total_sec % 3600 // 60} 分钟"
              f"(有记录 {len(data.get('study_time', {}))} 天)", ""]
    lines += ["【测试计时】",
              f"记录条数:{len(data.get('test_records', []))}", ""]
    lines += ["【起居】",
              f"记录天数:{len(data.get('sleep_records', {}))} 天"]
    return "\n".join(lines)


def health_summary(data):
    """数据体检汇总(三代共用口径,与 classic 面板一致)。
    返回 [(标签, 值文本), ...]。"""
    try:
        size_txt = f"{os.path.getsize(DATA_FILE) / 1024:.1f} KB"
    except OSError:
        size_txt = "未知"
    bdir = os.path.join(os.path.dirname(DATA_FILE), "backups")
    try:
        baks = len([f for f in os.listdir(bdir) if f.startswith("data_")])
    except OSError:
        baks = 0
    try:
        streak = streak_days(data)
    except Exception:
        streak = 0
    study_days = sum(1 for v in (data.get("study_time") or {}).values() if v)
    all_total = all_done = 0
    for day in data.get("days", {}).values():
        for tasks in day.values():
            all_total += len(tasks)
            all_done += sum(1 for t in tasks if t.get("done"))
    return [
        ("数据体积", size_txt),
        ("自动备份", f"{baks} 份"),
        ("回收站", f"{len(get_trash(data))} 条"),
        ("连续打卡", f"{streak} 天"),
        ("复盘", f"{len(data.get('diary') or {})} 天"),
        ("学习日志", f"{len(data.get('study_log') or {})} 天"),
        ("学习", f"{study_days} 天"),
        ("任务", f"{all_done} / {all_total} 完成"),
    ]


def parse_date_value(v, fallback_date):
    """单元格 → (日期ISO串或None, 时间HH:MM或空)。"""
    if isinstance(v, dt.datetime):
        t = v.strftime("%H:%M") if (v.hour or v.minute) else ""
        return v.date().isoformat(), t
    if isinstance(v, dt.date):
        return v.isoformat(), ""
    if isinstance(v, dt.time):
        return None, v.strftime("%H:%M")
    if v is None:  # 空单元格:不能落到 str(None)="None"
        return None, ""
    s = str(v).strip()
    if not s:
        return None, ""
    m = re.match(r"^(\d{1,2})[:：点](\d{1,2})?分?$", s)
    if m:
        return None, f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"
    m = re.match(r"^(?:(\d{4})\s*[年/\-\.])?\s*(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})\s*日?$", s)
    if m:
        y = int(m.group(1)) if m.group(1) else fallback_date.year
        try:
            return dt.date(y, int(m.group(2)), int(m.group(3))).isoformat(), ""
        except ValueError:
            return None, s
    return None, s
