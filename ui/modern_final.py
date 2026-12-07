# -*- coding: utf-8 -*-
"""终极稳定版：真圆角 + 完整功能 + 无闪烁 + 悬浮窗。"""
import datetime as dt
import csv
import json
import math
import os
import calendar
import queue
import random
import re
import sys
import threading
import time
import tkinter as tk

try:
    import customtkinter as ctk
except ImportError:
    print("请先安装: pip install customtkinter")
    import sys
    sys.exit(1)

from tkinter import colorchooser, filedialog, messagebox, simpledialog
from core import data as data_api
from core import importer as importer_api
from core import report as report_api
from core import sound as sound_api
from . import theme_enhanced as T
from . import themes as themes_api
from . import quotes as quotes_api
from .components.ux import ToolTip, hide_tooltips


def _tool_icon_path():
    """打包工具目录下 icon.ico 的候选路径(悬浮窗/挂件标题栏图标与主窗一致)。"""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(os.path.join(sys._MEIPASS, "icon.ico"))
    cands.append(os.path.join(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))), "打包工具", "icon.ico"))
    for p in cands:
        try:
            if os.path.exists(p):
                return p
        except OSError:
            continue
    return None


def _lum(hexc):
    h = (hexc or "#FFD166").lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def text_on(hexc):
    """依背景亮度选可读文字色。"""
    return "#14101F" if _lum(hexc) > 0.6 else "#FFFFFF"


_BLEND_CACHE = {}       # (path,w,h,base_hex,fade,mtime) -> PhotoImage
_BLEND_CACHE_MAX = 12   # FIFO 上限,防长会话内存无界增长


def _cover_blend(path, size, base_hex, fade, master=None):
    """图片 cover 裁剪到 size,并与 base_hex 底色按 fade(0-1,1=原图)混合。

    结果按(路径/修改时间/尺寸/底色/透明度)缓存:启动、最小化还原、
    拖拽缩放等场景的重复混合直接命中缓存,PIL 解码不再阻塞主线程;
    图片被编辑(mtime 变化)自动失效,缓存超出上限丢弃最早项。"""
    from PIL import Image, ImageTk
    w, h = max(int(size[0]), 8), max(int(size[1]), 8)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        mtime = 0
    interpreter = getattr(master or tk._default_root, 'tk', None)
    key = (path, w, h, base_hex, round(float(fade), 3), mtime, id(interpreter))
    hit = _BLEND_CACHE.get(key)
    if hit is not None:
        return hit
    img = Image.open(path).convert("RGB")
    sr, tr = img.width / img.height, w / h
    if sr > tr:
        nh, nw = h, int(h * sr)
    else:
        nw, nh = w, int(w / sr)
    img = img.resize((max(nw, 1), max(nh, 1)))
    left, top = (nw - w) // 2, (nh - h) // 2
    img = img.crop((left, top, left + w, top + h))
    base = Image.new("RGB", (w, h), base_hex)
    photo = ImageTk.PhotoImage(Image.blend(base, img, min(max(fade, 0.0), 1.0)), master=master)
    if len(_BLEND_CACHE) >= _BLEND_CACHE_MAX:
        _BLEND_CACHE.pop(next(iter(_BLEND_CACHE)))
    _BLEND_CACHE[key] = photo
    return photo


def make_modal(dlg, parent):
    """窗口映射完成后再抢 grab。

    立即 grab_set 在打包(PyInstaller)环境下偶发"弹窗可见但所有点击失效"
    (窗口尚未 viewable 时 grab 时序错乱),延迟 + 重试是标准解法。"""
    hide_tooltips(parent)
    dlg.transient(parent)
    dlg._grab_job = dlg.after(120, lambda: _apply_grab(dlg))
    def cancel_grab(event):
        if event.widget is dlg and getattr(dlg, '_grab_job', None):
            try:
                dlg.after_cancel(dlg._grab_job)
            except tk.TclError:
                pass
            dlg._grab_job = None
    dlg.bind('<Destroy>', cancel_grab, add='+')


def _apply_grab(dlg):
    dlg._grab_job = None
    if not dlg.winfo_exists():
        return
    try:
        dlg.grab_set()
    except tk.TclError:
        dlg._grab_job = dlg.after(120, lambda: _apply_grab(dlg))
        return
    dlg.lift()
    dlg.focus_force()


def _bind_note_tooltip(widget, get_text):
    """Classic notes use the same in-window hint layer as other interfaces."""
    state = {"tip": None, "widget": widget, "get_text": get_text}

    def text():
        value = (get_text() or "").strip()
        return f"📝 {value}" if value else ""

    tooltip = ToolTip(widget, text, delay_ms=0,
                     options=lambda: dict(background=T.PANEL2, foreground=T.TEXT,
                                          font=(T.FONT, 11), wraplength=260),
                     on_change=lambda tip: state.update(tip=tip))
    state.update(enter=tooltip._schedule, leave=tooltip._hide,
                 close=tooltip._hide, controller=tooltip)
    return state


def parse_date_loose(s):
    """宽容的日期输入解析,弹窗共用:支持 / . 年 月 日 分隔与非补零月日(如 2026/9/1)。

    空串返回 None;非法(如 2026-13-40、残缺格式)抛 ValueError,由调用方提示。"""
    s = (s.strip().replace("年", "-").replace("月", "-").replace("日", "")
         .replace("/", "-").replace(".", "-"))
    if not s:
        return None
    y, m, d = s.split("-")  # 残缺格式在此抛 ValueError
    return dt.date(int(y), int(m), int(d)).isoformat()


def clamp_to_screen(win, x, y):
    """恢复保存坐标时夹回屏幕内:外接显示器拔掉/分辨率变小后,
    旧坐标可能整个落在屏幕外,悬浮窗/挂件会"消失"找不回来。"""
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    return (max(0, min(int(x), sw - 80)), max(0, min(int(y), sh - 40)))


class AddSectionDialog(ctk.CTkToplevel):
    """现代化的新增项目对话框。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.result = None

        # 窗口配置
        self.title("新增项目")
        self.geometry("400x220")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)

        make_modal(self, parent)

        # 等待窗口创建完成并居中(带屏幕边界钳制,同其他弹窗)
        self.update_idletasks()
        center_on(self, parent, 400, 220)

        self._build_ui()

    def _build_ui(self):
        """构建UI。"""
        # 标题栏
        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=60)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header, text="✨ 新增项目分类",
            font=(T.FONT, 16, "bold"), text_color=T.TEXT
        ).pack(pady=20)

        # 内容区
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=30, pady=20)

        # 提示文字
        ctk.CTkLabel(
            content, text="请输入项目名称：",
            font=(T.FONT, 12), text_color=T.SUBTLE
        ).pack(anchor="w", pady=(0, 10))

        # 输入框
        self.entry = ctk.CTkEntry(
            content,
            placeholder_text="例如：数学、英语、专业课...",
            fg_color=T.FIELD,
            border_color=T.ACCENT,
            border_width=2,
            corner_radius=10,
            height=45,
            font=(T.FONT, 13)
        )
        self.entry.pack(fill="x", pady=(0, 20))
        self.entry.focus()

        # 按钮区
        btn_frame = ctk.CTkFrame(content, fg_color="transparent")
        btn_frame.pack(fill="x")

        ctk.CTkButton(
            btn_frame, text="取消", width=120, height=40, corner_radius=10,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
            font=(T.FONT, 13),
            command=self._cancel
        ).pack(side="left", expand=True, padx=(0, 10))

        ctk.CTkButton(
            btn_frame, text="确定", width=120, height=40, corner_radius=10,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
            font=(T.FONT, 13, "bold"),
            command=self._ok
        ).pack(side="left", expand=True)

        # 绑定回车键
        self.entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

    def _ok(self):
        """确定。"""
        text = self.entry.get().strip()
        if text:
            self.result = text
            self.destroy()
        else:
            # 输入为空时，边框变红提示
            self.entry.configure(border_color=T.DANGER)
            self.after(500, lambda: self.entry.configure(border_color=T.ACCENT))

    def _cancel(self):
        """取消。"""
        self.result = None
        self.destroy()

    def get_result(self):
        """获取结果。"""
        self.wait_window()
        return self.result


class ScheduleDialog(ctk.CTkToplevel):
    """长期日程对话框：新建 + 管理。"""

    FREQS = [("once", "仅今天"), ("daily", "每天"), ("weekly", "每周"), ("monthly", "每月")]

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("长期日程")
        self.geometry("860x640")
        self.minsize(820, 600)
        self.resizable(True, True)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 860, 640)

        self.freq_var = ctk.StringVar(value="daily")
        self.weekday_vars = [ctk.BooleanVar(value=False) for _ in range(7)]
        self.editing_id = None  # 非空 = 正在编辑该日程
        self._build_ui()
        self.bind("<Escape>", lambda e: self.destroy())

    # ---------- UI ----------
    def _build_ui(self):
        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🔁 长期日程",
                     font=(T.FONT, 16, "bold"), text_color=T.TEXT).pack(pady=15)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=16)

        # 左：新建表单
        form = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                            border_width=1, border_color=T.LINE_LIGHT, width=380)
        form.pack(side="left", fill="y")
        form.pack_propagate(False)

        self.form_title = ctk.CTkLabel(form, text="新建日程", font=(T.FONT, 13, "bold"),
                                       text_color=T.TEXT)
        self.form_title.pack(anchor="w", padx=18, pady=(14, 6))

        # 分类
        self._label(form, "分类")
        names = [s["name"] for s in self.parent.data["sections"]]
        self.sec_menu = ctk.CTkOptionMenu(
            form, values=names, height=36, corner_radius=8,
            fg_color=T.FIELD, button_color=T.ACCENT, button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT, dropdown_text_color=T.TEXT,
            font=(T.FONT, 12))
        self.sec_menu.pack(fill="x", padx=18, pady=(0, 10))

        # 内容
        self._label(form, "内容")
        self.text_entry = ctk.CTkEntry(
            form, placeholder_text="例如：背 50 个单词", height=38, corner_radius=8,
            fg_color=T.FIELD, border_color=T.ACCENT, border_width=2,
            font=(T.FONT, 12))
        self.text_entry.pack(fill="x", padx=18, pady=(0, 10))

        # 频率
        self._label(form, "频率")
        freq_row = ctk.CTkFrame(form, fg_color="transparent")
        freq_row.pack(fill="x", padx=18, pady=(0, 6))
        freq_row.grid_columnconfigure((0, 1), weight=1)
        for index, (val, name) in enumerate(self.FREQS):
            ctk.CTkRadioButton(
                freq_row, text=name, value=val, variable=self.freq_var,
                fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                font=(T.FONT, 12), command=self._on_freq_change
            ).grid(row=index // 2, column=index % 2, sticky="w", padx=(0, 8), pady=3)

        # 周几（仅每周）—— 固定占位容器，避免布局跳动
        self.week_holder = ctk.CTkFrame(form, fg_color="transparent", height=28)
        self.week_holder.pack(fill="x", padx=18, pady=(0, 4))
        self.week_holder.pack_propagate(False)
        self.week_row = ctk.CTkFrame(self.week_holder, fg_color="transparent")
        self.month_hint = ctk.CTkLabel(self.week_holder, text="按开始日的号数重复；短月取月末。",
                                        font=(T.FONT, 11), text_color=T.SUBTLE)
        for i, name in enumerate(["一", "二", "三", "四", "五", "六", "日"]):
            ctk.CTkCheckBox(
                self.week_row, text=name, variable=self.weekday_vars[i],
                width=40, checkbox_width=18, checkbox_height=18,
                fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                font=(T.FONT, 11)
            ).pack(side="left", padx=1)

        # 日期
        date_row = ctk.CTkFrame(form, fg_color="transparent")
        date_row.pack(fill="x", padx=18, pady=(8, 4))
        left = ctk.CTkFrame(date_row, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True, padx=(0, 6))
        right = ctk.CTkFrame(date_row, fg_color="transparent")
        right.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(left, text="开始日期", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w")
        self.start_entry = self._date_entry(left)
        self.start_entry.insert(0, self.parent.current)

        self.end_label = ctk.CTkLabel(right, text="截止日期（留空=长期）", text_color=T.SUBTLE,
                                      font=(T.FONT, 11))
        self.end_label.pack(anchor="w")
        self.end_entry = self._date_entry(right)

        self.err_label = ctk.CTkLabel(form, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w", padx=18, pady=(4, 0))

        btn_row = ctk.CTkFrame(form, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(8, 16))
        self.cancel_btn = ctk.CTkButton(
            btn_row, text="取消编辑", width=88, height=40, corner_radius=10,
            fg_color=T.PANEL2, hover_color=T.BTN_HOVER, text_color=T.TEXT,
            font=(T.FONT, 12), command=self._cancel_edit)
        self.add_btn = ctk.CTkButton(
            btn_row, text="＋ 添加日程", height=40, corner_radius=10,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
            font=(T.FONT, 13, "bold"), command=self._submit)
        self.cancel_btn.pack_forget()  # 新建态隐藏,进入编辑态再显示
        self.add_btn.pack(side="left", fill="x", expand=True)

        # 右：已有日程
        right_panel = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                                   border_width=1, border_color=T.LINE_LIGHT)
        right_panel.pack(side="left", fill="both", expand=True, padx=(14, 0))
        ctk.CTkLabel(right_panel, text="已有日程", font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=18, pady=(14, 6))
        self.list_frame = ctk.CTkScrollableFrame(right_panel, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._on_freq_change()
        self._refresh_list()
        self.text_entry.focus()

    def _label(self, parent, text):
        ctk.CTkLabel(parent, text=text, text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w", padx=18, pady=(2, 2))

    def _date_entry(self, parent):
        e = ctk.CTkEntry(parent, placeholder_text="YYYY-MM-DD", height=34, corner_radius=8,
                         fg_color=T.FIELD, border_color=T.LINE, font=(T.FONT, 12))
        e.pack(fill="x")
        return e

    def _on_freq_change(self):
        freq = self.freq_var.get()
        if freq == "weekly":
            self.week_row.pack(fill="x")
        else:
            self.week_row.pack_forget()
        if freq == "monthly":
            self.month_hint.pack(anchor="w")
        else:
            self.month_hint.pack_forget()
        # 仅今天时截止日期无意义
        state = "disabled" if freq == "once" else "normal"
        self.end_entry.configure(state=state)
        self.end_label.configure(text="截止日期（仅今天无需填写）" if freq == "once"
                                 else "截止日期（留空=长期）")

    # ---------- 逻辑 ----------
    @staticmethod
    def _parse_date(s):
        return parse_date_loose(s)  # 空=None;非法抛 ValueError

    def _submit(self):
        text = self.text_entry.get().strip()
        if not text:
            self.err_label.configure(text="请输入日程内容")
            return
        try:
            start = self._parse_date(self.start_entry.get()) or self.parent.current
            end = None if self.freq_var.get() == "once" else self._parse_date(self.end_entry.get())
        except ValueError:
            self.err_label.configure(text="日期格式应为 YYYY-MM-DD")
            return
        if end and end < start:
            self.err_label.configure(text="截止日期不能早于开始日期")
            return

        freq = self.freq_var.get()
        weekdays = [i for i, v in enumerate(self.weekday_vars) if v.get()]
        if freq == "weekly" and not weekdays:
            self.err_label.configure(text="每周日程请至少勾选一个星期")
            return

        name = self.sec_menu.get()
        key = next((s["key"] for s in self.parent.data["sections"] if s["name"] == name),
                   self.parent.data["sections"][0]["key"])

        if self.editing_id:
            if not data_api.update_schedule(self.parent.data, self.editing_id,
                                            key, text, freq, start, end, weekdays):
                self.editing_id = None  # 日程已被删除:退回新建
                data_api.add_schedule(self.parent.data, key, text, freq, start,
                                      end, weekdays)
        else:
            data_api.add_schedule(self.parent.data, key, text, freq, start,
                                  end, weekdays)
        data_api.save_data(self.parent.data)

        self._reset_form()
        self._refresh_list()
        self.parent.render_cards()

    _add = _submit  # 兼容旧测试/旧调用

    def _reset_form(self):
        """清空表单并退回新建态。"""
        self.editing_id = None
        self.form_title.configure(text="新建日程")
        self.add_btn.configure(text="＋ 添加日程")
        self.cancel_btn.pack_forget()
        self.err_label.configure(text="")
        self.text_entry.delete(0, "end")
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, self.parent.current)
        self.end_entry.delete(0, "end")
        self.freq_var.set("daily")
        for v in self.weekday_vars:
            v.set(False)
        self._on_freq_change()

    def _edit(self, sid):
        """把已有日程载入左侧表单进入编辑态。"""
        s = next((x for x in data_api.get_schedules(self.parent.data)
                  if x.get("id") == sid), None)
        if not s:
            return
        self.editing_id = sid
        self.form_title.configure(text="编辑日程")
        self.add_btn.configure(text="💾 保存修改")
        if not self.cancel_btn.winfo_ismapped():
            self.cancel_btn.pack(side="left", padx=(0, 8), before=self.add_btn)
        sec_name = next((x["name"] for x in self.parent.data["sections"]
                         if x["key"] == s.get("key")), None)
        if sec_name:
            self.sec_menu.set(sec_name)
        self.text_entry.delete(0, "end")
        self.text_entry.insert(0, s.get("text", ""))
        self.freq_var.set(s.get("freq", "daily"))
        wds = set(s.get("weekdays", []))
        for i, v in enumerate(self.weekday_vars):
            v.set(i in wds)
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, s.get("start", self.parent.current))
        self.end_entry.delete(0, "end")
        if s.get("end"):
            self.end_entry.insert(0, s["end"])
        self._on_freq_change()
        self.err_label.configure(text="")

    def _cancel_edit(self):
        self._reset_form()

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        items = data_api.get_schedules(self.parent.data)
        if not items:
            ctk.CTkLabel(self.list_frame, text="✨ 还没有长期日程",
                         text_color=T.SUBTLE, font=(T.FONT, 11)).pack(pady=20)
            return
        sec_name = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        wk = ["一", "二", "三", "四", "五", "六", "日"]
        for s in items:
            row = ctk.CTkFrame(self.list_frame, fg_color=T.HOVER_BG, corner_radius=8)
            row.pack(fill="x", pady=3)
            freq = data_api.FREQ_NAMES.get(s.get("freq"), "")
            if s.get("freq") == "weekly":
                freq += "·" + "".join(wk[i] for i in s.get("weekdays", []))
            end = s.get("end") or "长期"
            info = f"{freq} | {s.get('start', '')} → {end} | {sec_name.get(s['key'], '')}"
            ctk.CTkLabel(row, text=s.get("text", ""), anchor="w", text_color=T.TEXT,
                         font=(T.FONT, 12, "bold")).pack(fill="x", padx=12, pady=(6, 0))
            ctk.CTkLabel(row, text=info, anchor="w", text_color=T.SUBTLE,
                         font=(T.FONT, 10)).pack(side="left", padx=12, pady=(0, 6))
            ctk.CTkButton(row, text="编辑", width=52, height=26, corner_radius=6,
                          fg_color="transparent", hover_color=T.HOVER_BG, text_color=T.TEXT,
                          font=(T.FONT, 11),
                          command=lambda sid=s["id"]: self._edit(sid)).pack(side="right", padx=(0, 2), pady=(0, 6))
            ctk.CTkButton(row, text="删除", width=52, height=26, corner_radius=6,
                          fg_color="transparent", hover_color=T.DANGER, text_color=T.SUBTLE,
                          font=(T.FONT, 11),
                          command=lambda sid=s["id"]: self._delete(sid)).pack(side="right", padx=(0, 6), pady=(0, 6))

    def _delete(self, sid):
        schedule = next((s for s in data_api.get_schedules(self.parent.data)
                         if s.get('id') == sid), None)
        if schedule is None:
            return
        data_api.push_trash(self.parent.data, self.parent.current,
                            schedule.get('key', ''), 'schedule', schedule)
        data_api.delete_schedule(self.parent.data, sid)
        data_api.save_data(self.parent.data)
        self._refresh_list()
        self.parent.render_cards()


class QuickScheduleDialog(ctk.CTkToplevel):
    """从卡片添加栏快捷创建长期日程:确认起止日期。"""

    def __init__(self, parent, freq_name, text):
        super().__init__(parent)
        self.parent = parent
        self.freq_name = freq_name
        self.result = None

        self.title("长期日程")
        self.geometry("400x320")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)  # 立即 grab_set 在打包环境下偶发点击失效

        center_on(self, parent, 400, 320)

        tip = {"每天": "此日程将在范围内每天出现",
               "每周": "按开始日期的星期重复；多选星期请用长期日程。",
               "每月": "按开始日期的号数重复；短月取月末。"}.get(freq_name, "")

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=f"🔁 {text}", font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT, wraplength=350).pack(pady=14, padx=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=26, pady=14)

        ctk.CTkLabel(content, text=tip, text_color=T.SUBTLE,
                     font=(T.FONT, 11), wraplength=345, justify="left").pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(content, text="开始日期", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w")
        self.start_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                        fg_color=T.FIELD, border_color=T.ACCENT, border_width=2,
                                        font=(T.FONT, 12))
        self.start_entry.pack(fill="x", pady=(2, 8))
        self.start_entry.insert(0, parent.current)

        ctk.CTkLabel(content, text="截止日期(留空=长期有效)", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w")
        self.end_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                      fg_color=T.FIELD, border_color=T.LINE,
                                      placeholder_text="YYYY-MM-DD",
                                      font=(T.FONT, 12))
        self.end_entry.pack(fill="x", pady=(2, 4))

        self.err_label = ctk.CTkLabel(content, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w")

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(8, 0))
        ctk.CTkButton(btns, text="取消", width=120, height=38, corner_radius=10,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._cancel
                      ).pack(side="left", expand=True, padx=(0, 10))
        ctk.CTkButton(btns, text="确定添加", width=140, height=38, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"), command=self._ok
                      ).pack(side="left", expand=True)

        self.start_entry.bind("<Return>", lambda e: self._ok())
        self.end_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
        self.start_entry.focus()

    @staticmethod
    def _parse(s):
        return parse_date_loose(s)  # 空=None;非法抛 ValueError

    def _ok(self):
        try:
            start = self._parse(self.start_entry.get())
            end = self._parse(self.end_entry.get())
        except ValueError:
            self.err_label.configure(text="日期格式应为 YYYY-MM-DD")
            return
        if not start:
            self.err_label.configure(text="请填写开始日期")
            return
        if end and end < start:
            self.err_label.configure(text="截止日期不能早于开始日期")
            return
        self.result = {"start": start, "end": end}
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result



def center_on(dlg, parent, w, h):
    """弹窗居中到父窗口(统一替代各弹窗里重复的坐标样板)。
    位置夹回屏幕内:父窗口贴近屏幕右/下缘时,弹窗不会跑到屏幕外。"""
    dlg.update_idletasks()
    x = max(0, min(parent.winfo_x() + (parent.winfo_width() - w) // 2,
                   dlg.winfo_screenwidth() - 200))
    y = max(0, min(parent.winfo_y() + (parent.winfo_height() - h) // 2,
                   dlg.winfo_screenheight() - 160))
    dlg.geometry(f"+{x}+{y}")


class DoneTimeDialog(ctk.CTkToplevel):
    """完成时间+备注弹窗:时间默认当前,备注可选;Enter=确定,Esc=取消(取消则不标记完成)。

    result 为完成时间 "HH:MM";备注经 self.note、开始时间经 self.start_result
    读取(不入 result,兼容旧调用)。"""

    def __init__(self, parent, title="完成时间", prefill="", note="",
                 start_prefill="", show_start=True):
        super().__init__(parent)
        self.result = None
        self.note = ""
        self.start_result = ""
        self.show_start = show_start
        self.title(title)
        self.geometry("340x330")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 340, 330)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=f"⏱ {title}", font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=26, pady=12)

        if show_start:
            ctk.CTkLabel(content, text="开始时间(可留空)", text_color=T.SUBTLE,
                         font=(T.FONT, 11)).pack(anchor="w")
            self.start_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                            fg_color=T.FIELD, border_color=T.LINE,
                                            placeholder_text="HH:MM(不填=不记录)",
                                            justify="center", font=(T.FONT, 14))
            self.start_entry.pack(fill="x", pady=(4, 2))
            if start_prefill:
                self.start_entry.insert(0, start_prefill)
            quick = ctk.CTkFrame(content, fg_color="transparent")
            quick.pack(fill="x", pady=(0, 8))
            for n, lbl in ((15, "−15分"), (30, "−30分"), (60, "−60分")):
                ctk.CTkButton(quick, text=lbl, width=64, height=26,
                              corner_radius=6, fg_color=T.PANEL2, text_color=T.TEXT,
                              hover_color=T.BTN_HOVER, font=(T.FONT, 11),
                              command=lambda n=n: self._fill_start(n)
                              ).pack(side="left", padx=(0, 6))

        ctk.CTkLabel(content, text="结束时间(留空 = 现在)", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w")
        self.time_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                       fg_color=T.FIELD, border_color=T.ACCENT, border_width=2,
                                       justify="center", font=(T.FONT, 14))
        self.time_entry.pack(fill="x", pady=(4, 8))
        self.time_entry.insert(0, prefill or data_api.now_hm())

        ctk.CTkLabel(content, text="完成备注(可选,完成后也可点 📝 补充)",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.note_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                       fg_color=T.FIELD, border_color=T.LINE,
                                       placeholder_text="例如:正确率 80%,明天复习错题",
                                       font=(T.FONT, 12))
        self.note_entry.pack(fill="x", pady=(4, 2))

        self.err_label = ctk.CTkLabel(content, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w")

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(btns, text="现在", width=76, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._now
                      ).pack(side="left")
        ctk.CTkButton(btns, text="取消", width=90, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._cancel
                      ).pack(side="right")
        ctk.CTkButton(btns, text="确定", width=110, height=36, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"), command=self._ok
                      ).pack(side="right", padx=(0, 8))

        self.time_entry.bind("<Return>", lambda e: self.note_entry.focus_set())
        self.note_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
        self.time_entry.focus_set()
        self.time_entry.select_range(0, "end")

    @staticmethod
    def parse(s):
        """宽容解析时间: 14:30 / 14点30 / 1430 / 14 → HH:MM 或 None。"""
        s = s.strip().replace("：", ":").replace("点", ":").replace("分", "")
        if not s:
            return None
        if s.isdigit() and len(s) == 4:
            s = s[:2] + ":" + s[2:]
        m = re.match(r"^(\d{1,2})(?::(\d{1,2}))?$", s)
        if not m:
            return None
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if h > 23 or mi > 59:
            return None
        return f"{h:02d}:{mi:02d}"

    def _now(self):
        self.time_entry.delete(0, "end")
        self.time_entry.insert(0, data_api.now_hm())
        self._ok()

    def _fill_start(self, minutes):
        """按结束时间倒推 N 分钟自动填开始时间(跨零点回绕)。"""
        base = self.parse(self.time_entry.get().strip()) or data_api.now_hm()
        h, m = base.split(":")
        s = (int(h) * 60 + int(m) - minutes) % 1440
        self.start_entry.delete(0, "end")
        self.start_entry.insert(0, f"{s // 60:02d}:{s % 60:02d}")

    def _ok(self):
        s = self.time_entry.get().strip()
        if not s:  # 留空 = 现在
            self.result = data_api.now_hm()
        else:
            parsed = self.parse(s)
            if not parsed:
                self.err_label.configure(text="格式应为 HH:MM,如 21:45")
                return
            self.result = parsed
        self.note = self.note_entry.get().strip()
        if self.show_start:
            ps = self.start_entry.get().strip()
            if ps:
                parsed_s = self.parse(ps)
                if not parsed_s:
                    self.err_label.configure(text="开始时间格式应为 HH:MM")
                    return
                self.start_result = parsed_s
            else:
                self.start_result = ""
        self.destroy()

    def _cancel(self):
        self.result = None
        self.note = ""
        self.start_result = ""
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result


class NoteDialog(ctk.CTkToplevel):
    """完成备注编辑弹窗:保存(空内容=清除备注)/取消;Ctrl+Enter 快捷保存。

    result: 保存时为字符串(可能为空串=清除);取消时为 None。"""

    def __init__(self, parent, prefill=""):
        super().__init__(parent)
        self.result = None
        self.title("完成备注")
        self.geometry("400x300")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 400, 300)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="📝 完成备注", font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=22, pady=12)

        self.box = ctk.CTkTextbox(content, height=120, fg_color=T.FIELD, wrap="word",
                                  font=(T.FONT, 12), corner_radius=8)
        self.box.pack(fill="both", expand=True)
        if prefill:
            self.box.insert("1.0", prefill)

        ctk.CTkLabel(content, text="Ctrl+Enter 保存;清空内容后保存即删除备注",
                     text_color=T.SUBTLE, font=(T.FONT, 10)).pack(anchor="w",
                                                                                pady=(4, 0))

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(btns, text="清除备注", width=90, height=36, corner_radius=8,
                      fg_color=T.PANEL2, hover_color=T.DANGER, text_color=T.SUBTLE,
                      font=(T.FONT, 12), command=self._clear
                      ).pack(side="left")
        ctk.CTkButton(btns, text="取消", width=90, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._cancel
                      ).pack(side="right")
        ctk.CTkButton(btns, text="保存", width=110, height=36, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"), command=self._save
                      ).pack(side="right", padx=(0, 8))

        self.box.bind("<Control-Return>", lambda e: self._save())
        self.bind("<Escape>", lambda e: self._cancel())
        self.box.focus_set()

    def _save(self):
        self.result = self.box.get("1.0", "end").strip()
        self.destroy()

    def _clear(self):
        self.result = ""
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result


class DailyRemindPopup(ctk.CTkToplevel):
    """每日固定提醒弹窗(如作息提醒):展示时间与文案,确认即关。"""

    def __init__(self, parent, time_hm, text):
        super().__init__(parent)
        self.parent = parent
        self._time_hm = time_hm
        self._text = text
        self.title("每日提醒")
        self.geometry("360x210")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        self.attributes("-topmost", True)
        make_modal(self, parent)

        center_on(self, parent, 360, 210)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0,
                              height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=f"⏰ 每日提醒 {time_hm}",
                     font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        ctk.CTkLabel(self, text=text or "时间到啦",
                     font=(T.FONT, 15, "bold"), text_color=T.TEXT,
                     wraplength=300, justify="center").pack(pady=(24, 10))

        ctk.CTkButton(self, text="我知道了", width=140, height=38,
                      corner_radius=8, fg_color=T.ACCENT,
                      hover_color=T.ACCENT_LIGHT, text_color="#FFFFFF",
                      font=(T.FONT, 12, "bold"),
                      command=self.destroy).pack(pady=6)
        ctk.CTkButton(self, text="⏰ 稍后 10 分钟", width=140, height=32,
                      corner_radius=8, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 11),
                      command=self._snooze).pack(pady=(0, 12))

    def _snooze(self):
        """稍后提醒:10 分钟后重弹本窗口(经 parent.after 排程)。"""
        self.parent.after(10 * 60 * 1000,
                          lambda: DailyRemindPopup(self.parent,
                                                   self._time_hm,
                                                   self._text))
        self.destroy()


class ReminderPopup(ctk.CTkToplevel):
    """到点提醒弹窗:展示某大项目今日完成情况。"""

    def __init__(self, parent, reminder):
        super().__init__(parent)
        self.parent = parent
        self.reminder = reminder
        self.title("任务提醒")
        self.geometry("380x460")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        self.attributes("-topmost", True)
        make_modal(self, parent)

        center_on(self, parent, 380, 460)

        sec = next((s for s in parent.data["sections"]
                    if s["key"] == reminder["key"]), None)
        sec_name = sec["name"] if sec else "项目"
        today = dt.date.today().isoformat()
        items = data_api.get_items(parent.data, today, reminder["key"])
        total = len(items)
        done = sum(1 for it in items if it["done"])
        unfinished = [it for it in items if not it["done"]]

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=54)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text=f"⏰ {reminder['time']} · {sec_name}",
                     font=(T.FONT, 15, "bold"), text_color=T.TEXT).pack(pady=15)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=22, pady=14)

        ctk.CTkLabel(content, text=f"今日完成 {done}/{total}",
                     font=(T.FONT, 18, "bold"),
                     text_color=T.GOOD if items and done == total else T.TEXT
                     ).pack(pady=(2, 10))

        if not items:
            ctk.CTkLabel(content, text="今天还没有任务,\n去主窗添加吧",
                         text_color=T.SUBTLE, font=(T.FONT, 12),
                         justify="center").pack(pady=20)
        elif done == len(items):
            ctk.CTkLabel(content, text="🎉 全部完成,做得漂亮!",
                         text_color=T.GOOD, font=(T.FONT, 13)).pack(pady=10)
        else:
            ctk.CTkLabel(content, text=f"还有 {len(unfinished)} 项未完成:",
                         text_color=T.SUBTLE, font=(T.FONT, 12),
                         anchor="w").pack(fill="x")
            for it in unfinished[:7]:
                text = it["text"]
                if it["kind"] == "schedule":
                    text = "🔁 " + text
                ctk.CTkLabel(content, text=f"○ {text}", text_color=T.TEXT,
                             font=(T.FONT, 12), anchor="w",
                             wraplength=300, justify="left").pack(fill="x", padx=(14, 0), pady=1)
            if len(unfinished) > 7:
                ctk.CTkLabel(content, text=f"…等 {len(unfinished)} 项",
                             text_color=T.SUBTLE,
                             font=(T.FONT, 11), anchor="w").pack(fill="x", padx=14)

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(btns, text="稍后 10 分钟", width=104, height=38,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 11),
                      command=self._snooze).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text="打开主窗", width=110, height=38, corner_radius=10,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12),
                      command=lambda: self._open_main()).pack(side="left", expand=True,
                                                              padx=(0, 8))
        ctk.CTkButton(btns, text="知道了", width=110, height=38, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"),
                      command=self.destroy).pack(side="left", expand=True)

        self.bind("<Escape>", lambda e: self.destroy())

    def _snooze(self):
        """稍后提醒:10 分钟后重弹同一提醒(经 parent.after,主窗存活即有效)。"""
        self.parent.after(10 * 60 * 1000,
                          lambda: ReminderPopup(self.parent, self.reminder))
        self.destroy()

    def _open_main(self):
        self.parent.deiconify()
        self.parent.lift()
        self.parent.focus_set()
        try:  # 跳到今天:跨零点后主窗可能停在昨天,提醒查看的永远是今日
            self.parent.jump(dt.date.today().isoformat())
        except Exception:
            pass
        self.destroy()


class RemindDialog(ctk.CTkToplevel):
    """定时提醒管理:为某大项目设置提醒时间,每天到点弹出完成情况。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("定时提醒")
        self.geometry("760x520")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 760, 520)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="⏰ 定时提醒",
                     font=(T.FONT, 16, "bold"), text_color=T.TEXT).pack(pady=15)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=16)

        # 左:新建
        form = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                            border_width=1, border_color=T.LINE_LIGHT, width=330)
        form.pack(side="left", fill="y")
        form.pack_propagate(False)

        ctk.CTkLabel(form, text="新建提醒", font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=18, pady=(14, 6))

        ctk.CTkLabel(form, text="提醒项目", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w", padx=18)
        names = [s["name"] for s in self.parent.data["sections"]]
        self.sec_menu = ctk.CTkOptionMenu(
            form, values=names, height=36, corner_radius=8,
            fg_color=T.FIELD, button_color=T.ACCENT, button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT, dropdown_text_color=T.TEXT,
            font=(T.FONT, 12))
        self.sec_menu.pack(fill="x", padx=18, pady=(2, 10))
        if names:
            self.sec_menu.set(names[0])

        ctk.CTkLabel(form, text="提醒时间", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w", padx=18)
        self.time_entry = ctk.CTkEntry(form, placeholder_text="HH:MM,如 22:00",
                                       height=36, corner_radius=8,
                                       fg_color=T.FIELD, border_color=T.ACCENT,
                                       border_width=2, justify="center",
                                       font=(T.FONT, 13))
        self.time_entry.pack(fill="x", padx=18, pady=(2, 4))
        self.time_entry.insert(0, "22:00")

        self.err_label = ctk.CTkLabel(form, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w", padx=18)

        ctk.CTkButton(form, text="＋ 添加提醒", height=40, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 13, "bold"),
                      command=self._add).pack(fill="x", padx=18, pady=(8, 10))

        ctk.CTkLabel(form, text="每天到点弹出该项目今日完成情况。\n软件需处于运行状态\n(最小化到悬浮窗也有效)。",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     justify="left").pack(anchor="w", padx=18, pady=(0, 14))

        # 每日固定提醒(独立于项目提醒;存 settings.daily_remind)
        ctk.CTkFrame(form, fg_color=T.LINE_LIGHT, height=1,
                     corner_radius=0).pack(fill="x", padx=18, pady=(0, 12))
        ctk.CTkLabel(form, text="📌 每日固定提醒(如作息)",
                     font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=18)
        ctk.CTkLabel(form, text="时间", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w", padx=18)
        self.daily_time = ctk.CTkEntry(form, placeholder_text="HH:MM,如 23:00",
                                       height=36, corner_radius=8,
                                       fg_color=T.FIELD,
                                       border_color=T.ACCENT, border_width=2,
                                       justify="center", font=(T.FONT, 13))
        self.daily_time.pack(fill="x", padx=18, pady=(2, 8))
        _dr = (self.parent.data.get("settings") or {}).get("daily_remind") or {}
        if isinstance(_dr, dict) and _dr.get("time"):
            self.daily_time.insert(0, _dr["time"])
        ctk.CTkLabel(form, text="提醒文案", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(anchor="w", padx=18)
        self.daily_text = ctk.CTkEntry(form, placeholder_text="如:该睡了,别熬大夜",
                                       height=36, corner_radius=8,
                                       fg_color=T.FIELD,
                                       border_color=T.ACCENT, border_width=2,
                                       font=(T.FONT, 13))
        self.daily_text.pack(fill="x", padx=18, pady=(2, 8))
        if isinstance(_dr, dict) and _dr.get("text"):
            self.daily_text.insert(0, _dr["text"])
        ctk.CTkButton(form, text="💾 保存每日固定提醒", height=38,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._save_daily_remind).pack(
            fill="x", padx=18, pady=(0, 6))
        self.daily_err = ctk.CTkLabel(form, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.daily_err.pack(anchor="w", padx=18, pady=(0, 10))

        # 右:已有提醒
        right_panel = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                                   border_width=1, border_color=T.LINE_LIGHT)
        right_panel.pack(side="left", fill="both", expand=True, padx=(14, 0))
        ctk.CTkLabel(right_panel, text="已有提醒", font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=18, pady=(14, 6))
        self.list_frame = ctk.CTkScrollableFrame(right_panel, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._refresh_list()
        self.bind("<Escape>", lambda e: self.destroy())

    def _save_daily_remind(self):
        """保存/清除每日固定提醒(time 合法 HH:MM;两项留空=清除)。"""
        t = self.daily_time.get().strip()
        text = self.daily_text.get().strip()
        if not t and not text:
            self.parent.data.get("settings", {}).pop("daily_remind", None)
            self.daily_err.configure(text="已清除每日固定提醒", text_color=T.SUBTLE)
            data_api.save_data(self.parent.data)
            return
        parsed = DoneTimeDialog.parse(t)
        if not parsed:
            self.daily_err.configure(text="时间格式应为 HH:MM,如 23:00")
            return
        self.parent.data.setdefault("settings", {})["daily_remind"] = {
            "time": parsed, "text": text}
        data_api.save_data(self.parent.data)
        self.daily_err.configure(text="已保存,每天到点弹出", text_color=T.GOOD)

    def _add(self):
        t = DoneTimeDialog.parse(self.time_entry.get())
        if not t:
            self.err_label.configure(text="时间格式应为 HH:MM,如 22:00")
            return
        name = self.sec_menu.get()
        key = next((s["key"] for s in self.parent.data["sections"]
                    if s["name"] == name), None)
        if not key:
            return
        data_api.add_reminder(self.parent.data, key, t)
        data_api.save_data(self.parent.data)
        self.err_label.configure(text="")
        self._refresh_list()

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        items = data_api.get_reminders(self.parent.data)
        if not items:
            ctk.CTkLabel(self.list_frame, text="🔔 还没有提醒,\n在左侧为常用项目添加一个",
                         text_color=T.SUBTLE, font=(T.FONT, 11),
                         justify="center").pack(pady=20)
            return
        sec_name = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        for r in items:
            row = ctk.CTkFrame(self.list_frame, fg_color=T.HOVER_BG, corner_radius=8)
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=f"⏰ 每天 {r['time']}", anchor="w",
                         text_color=T.TEXT, font=(T.FONT, 12, "bold")
                         ).pack(side="left", padx=12, pady=8)
            ctk.CTkLabel(row, text=sec_name.get(r.get("key"), "已删项目"), anchor="e",
                         text_color=T.SUBTLE, font=(T.FONT, 11)
                         ).pack(side="left", padx=8)
            ctk.CTkButton(row, text="删除", width=52, height=26, corner_radius=6,
                          fg_color="transparent", hover_color=T.DANGER,
                          text_color=T.SUBTLE, font=(T.FONT, 11),
                          command=lambda rid=r["id"]: self._delete(rid)
                          ).pack(side="right", padx=8)

    def _delete(self, rid):
        data_api.delete_reminder(self.parent.data, rid)
        data_api.save_data(self.parent.data)
        self._refresh_list()


class BgDialog(ctk.CTkToplevel):
    """背景图片设置:窗口背景图 + 卡片整体底图,各带不透明度滑条。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("背景图片")
        self.geometry("460x470")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 460, 470)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🖼 背景图片", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=13)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=22, pady=12)
        s = self.parent.data["settings"]

        ctk.CTkLabel(body, text="窗口背景图(自适应拉伸填充)", text_color=T.SUBTLE,
                     font=(T.FONT, 12), anchor="w").pack(fill="x")
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkButton(row, text="选择背景图", width=140, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      command=self.pick_bg).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="清除", width=80, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      command=self.clear_bg).pack(side="left")
        self.bg_state = ctk.CTkLabel(body, text=self._state("bg_img"),
                                     text_color=T.SUBTLE, font=(T.FONT, 11),
                                     anchor="w")
        self.bg_state.pack(fill="x")
        self.bg_scale = ctk.CTkSlider(body, from_=0, to=100, command=self.on_bg_fade)
        self.bg_scale.set(s.get("bg_fade", 70))
        self.bg_scale.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(body, text="卡片整体底图(单个卡片可在其 ⋮ 里单独设置)",
                     text_color=T.SUBTLE, font=(T.FONT, 12),
                     anchor="w").pack(fill="x")
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkButton(row, text="选择整体卡片图", width=140, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      command=self.pick_card).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="清除", width=80, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      command=self.clear_card).pack(side="left")
        self.card_state = ctk.CTkLabel(body, text=self._state("card_img"),
                                       text_color=T.SUBTLE, font=(T.FONT, 11),
                                       anchor="w")
        self.card_state.pack(fill="x")
        self.card_scale = ctk.CTkSlider(body, from_=0, to=100, command=self.on_card_fade)
        self.card_scale.set(s.get("card_fade", 25))
        self.card_scale.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(body, text="不透明度:100=完全显示图片,0=纯主题色。\n"
                                "背景图随内容滚动;卡片底图按卡片尺寸自适应裁剪。",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     justify="left").pack(fill="x", pady=(4, 0))

        sw = ctk.CTkSwitch(body, text="🔔 任务完成音效",
                           progress_color=T.ACCENT, font=(T.FONT, 12))
        if s.get("sound_on") is not False:
            sw.select()
        sw.configure(command=lambda: (
            s.__setitem__("sound_on", sw.get() in (1, "on", True)),
            data_api.save_data(self.parent.data)))
        sw.pack(anchor="w", pady=(12, 0))

        self.bind("<Escape>", lambda e: self.destroy())

    def _state(self, key):
        p = self.parent.data["settings"].get(key)
        if not p:
            return "未设置"
        # 文件被移动/删除后如实提示,而不是永远显示"已设置"
        return "已设置" if os.path.exists(p) else "文件缺失,请重新选择"

    def destroy(self):
        job = getattr(self, '_fade_job', None)
        if job:
            self.after_cancel(job)
            self._fade_job = None
            data_api.save_data(self.parent.data)
        super().destroy()

    def _save_refresh(self):
        data_api.save_data(self.parent.data)
        self.parent.refresh_bg()
        self.bg_state.configure(text=self._state("bg_img"))
        self.card_state.configure(text=self._state("card_img"))

    def _debounced_save_refresh(self, delay=150):
        """滑条连续拖动时每格都会回调;只保留最后一次,避免卡顿。"""
        job = getattr(self, "_fade_job", None)
        if job:
            self.after_cancel(job)
        self._fade_job = self.after(delay, self._save_refresh)

    def pick_bg(self):
        p = filedialog.askopenfilename(
            title="选择背景图", parent=self,
            filetypes=[("图片", "*.jpg *.jpeg *.png *.bmp *.webp"), ("所有文件", "*.*")])
        if p:
            self.parent.data["settings"]["bg_img"] = p
            self._save_refresh()

    def clear_bg(self):
        self.parent.data["settings"]["bg_img"] = None
        self._save_refresh()

    def pick_card(self):
        p = filedialog.askopenfilename(
            title="选择整体卡片图", parent=self,
            filetypes=[("图片", "*.jpg *.jpeg *.png *.bmp *.webp"), ("所有文件", "*.*")])
        if p:
            self.parent.data["settings"]["card_img"] = p
            self._save_refresh()

    def clear_card(self):
        self.parent.data["settings"]["card_img"] = None
        self._save_refresh()

    def on_bg_fade(self, v):
        self.parent.data["settings"]["bg_fade"] = int(float(v))
        self._debounced_save_refresh()

    def on_card_fade(self, v):
        self.parent.data["settings"]["card_fade"] = int(float(v))
        self._debounced_save_refresh()


class SearchDialog(ctk.CTkToplevel):
    """全局搜索:所有日期的任务与长期日程,点结果跳到那天。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("全局搜索")
        self.geometry("620x560")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 620, 560)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🔍 全局搜索", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(12, 4))
        self.entry = ctk.CTkEntry(row, placeholder_text="输入关键词,搜索全部任务与日程…",
                                  height=38, corner_radius=8, fg_color=T.FIELD,
                                  border_color=T.ACCENT, border_width=2,
                                  font=(T.FONT, 12))
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(row, text="搜索", width=84, height=38, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"),
                      command=self.do_search).pack(side="left")
        self.entry.bind("<Return>", lambda e: self.do_search())

        self.hint = ctk.CTkLabel(self, text="", text_color=T.SUBTLE,
                                 font=(T.FONT, 11), anchor="w")
        self.hint.pack(fill="x", padx=18)

        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=14, pady=(4, 12))

        self.bind("<Escape>", lambda e: self.destroy())
        self.entry.focus()

    def do_search(self):
        kw = self.entry.get().strip()
        results = data_api.search_all(self.parent.data, kw)
        for w in self.list_frame.winfo_children():
            w.destroy()
        if not kw:
            self.hint.configure(text="请输入关键词")
            return
        self.hint.configure(text=f"共 {len(results)} 条结果(点击跳到对应日期)")
        if not results:
            ctk.CTkLabel(self.list_frame, text="没有匹配的内容",
                         text_color=T.SUBTLE, font=(T.FONT, 12)).pack(pady=20)
            return
        for r in results[:100]:
            row = ctk.CTkFrame(self.list_frame, fg_color=T.HOVER_BG, corner_radius=8)
            row.pack(fill="x", pady=3)
            mark = "🔁 " if r["kind"] == "schedule" else ""
            state = "✓ " if r["done"] else ""
            head = f"{r['date']}  {r['name']}  {mark}{state}"
            base_color = T.DONE_C if r["done"] else T.TEXT
            # 关键词高亮:按原文大小写不敏感定位,切成 前/关键词/后 三段
            body = r["text"]
            at = body.lower().find(kw.lower()) if kw else -1
            segs = []
            if at < 0:
                segs.append((head + body, base_color, False))
            else:
                segs.append((head + body[:at], base_color, False))
                segs.append((body[at:at + len(kw)], T.ACCENT, True))
                segs.append((body[at + len(kw):], base_color, False))
            first = True
            for stxt, scol, sbold in segs:
                if not stxt:
                    continue
                lbl = ctk.CTkLabel(row, text=stxt, anchor="w", cursor="hand2",
                                   text_color=scol,
                                   font=(T.FONT, 12, "bold") if sbold
                                   else (T.FONT, 12))
                lbl.pack(side="left", padx=(12 if first else 0, 0), pady=8)
                if r["kind"] == "task":
                    lbl.bind("<Button-1>",
                             lambda e, d=r["date"]: self._jump(d))
                first = False
            if r["kind"] != "task":
                btn = ctk.CTkButton(row, text="管理", width=56, height=26, corner_radius=6,
                                    fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                                    font=(T.FONT, 11),
                                    command=lambda: ScheduleDialog(self.parent))
                btn.pack(side="right", padx=8)

    def _jump(self, date):
        self.parent.jump(date)
        self.destroy()


class StatsDialog(ctk.CTkToplevel):
    """学习统计:近14天完成条形图 + 连续打卡 + 各项目累计。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("学习统计")
        self.geometry("620x740")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 620, 740)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="📈 学习统计", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=12)

        streak = data_api.streak_days(self.parent.data)
        ctk.CTkLabel(body, text=f"🔥 连续打卡 {streak} 天",
                     font=(T.FONT, 17, "bold"),
                     text_color=T.GOOD if streak else T.SUBTLE).pack(anchor="w")

        # 累计学习时长(全部日期求和)
        total_study = data_api.total_study_seconds(self.parent.data)
        if total_study:
            _h, _r = divmod(total_study, 3600)
            ctk.CTkLabel(body, text=f"📚 累计学习 {_h} 小时 {_r // 60} 分钟",
                         text_color=T.INFO, font=(T.FONT, 13, "bold"),
                         anchor="w").pack(anchor="w", pady=(6, 0))

        # 今日逾期任务汇总(跨分类)
        today_iso = dt.date.today().isoformat()
        overdue = []
        for sec in self.parent.data["sections"]:
            for it in data_api.get_items(self.parent.data, today_iso, sec["key"]):
                if it["kind"] == "task" and not it["done"] \
                        and data_api.is_overdue(it):
                    overdue.append((sec, it))
        if overdue:
            ctk.CTkLabel(body, text=f"⏰ 今日逾期 {len(overdue)} 项(超过截止时间未完成):",
                         text_color=T.DANGER, font=(T.FONT, 12, "bold"),
                         anchor="w").pack(fill="x", pady=(4, 2))
            for sec, it in overdue[:10]:
                ctk.CTkLabel(body, text=f"   ● [{sec['name']}] {it['text']}  ⏰{it.get('due', '')}",
                             text_color=T.DANGER, font=(T.FONT, 11),
                             anchor="w").pack(fill="x")
            if len(overdue) > 10:
                ctk.CTkLabel(body, text=f"   …等共 {len(overdue)} 项",
                             text_color=T.SUBTLE,
                             font=(T.FONT, 10), anchor="w").pack(fill="x")

        # 成就徽章
        ctk.CTkLabel(body, text="🏆 成就", text_color=T.SUBTLE,
                     font=(T.FONT, 11), anchor="w").pack(fill="x", pady=(10, 4))
        achs = data_api.compute_achievements(self.parent.data)
        agrid = ctk.CTkFrame(body, fg_color="transparent")
        agrid.pack(fill="x")
        for i in range(0, len(achs), 2):
            rowf = ctk.CTkFrame(agrid, fg_color="transparent")
            rowf.pack(fill="x", pady=1)
            for aid, icon, name, desc, ok, prog in achs[i:i + 2]:
                chip = ctk.CTkFrame(rowf, fg_color=T.HOVER_BG if ok else T.PANEL,
                                    corner_radius=8)
                chip.pack(side="left", fill="x", expand=True, padx=(0, 6))
                ctk.CTkLabel(chip, text=f"{icon if ok else '🔒'} {name}",
                             text_color=T.TEXT if ok else T.SUBTLE,
                             font=(T.FONT, 11, "bold"),
                             anchor="w").pack(anchor="w", padx=8, pady=(3, 0))
                ctk.CTkLabel(chip, text=desc if ok else f"{desc}({prog})",
                             text_color=T.GOOD if ok else T.SUBTLE,
                             font=(T.FONT, 9),
                             anchor="w").pack(anchor="w", padx=8, pady=(0, 3))

        ctk.CTkLabel(body, text="近 14 天完成情况(条=完成量,灰=未完成量)",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     anchor="w").pack(fill="x", pady=(10, 4))
        stats = data_api.last_days_stats(self.parent.data, 14)
        max_total = max([t for _, t, _ in stats] + [1])
        for iso, total, done in stats:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=iso[5:], width=44, text_color=T.SUBTLE,
                         font=(T.FONT, 11)).pack(side="left")
            bar = ctk.CTkFrame(row, fg_color="transparent", height=16)
            bar.pack(side="left", fill="x", expand=True, padx=6)
            if total:
                w_done = int(done / max_total * 380)
                w_rest = int((total - done) / max_total * 380)
                if w_done:
                    ctk.CTkFrame(bar, fg_color=T.GOOD, height=14, width=w_done,
                                 corner_radius=4).pack(side="left", padx=1)
                if w_rest:
                    ctk.CTkFrame(bar, fg_color=T.PANEL2, height=14, width=w_rest,
                                 corner_radius=4).pack(side="left", padx=1)
            ctk.CTkLabel(row, text=f"{done}/{total}", width=52, text_color=T.TEXT,
                         font=(T.FONT, 11)).pack(side="right")

        # 近 7 天学习时长(分钟)——数据来自顶栏学习计时、手动补记与分摊
        ctk.CTkLabel(body, text="📖 近 7 天学习时长(分钟)",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     anchor="w").pack(fill="x", pady=(10, 4))
        week_study = []
        max_study = 1
        for k in range(6, -1, -1):
            d_iso = (dt.date.today() - dt.timedelta(days=k)).isoformat()
            v = data_api.get_study_seconds(self.parent.data, d_iso)
            week_study.append((d_iso, v))
            max_study = max(max_study, v)
        for d_iso, v in week_study:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=f"{d_iso[5:]} {v // 60}分", width=88,
                         text_color=T.TEXT if v else T.SUBTLE,
                         font=(T.FONT, 11)).pack(side="left")
            bar2 = ctk.CTkFrame(row, fg_color="transparent", height=14)
            bar2.pack(side="left", fill="x", expand=True, padx=6)
            if v:
                ctk.CTkFrame(bar2, fg_color=T.ACCENT, height=10,
                             width=max(8, int(v / max_study * 300)),
                             corner_radius=3).pack(side="left", anchor="w")
        # 近 7 天日均(含未学习的 0 天),一句话掌握节奏
        # week_study 存秒:先求和除以 7 天,再换算成分钟
        avg7 = sum(v for _, v in week_study) // 7 // 60
        ctk.CTkLabel(body, text=f"📈 近 7 天日均 {avg7} 分钟",
                     text_color=T.TEXT, font=(T.FONT, 11), anchor="w"
                     ).pack(fill="x", pady=(2, 0))

        # 本周学习 vs 上周同期(周一至今;双方 0 不显示)
        ws_now = data_api.week_study_seconds(self.parent.data)
        ws_last = data_api.week_study_seconds(
            self.parent.data, (dt.date.today() - dt.timedelta(days=7)).isoformat())
        if ws_now > 0 or ws_last > 0:
            dmin = (ws_now - ws_last) // 60
            if dmin > 0:
                w_txt2, w_col2 = f"📚 本周学习 {ws_now // 60} 分(较上周同期 +{dmin} 分 🔥)", T.GOOD
            elif dmin < 0:
                w_txt2, w_col2 = f"📚 本周学习 {ws_now // 60} 分(较上周同期 {dmin} 分)", T.SUBTLE
            else:
                w_txt2, w_col2 = f"📚 本周学习 {ws_now // 60} 分(与上周同期持平)", T.SUBTLE
            ctk.CTkLabel(body, text=w_txt2, text_color=w_col2,
                         font=(T.FONT, 11), anchor="w"
                         ).pack(fill="x", pady=(2, 0))

        # 学习热力图(近 15 周,GitHub 风格)
        ctk.CTkLabel(body, text="🔥 学习热力图(近 15 周,颜色越亮完成越多)",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     anchor="w").pack(fill="x", pady=(12, 4))
        self._heat_canvas = tk.Canvas(body, width=280, height=150,
                                      bg=T.BG, highlightthickness=0)
        self._heat_canvas.pack(anchor="w", padx=(44, 0))
        self._draw_heatmap()

        ctk.CTkLabel(body, text="各项目累计完成", text_color=T.SUBTLE,
                     font=(T.FONT, 11), anchor="w").pack(fill="x", pady=(12, 2))
        total_by = {}
        for day in self.parent.data.get("days", {}).values():
            for key, tasks in day.items():
                total_by[key] = total_by.get(key, 0) + sum(1 for t in tasks if t.get("done"))
        for s in self.parent.data["sections"]:
            n = total_by.get(s["key"], 0)
            ctk.CTkLabel(body, text=f"● {s['name']} — 累计完成 {n} 项",
                         text_color=s.get("color", "#FFD166"),
                         font=(T.FONT, 12), anchor="w").pack(fill="x")

        # 连续打卡:截至今天每天完成≥1项(任务或日程)
        streak = data_api.streak_days(self.parent.data)
        ctk.CTkLabel(
            body, text=f"🔥 连续打卡 {streak} 天(每天完成≥1项)",
            text_color=T.GOOD if streak >= 3 else T.TEXT,
            font=(T.FONT, 12, "bold"), anchor="w"
        ).pack(fill="x", pady=(8, 0))

        # 本周完成 vs 周目标(点击本行设置/修改目标)
        w_txt, w_col = self._week_text()
        self._week_lbl = ctk.CTkLabel(
            body, text=w_txt, text_color=w_col,
            font=(T.FONT, 12, "bold"), anchor="w", cursor="hand2"
        )
        self._week_lbl.pack(fill="x", pady=(6, 0))
        self._week_lbl.bind("<Button-1>", lambda e: self._set_week_goal())

        # 较上周同期(上周一至上周同 weekday;双方都为 0 不显示)
        wd_now = data_api.week_done(self.parent.data)
        wd_last = data_api.week_done(
            self.parent.data, (dt.date.today() - dt.timedelta(days=7)).isoformat())
        if wd_now > 0 or wd_last > 0:
            diff = wd_now - wd_last
            if diff > 0:
                c_txt, c_col = f"📊 较上周同期 +{diff} 项 🔥", T.GOOD
            elif diff < 0:
                c_txt, c_col = f"📊 较上周同期 {diff} 项", T.SUBTLE
            else:
                c_txt, c_col = "📊 与上周同期持平", T.SUBTLE
            ctk.CTkLabel(
                body, text=c_txt, text_color=c_col,
                font=(T.FONT, 11), anchor="w"
            ).pack(fill="x", pady=(2, 0))

        # 今日专注次数(番茄完成自动记录的任务数)
        focus_n = 0
        for sec in self.parent.data["sections"]:
            for it in data_api.get_items(
                    self.parent.data, dt.date.today().isoformat(), sec["key"]):
                if it["done"] and it["text"].startswith("🍅 专注"):
                    focus_n += 1
        if focus_n:
            ctk.CTkLabel(
                body, text=f"🍅 今日专注 {focus_n} 次",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(6, 0))

        # 本周番茄专注(与 week_review_text 概要同口径,周一至今;有记录才显示)
        week_focus = data_api.week_pomodoro_count(self.parent.data)
        if week_focus:
            ctk.CTkLabel(
                body, text=f"🍅 本周番茄专注 {week_focus} 次",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(4, 0))

        # 高效时段(全部完成任务的 done_at 小时众数,无数据不显示)
        pk = data_api.peak_hour(self.parent.data)
        if pk:
            ctk.CTkLabel(
                body, text=f"⏰ 高效时段 {pk[0]} 点(共 {pk[1]} 次)",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(6, 0))

        # 今日任务耗时(区间合计,无记录不显示)
        dur = data_api.task_minutes(
            self.parent.data, dt.date.today().isoformat())
        if dur:
            dur_txt = (f"{dur // 60} 时 {dur % 60} 分" if dur >= 60
                       else f"{dur} 分钟")
            ctk.CTkLabel(
                body, text=f"⏱ 今日任务耗时 {dur_txt}(按开始-结束时间)",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(6, 0))

        # 连续复盘天数(今天没写从昨天起算;≥3 天绿色,从未复盘不显示)
        sk = data_api.diary_streak(self.parent.data)
        if sk:
            ctk.CTkLabel(
                body, text=f"📝 连续复盘 {sk} 天",
                text_color=T.GOOD if sk >= 3 else T.TEXT,
                font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(6, 0))

        # 连续学习天数(今天没学从昨天起算;≥3 天绿色,从未学习不显示)
        ssk = data_api.study_streak(self.parent.data)
        if ssk:
            ctk.CTkLabel(
                body, text=f"📖 连续学习 {ssk} 天",
                text_color=T.GOOD if ssk >= 3 else T.TEXT,
                font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(6, 0))

        # 数据体检
        self._health_lbl = ctk.CTkLabel(body, text="", text_color=T.SUBTLE,
                                        font=(T.FONT, 11),
                                        anchor="w", justify="left")
        self._health_lbl.pack(fill="x", pady=(14, 4))
        trash_n = len(data_api.get_trash(self.parent.data))
        self._trash_btn = None
        if trash_n:
            self._trash_btn = ctk.CTkButton(
                body, text=f"🧹 清空回收站({trash_n} 条)", height=32, corner_radius=8,
                fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.DANGER,
                font=(T.FONT, 12), command=self._empty_trash)
            self._trash_btn.pack(anchor="w", pady=(0, 4))
        self._backup_btn = None
        if self._list_backups():
            self._backup_btn = ctk.CTkButton(
                body, text="🕘 从最近备份恢复", height=32, corner_radius=8,
                fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.ACCENT,
                font=(T.FONT, 12), command=self._restore_backup)
            self._backup_btn.pack(anchor="w", pady=(0, 4))
        self._refresh_health()

        ctk.CTkButton(body, text="📝 今日复盘", height=40, corner_radius=10,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.ACCENT,
                      font=(T.FONT, 13, "bold"),
                      command=self._open_diary).pack(fill="x", pady=(10, 4))
        ctk.CTkButton(body, text="🖼 生成今日战报图片", height=40, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 13, "bold"),
                      command=self._export_report).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="📈 生成每周战报图片(近 7 天)", height=40,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.ACCENT,
                      font=(T.FONT, 13, "bold"),
                      command=self._export_week_report).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="📤 导出学习时长(CSV)", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._export_study_csv).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="📝 导出复盘(CSV)", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._export_diary_csv).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="🕒 导出学习时间线(CSV)", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._export_studylog_csv).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="📋 生成本周复盘草稿(复制到剪贴板)", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._copy_week_review).pack(fill="x", pady=(4, 4))
        ctk.CTkButton(body, text="⚙ 每日例行模板(每天自动补进今天)", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=lambda: RoutineDialog(self.parent)).pack(
            fill="x", pady=(4, 4))
        tl = self._timeline_text()
        if tl:
            ctk.CTkLabel(body, text=tl, font=(T.FONT, 11),
                         text_color=T.SUBTLE, justify="left",
                         wraplength=430).pack(anchor="w", pady=(8, 0))
        mt = self._majors_text()
        if mt:
            ctk.CTkLabel(body, text=mt, font=(T.FONT, 11),
                         text_color=T.SUBTLE, justify="left",
                         wraplength=430).pack(anchor="w", pady=(4, 0))
        ctk.CTkButton(body, text="📋 导出数据体检报告", height=36,
                      corner_radius=10, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 12),
                      command=self._export_health_report).pack(fill="x", pady=(4, 4))

        self.bind("<Escape>", lambda e: self.destroy())

    def _timeline_text(self):
        """「今天时间线」文本:把当天学习时间段按 start 排序展示;无数据返回空。"""
        today = dt.date.today().isoformat()
        segs = data_api.get_study_log(self.parent.data, today)
        if not segs:
            return ""
        names = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        parts = []
        total_min = 0
        for x in segs:
            label = names.get(x.get("key"), "未分项目" if x.get("key") else "计时")
            parts.append(f"{x.get('start','?')}-{x.get('end','?')} {label}")
            s_m = data_api._hm_minutes(x.get("start", ""))
            e_m = data_api._hm_minutes(x.get("end", ""))
            if s_m is not None and e_m is not None and e_m >= s_m:
                total_min += e_m - s_m  # 跨零点截尾段(23:59)不计虚大时长
        return ("🕒 今天:" + " | ".join(parts)
                + f"  (共 {len(segs)} 段 · 约 {total_min} 分钟)")

    def _majors_text(self):
        """「🎯 大项目」概览文本:各项目 n/len(·目标G);无大项目返回空。"""
        majors = data_api.get_majors(self.parent.data)
        if not majors:
            return ""
        parts = []
        for m in majors:
            done = sum(1 for it in m["items"] if it["done"])
            t = f"{m['name']} {done}/{len(m['items'])}"
            if m.get("goal"):
                t += f"(目标{m['goal']}" + ("🎉" if done >= m["goal"] else "") + ")"
            parts.append(t)
        return "🎯 大项目:" + " | ".join(parts)

    def _week_text(self):
        """本周完成行文案与颜色:有目标显示 n/M(达标绿+🎉),无目标只显示 n。"""
        wd = data_api.week_done(self.parent.data)
        goal = (self.parent.data["settings"] or {}).get("week_goal") or 0
        try:
            goal = int(goal)
        except (TypeError, ValueError):
            goal = 0
        if goal > 0:
            hit = wd >= goal
            remain = goal - wd
            txt = f"🎯 本周 {wd}/{goal} 项"
            if hit:
                txt += " 达成!🎉"
            elif remain <= max(1, goal // 5):  # 差距≤20% 时给临门提示
                txt += f"(还差 {remain} 项)"
            return (txt, T.GOOD if hit else T.TEXT)
        return f"🎯 本周完成 {wd} 项", T.TEXT

    def _set_week_goal(self):
        """设置/修改本周目标(项数);0=清除。脏值按 0 处理。"""
        cur = (self.parent.data["settings"] or {}).get("week_goal") or 0
        try:
            cur = int(cur)
        except (TypeError, ValueError):
            cur = 0
        v = simpledialog.askinteger(
            "本周目标", "本周完成目标(项数,0=不设目标):",
            initialvalue=max(cur, 0), minvalue=0, maxvalue=999, parent=self)
        if v is None:
            return
        self.parent.data["settings"]["week_goal"] = int(v)
        data_api.save_data(self.parent.data)
        txt, col = self._week_text()
        self._week_lbl.configure(text=txt, text_color=col)

    def _open_diary(self):
        """从统计页打开今日复盘对话框。"""
        DiaryDialog(self.parent)

    def _copy_week_review(self):
        """生成《本周复盘草稿》并复制到剪贴板。"""
        text = data_api.week_review_text(self.parent.data)
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo(
            "已复制", "本周复盘草稿已复制到剪贴板,可直接粘贴到笔记或发给研友。",
            parent=self)

    def _export_diary_csv(self):
        """导出全部复盘(CSV,日期升序,UTF-8 BOM)。"""
        path = filedialog.asksaveasfilename(
            title="导出复盘", defaultextension=".csv",
            initialfile=f"复盘_{dt.date.today().isoformat()}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["日期", "复盘内容"])
                diary = self.parent.data.get("diary", {})
                for date in sorted(diary):
                    w.writerow([date, diary[date]])
        except Exception as exc:  # 文件被占用/路径失效等
            messagebox.showerror("导出失败", f"写入 CSV 出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _export_study_csv(self):
        """导出全部日期的学习时长(分钟)为 CSV。"""
        path = filedialog.asksaveasfilename(
            title="导出学习时长", defaultextension=".csv",
            initialfile=f"学习时长_{dt.date.today().isoformat()}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["日期", "学习分钟"])
                for iso in sorted(self.parent.data.get("study_time", {})):
                    w.writerow([iso, data_api.get_study_seconds(
                        self.parent.data, iso) // 60])
        except Exception as exc:  # 文件被占用/路径失效等
            messagebox.showerror("导出失败", f"写入 CSV 出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _export_studylog_csv(self):
        """导出全部学习时间段(日期升序):日期/开始/结束/分类。"""
        path = filedialog.asksaveasfilename(
            title="导出学习时间线", defaultextension=".csv",
            initialfile=f"学习时间线_{dt.date.today().isoformat()}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        names = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["日期", "开始", "结束", "分类", "时长(分钟)"])
                for date in sorted(self.parent.data.get("study_log", {})):
                    for seg in data_api.get_study_log(self.parent.data, date):
                        s_m = data_api._hm_minutes(seg.get("start", ""))
                        e_m = data_api._hm_minutes(seg.get("end", ""))
                        mins = (max(0, e_m - s_m)
                                if s_m is not None and e_m is not None else "")
                        w.writerow([date, seg.get("start", ""),
                                    seg.get("end", ""),
                                    names.get(seg.get("key"), "未分项目"),
                                    mins])
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入 CSV 出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _health_report_text(self):
        """完整数据体检报告(纯文本,供导出)。"""
        data = self.parent.data
        today = dt.date.today().isoformat()
        lines = ["潼讯便签 · 数据体检报告",
                 f"生成时间:{dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ""]
        try:
            size_txt = f"{os.path.getsize(data_api.DATA_FILE) / 1024:.1f} KB"
        except OSError:
            size_txt = "未知"
        baks = self._list_backups()
        lines += ["【存储】",
                  f"数据文件:{data_api.DATA_FILE}({size_txt})",
                  f"自动备份:{len(baks)} 份" + (f",最近:{baks[-1]}" if baks else ""),
                  f"回收站:{len(data_api.get_trash(data))} 条",
                  f"复盘:{len(data.get('diary') or {})} 天",
                  f"学习日志:{len(data.get('study_log') or {})} 天",
                  f"学习:{sum(1 for v in (data.get('study_time') or {}).values() if v)} 天", ""]
        all_total = all_done = 0
        for day_tasks in data.get("days", {}).values():
            for tasks in day_tasks.values():
                all_total += len(tasks)
                all_done += sum(1 for t in tasks if t.get("done"))
        today_tasks = data.get("days", {}).get(today, {})
        t_total = sum(len(v) for v in today_tasks.values())
        t_done = sum(1 for v in today_tasks.values() for t in v if t.get("done"))
        try:
            streak = data_api.streak_days(data)
        except Exception:
            streak = 0
        lines += ["【任务】",
                  f"项目数:{len(data.get('sections', []))}",
                  f"今日任务:完成 {t_done} / 共 {t_total}",
                  f"全部任务:完成 {all_done} / 共 {all_total}"
                  f"(覆盖 {len(data.get('days', {}))} 天)",
                  f"连续全勤打卡:{streak} 天", ""]
        total_sec = data_api.total_study_seconds(data)
        today_sec = data_api.get_study_seconds(data, today)
        lines += ["【学习】",
                  f"今日学习:{today_sec // 60} 分钟",
                  f"累计学习:{total_sec // 3600} 小时 {total_sec % 3600 // 60} 分钟"
                  f"(有记录 {len(data.get('study_time', {}))} 天)", ""]
        lines += ["【测试计时】",
                  f"记录条数:{len(data.get('test_records', []))}", ""]
        lines += ["【起居】",
                  f"记录天数:{len(data.get('sleep_records', {}))} 天"]
        return "\n".join(lines)

    def _export_health_report(self):
        """导出数据体检报告为 TXT。"""
        path = filedialog.asksaveasfilename(
            title="导出数据体检报告", defaultextension=".txt",
            initialfile=f"数据体检报告_{dt.date.today().isoformat()}.txt",
            filetypes=[("文本文件", "*.txt")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write(self._health_report_text())
        except Exception as exc:  # 文件被占用/路径失效等
            messagebox.showerror("导出失败", f"写入报告出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _health_text(self):
        """数据体检文案:数据文件体积 / 备份数 / 回收站条数。"""
        try:
            size_kb = os.path.getsize(data_api.DATA_FILE) / 1024
            size_txt = f"{size_kb:.1f} KB"
        except OSError:
            size_txt = "未知"
        bdir = os.path.join(os.path.dirname(data_api.DATA_FILE), "backups")
        try:
            baks = len([f for f in os.listdir(bdir) if f.startswith("data_")])
        except OSError:
            baks = 0
        trash_n = len(data_api.get_trash(self.parent.data))
        diary_n = len(self.parent.data.get("diary") or {})
        seg_n = len(self.parent.data.get("study_log") or {})
        study_days = sum(1 for v in (self.parent.data.get("study_time") or {}).values()
                         if v)
        return (f"🩺 数据体检:数据文件 {size_txt} · 自动备份 {baks} 份 · "
                f"回收站 {trash_n} 条 · 复盘 {diary_n} 天 · 学习日志 {seg_n} 天"
                f" · 学习 {study_days} 天")

    def _refresh_health(self):
        self._health_lbl.configure(text=self._health_text())

    def _empty_trash(self):
        if not messagebox.askyesno("清空回收站",
                                   "确定清空回收站的所有记录吗?\n清空后无法再恢复。",
                                   parent=self):
            return
        data_api.get_trash(self.parent.data).clear()
        data_api.save_data(self.parent.data)
        if self._trash_btn is not None and self._trash_btn.winfo_exists():
            self._trash_btn.destroy()
            self._trash_btn = None
        self._refresh_health()

    def _list_backups(self):
        """backups/ 下的快照,旧→新排序。"""
        bdir = os.path.join(os.path.dirname(data_api.DATA_FILE), "backups")
        try:
            return sorted(f for f in os.listdir(bdir)
                          if f.startswith("data_") and f.endswith(".json"))
        except OSError:
            return []

    def _restore_backup(self):
        """一键回滚到最近一次自动备份(设置保留)。"""
        baks = self._list_backups()
        if not baks:
            messagebox.showinfo("提示", "还没有可用的备份", parent=self)
            return
        latest = baks[-1]
        if not messagebox.askyesno(
                "从备份恢复",
                f"将恢复到最近一次备份:\n{latest}\n\n"
                "备份之后新增/勾改的任务会被备份内容覆盖(设置保留),确定?",
                parent=self):
            return
        backup = data_api.load_data(os.path.join(
            os.path.dirname(data_api.DATA_FILE), "backups", latest))
        if not backup["sections"] or not isinstance(backup.get("days"), dict):
            messagebox.showerror("恢复失败", "备份文件内容无效,已保留本机数据", parent=self)
            return
        self.parent._before_data_restore()
        merged = {**backup, "settings": self.parent.data.get("settings") or {}}
        self.parent.data.clear()
        self.parent.data.update(merged)
        if hasattr(self.parent, 'day_plan'):
            self.parent.day_plan.data_store = self.parent.data
        data_api.save_data(self.parent.data)
        self.parent._last_date = None
        self.parent.render_cards()
        self.parent.refresh_bg()
        self.parent._update_countdown()
        self._refresh_health()
        messagebox.showinfo("恢复完成", f"已从 {latest} 恢复", parent=self)

    def _export_report(self):
        """把今天的数据渲染成一张战报 PNG。"""
        path = filedialog.asksaveasfilename(
            title="保存今日战报", defaultextension=".png",
            initialfile=f"潼讯便签_战报_{dt.date.today().isoformat()}.png",
            filetypes=[("PNG 图片", "*.png")], parent=self)
        if not path:
            return
        try:
            report_api.build_report_image(self.parent.data, path)
        except Exception as exc:
            messagebox.showerror("生成失败", f"渲染战报出错:\n{exc}", parent=self)
            return
        if messagebox.askyesno("战报已生成", f"已保存到:\n{path}\n\n现在打开所在文件夹吗?",
                               parent=self):
            os.startfile(os.path.dirname(path))

    def _export_week_report(self):
        """把最近 7 天的数据渲染成一张周报 PNG。"""
        path = filedialog.asksaveasfilename(
            title="保存每周战报", defaultextension=".png",
            initialfile=f"潼讯便签_周报_{dt.date.today().isoformat()}.png",
            filetypes=[("PNG 图片", "*.png")], parent=self)
        if not path:
            return
        try:
            report_api.build_week_report_image(self.parent.data, path)
        except Exception as exc:
            messagebox.showerror("生成失败", f"渲染周报出错:\n{exc}", parent=self)
            return
        if messagebox.askyesno("周报已生成", f"已保存到:\n{path}\n\n现在打开所在文件夹吗?",
                               parent=self):
            os.startfile(os.path.dirname(path))

    def _draw_heatmap(self):
        """近 15 周热力格:每列一周(周一→周日),颜色按当日完成数分 5 档。"""
        cv = self._heat_canvas
        cols = data_api.heatmap_days(self.parent.data, 15)
        pitch, cell = 18, 14
        for x, col in enumerate(cols):
            for y, entry in enumerate(col):
                iso, n = entry if entry else ("", 0)
                color = T.HEAT_COLORS[data_api.heatmap_level(n)]
                cv.create_rectangle(
                    2 + x * pitch, 2 + y * pitch,
                    2 + x * pitch + cell, 2 + y * pitch + cell,
                    fill=color, outline="", width=0, tags=("cell", iso))
        lx, ly = 2, 7 * pitch + 6
        cv.create_text(lx, ly, text="少", fill=T.SUBTLE, anchor="nw",
                       font=(T.FONT, 9))
        for i, c in enumerate(T.HEAT_COLORS):
            cv.create_rectangle(lx + 20 + i * 18, ly + 2, lx + 32 + i * 18, ly + 12,
                                fill=c, outline="", tags="legend")
        cv.create_text(lx + 20 + len(T.HEAT_COLORS) * 18 + 4, ly, text="多",
                       fill=T.SUBTLE, anchor="nw", font=(T.FONT, 9))


class TrashDialog(ctk.CTkToplevel):
    """回收站:最近删除的任务/日程,可恢复。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("回收站")
        self.geometry("620x520")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 620, 520)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🗑 回收站(最近 50 条,可恢复)",
                     font=(T.FONT, 15, "bold"), text_color=T.TEXT).pack(pady=12)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkButton(top, text="♻ 全部恢复", width=104, height=30,
                      corner_radius=8, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 11),
                      command=self._restore_all).pack(side="right")
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=14, pady=(10, 12))
        self._refresh()

        self.bind("<Escape>", lambda e: self.destroy())

    def _refresh(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        items = data_api.get_trash(self.parent.data)
        if not items:
            ctk.CTkLabel(self.list_frame, text="回收站是空的",
                         text_color=T.SUBTLE, font=(T.FONT, 12)).pack(pady=20)
            return
        sec_name = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        for i, rec in reversed(list(enumerate(items))):
            row = ctk.CTkFrame(self.list_frame, fg_color=T.HOVER_BG, corner_radius=8)
            row.pack(fill="x", pady=3)
            kind = "🔁 日程" if rec["kind"] == "schedule" else "任务"
            text = rec["item"].get("text", "")
            ctk.CTkLabel(row, text=f"{rec['date']}  {sec_name.get(rec['key'], '')}  {kind}  {text}",
                         anchor="w", text_color=T.TEXT,
                         font=(T.FONT, 12)).pack(side="left", padx=12, pady=8)
            ctk.CTkButton(row, text="恢复", width=56, height=26, corner_radius=6,
                          fg_color=T.GOOD, hover_color=T.GOOD_LIGHT, text_color="#FFFFFF",
                          font=(T.FONT, 11),
                          command=lambda i=i: self._restore(i)).pack(side="right", padx=8)

    def _restore_all(self):
        """全部恢复:逐条跳过所属项目已删除的记录,其余按原处放回。"""
        items = data_api.get_trash(self.parent.data)
        if not items:
            return
        if not messagebox.askyesno(
                "全部恢复", f"将恢复全部 {len(items)} 条记录,确定?",
                parent=self):
            return
        keys = {s["key"] for s in self.parent.data["sections"]}
        n = 0
        for i in range(len(items) - 1, -1, -1):  # 从尾往前恢复,索引稳定
            if items[i]["key"] in keys:
                data_api.restore_trash(self.parent.data, i)
                n += 1
        data_api.save_data(self.parent.data)
        self._refresh()
        self.parent.render_cards()
        messagebox.showinfo("全部恢复", f"已恢复 {n} 条记录", parent=self)

    def _restore(self, i):
        rec = data_api.get_trash(self.parent.data)[i]
        if not any(s["key"] == rec["key"] for s in self.parent.data["sections"]):
            messagebox.showinfo(
                "无法恢复", "该记录所属的项目已被删除,请先重建同名项目后再恢复。",
                parent=self)
            return
        data_api.restore_trash(self.parent.data, i)
        data_api.save_data(self.parent.data)
        self._refresh()
        self.parent.render_cards()


class PomodoroDialog(ctk.CTkToplevel):
    """番茄专注:25 分钟倒计时,结束自动记录一次「🍅 专注 25 分钟」到今天。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.minutes = 25
        self.left = self.minutes * 60
        self.running = False
        self._deadline = None  # 墙钟截止点:按真实时间计时,事件循环繁忙不变慢
        self.title("番茄专注")
        self.geometry("360x404")
        self.resizable(False, False)
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        self.attributes("-topmost", True)
        make_modal(self, parent)

        center_on(self, parent, 360, 360)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🍅 番茄专注", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=13)

        self.time_lbl = ctk.CTkLabel(self, text="25:00", font=(T.FONT, 52, "bold"),
                                     text_color=T.TEXT)
        self.time_lbl.pack(pady=(16, 6))

        self.btn = ctk.CTkButton(self, text="开始", width=130, height=42, corner_radius=10,
                                 fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                                 font=(T.FONT, 13, "bold"),
                                 command=self._toggle)
        self.btn.pack(pady=4)
        ctk.CTkButton(self, text="重置", width=90, height=30, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 11), command=self._reset).pack(pady=(6, 0))

        # 时长选择(未开始时可改;开始后锁定)
        self.dur_menu = ctk.CTkOptionMenu(
            self, values=["15", "25", "45", "60"], height=30, corner_radius=8,
            fg_color=T.PANEL2, button_color=T.PANEL2, button_hover_color=T.BTN_HOVER,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT,
            dropdown_text_color=T.TEXT, font=(T.FONT, 11),
            command=self._set_minutes)
        self.dur_menu.set(str(self.minutes))
        self.dur_menu.pack(pady=(6, 0))

        self.msg = ctk.CTkLabel(self, text="结束后自动记录一次「🍅 专注 25 分钟」\n到今天的项目里",
                                text_color=T.SUBTLE, font=(T.FONT, 11),
                                justify="center")
        self.msg.pack(pady=8)

        # 归属项目选择:默认记到第一个项目,可选任意项目
        self.key_menu = ctk.CTkOptionMenu(
            self, values=["(第一个项目)"] + [s["name"]
                                             for s in self.parent.data["sections"]],
            height=34, corner_radius=8, fg_color=T.PANEL2,
            button_color=T.ACCENT, button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT,
            dropdown_text_color=T.TEXT, font=(T.FONT, 12))
        self.key_menu.set("(第一个项目)")
        self.key_menu.pack(fill="x", padx=30, pady=(2, 6))

        self.bind("<Escape>", lambda e: self.destroy())
        self._tick()

    def _paint(self):
        mm, ss = divmod(max(self.left, 0), 60)
        self.time_lbl.configure(text=f"{mm:02d}:{ss:02d}")

    def _set_minutes(self, v):
        """改时长(仅未开始时生效;运行中改了会被弹回当前值)。"""
        if self.running:
            self.dur_menu.set(str(self.minutes))
            return
        self.minutes = int(v)
        self.left = self.minutes * 60
        self._paint()

    def _toggle(self):
        self.running = not self.running
        if self.running:
            self._deadline = time.time() + self.left
        elif self._deadline is not None:  # 暂停:按墙钟结清剩余,只保留未超时部分
            self.left = max(0, int(round(self._deadline - time.time())))
            self._deadline = None
        self.btn.configure(
            text="暂停" if self.running
            else ("继续" if self.left < self.minutes * 60 else "开始"))

    def _reset(self):
        self.running = False
        self._deadline = None
        self.left = self.minutes * 60
        self.btn.configure(text="开始")
        self.msg.configure(text="已重置")
        self._paint()

    def _tick(self):
        if not self.winfo_exists():
            return
        if self.running and self._deadline is not None:
            self.left = max(0, int(round(self._deadline - time.time())))
            if self.left <= 0:
                self.running = False
                self._deadline = None
                self.left = self.minutes * 60
                self.btn.configure(text="开始")
                self._log_focus()
            self._paint()
        self.after(1000, self._tick)

    def _log_focus(self):
        today = dt.date.today().isoformat()
        secs = (self.parent.data["sections"] or [{}])
        sec = secs[0]
        choice = self.key_menu.get()
        if choice and choice != "(第一个项目)":
            # 所选项目可能在专注期间被改名/删除:找不到就落回第一个
            sec = next((s for s in secs if s.get("name") == choice), sec)
        key = sec.get("key")
        if not key:
            self.msg.configure(text="没有可用项目")
            return
        data_api.add_task(self.parent.data, today, key,
                          f"🍅 专注 {self.minutes} 分钟")
        tasks = data_api.get_day(self.parent.data, today).get(key) or []
        data_api.toggle_task(self.parent.data, today, key, len(tasks) - 1, data_api.now_hm())
        data_api.save_data(self.parent.data)
        self.msg.configure(text="🍅 已记录到今天(" + today + ")")
        self.parent.render_cards()
        try:
            sound_api.play_done(self.parent.data)  # 与完成任务的提示音一致
        except Exception:
            pass
        # 悬浮窗若开着,同步刷新任务列表(与顶栏口径一致)
        if getattr(self.parent, "float_window", None) is not None \
                and self.parent.float_window.winfo_exists():
            self.parent.float_window.refresh()


class CloudDialog(ctk.CTkToplevel):
    """☁ 同步入口:打开统一的云备份中心(OneDrive + Google Drive 双通道)。

    1.x 的 WebDAV/自建服务器通道已在 2.0 移除,云传输只走两条通道;
    两套界面(经典/2.0)的同步入口都汇到这里,数据与操作完全一致。"""

    def __init__(self, parent):
        from ui.components.dialogs.cloud_dialog import CloudBackupDialog
        self._win = CloudBackupDialog(parent, data_store=parent.data,
                                      on_imported=self._on_imported)

    def _on_imported(self):
        """云恢复/导入后刷新经典界面(与旧 do_download 的收尾一致)。"""
        p = self._win.master
        p.data.clear()
        p.data.update(data_api.load_data())
        p._last_date = None
        p.render_cards()
        try:
            p._update_countdown()
        except Exception:
            pass
        try:
            p.refresh_bg()
        except Exception:
            pass


class StudyGoalDialog(ctk.CTkToplevel):
    """每日学习目标(分钟):留空清除;result=分钟数(0=清除),取消=None。"""

    def __init__(self, parent, cur_minutes=None):
        super().__init__(parent)
        self.result = None
        self.title("每日学习目标")
        self.geometry("360x240")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 360, 240)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🎯 每日学习目标", font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=26, pady=14)

        ctk.CTkLabel(content, text="每日目标(分钟,留空清除,如 120):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                  fg_color=T.FIELD, border_color=T.ACCENT,
                                  border_width=2, justify="center",
                                  font=(T.FONT, 14))
        self.entry.pack(fill="x", pady=(4, 6))
        if cur_minutes:
            self.entry.insert(0, str(int(cur_minutes)))
        self.entry.focus_set()

        self.err_label = ctk.CTkLabel(content, text="达成后顶栏与统计页会显示 ✅",
                                      text_color=T.SUBTLE, font=(T.FONT, 11))
        self.err_label.pack(anchor="w")

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btns, text="取消", width=96, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._cancel).pack(side="right")
        ctk.CTkButton(btns, text="保存", width=110, height=36, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"), command=self._ok).pack(
            side="right", padx=(0, 8))

        self.entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

    def _ok(self):
        s = self.entry.get().strip()
        if not s:
            self.result = 0  # 清除
        elif s.isdigit() and int(s) > 0:
            self.result = int(s)
        else:
            self.err_label.configure(text="请输入正整数分钟数,如 120",
                                     text_color=T.DANGER)
            return
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result


class ActivityDialog(ctk.CTkToplevel):
    """学习活动小窗(非模态):计数器运行中随时写"在干什么",
    停止后可补写"去干什么了";🏁 结束项目把"在干什么"以完成态落进
    当天卡片(带起止时间),"去干什么了"按约定不保存。
    X 掉只收起小窗,两框草稿暂存主窗,下次开始计时时回填。
    不用 transient/grab:主窗隐藏(悬浮窗+托盘计时)时它也要能用。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("学习活动")
        self.geometry("400x300")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        # 初始位置:主窗右上角下方,贴近计时器按钮又不遮卡片流
        try:
            x = parent.winfo_rootx() + max(60, parent.winfo_width() - 440)
            y = parent.winfo_rooty() + 108
            self.geometry(f"+{x}+{y}")
        except Exception:
            pass

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0,
                              height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🏁 学习活动", font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=24, pady=8)

        # 本段实时计时(每秒由 _study_tick 刷新)
        self.seg_lbl = ctk.CTkLabel(content, text="本段未计时",
                                    font=(T.FONT, 13, "bold"),
                                    text_color=T.GOOD)
        self.seg_lbl.pack(anchor="w")
        # 今日累计学习时长(与顶栏同口径)
        self.total_lbl = ctk.CTkLabel(content, text="",
                                      font=(T.FONT, 11),
                                      text_color=T.SUBTLE)
        self.total_lbl.pack(anchor="w", pady=(0, 4))
        # 今日截止任务提示(有 due 未完成时显示)
        self.due_lbl = ctk.CTkLabel(content, text="",
                                    font=(T.FONT, 11),
                                    text_color=T.DANGER)
        self.due_lbl.pack(anchor="w", pady=(0, 4))

        ctk.CTkLabel(content, text="在干什么(结束后记入卡片):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.doing_entry = ctk.CTkEntry(
            content, height=36, corner_radius=8, fg_color=T.FIELD,
            border_color=T.ACCENT, border_width=2, font=(T.FONT, 13),
            placeholder_text="自己正在做什么…")
        self.doing_entry.pack(fill="x", pady=(4, 10))
        self.doing_entry.insert(0, parent._activity_doing or "")
        self.doing_entry.focus_set()

        ctk.CTkLabel(content, text="去干什么了(不会保存):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.away_entry = ctk.CTkEntry(
            content, height=36, corner_radius=8, fg_color=T.FIELD,
            border_color=T.ACCENT, border_width=2, font=(T.FONT, 13),
            placeholder_text="暂停期间去干什么了…")
        self.away_entry.pack(fill="x", pady=(4, 6))
        self.away_entry.insert(0, parent._activity_away or "")

        ctk.CTkButton(content, text="🏁 结束项目", width=150, height=38,
                      corner_radius=8, fg_color=T.ACCENT,
                      hover_color=T.ACCENT_LIGHT, font=(T.FONT, 13, "bold"),
                      command=parent._finish_activity).pack(pady=(4, 0))

        self.sync_state(parent._study_running)
        self.protocol("WM_DELETE_WINDOW", self._stash)

    def sync_state(self, running):
        """运行中"去干什么了"不可写(还没去);停止后开放。"""
        try:
            self.away_entry.configure(
                state="normal" if not running else "disabled")
        except Exception:
            pass
        self.update_seg()

    def update_seg(self):
        """刷新本段实时计时与今日累计(_study_tick 每秒调用;销毁后静默退出)。"""
        if not self.winfo_exists():
            return
        st = self.parent._seg_start
        if st is None:
            self.seg_lbl.configure(text="本段未计时")
        else:
            s = max(0, int(time.time() - st))
            key = self.parent._seg_key
            sec_name = next((x["name"] for x in self.parent.data["sections"]
                             if x["key"] == key), "未分项目")
            self.seg_lbl.configure(
                text=f"本段已计时 {s // 60:02d}:{s % 60:02d} · {sec_name}")
        try:
            today = dt.date.today().isoformat()
            total = data_api.get_study_seconds(self.parent.data, today)
            self.total_lbl.configure(
                text=f"今日累计 {data_api.format_hms(total)}")
        except Exception:
            pass
        try:  # 今日截止任务提示(有 due 且未完成)
            n_due = 0
            for tasks in (self.parent.data.get("days", {}).get(today)
                          or {}).values():
                for t in tasks or []:
                    if (isinstance(t, dict) and not t.get("done")
                            and t.get("due")):
                        n_due += 1
            if n_due:
                self.due_lbl.configure(
                    text=f"⏰ 今日还有 {n_due} 项截止任务未完成")
            else:
                self.due_lbl.configure(text="")
        except Exception:
            pass

    def get_doing(self):
        return self.doing_entry.get()

    def _stash(self):
        """X 掉=收起小窗,两框内容暂存主窗(下次开始计时自动回填)。"""
        try:
            self.parent._activity_doing = self.doing_entry.get()
            self.parent._activity_away = self.away_entry.get()
        except Exception:
            pass
        self.parent.activity_dlg = None
        self.destroy()


class RoutineDialog(ctk.CTkToplevel):
    """每日例行模板编辑:每行一条「任务文本 @分类」(@分类可省略=第一个分类)。

    模板存 settings.daily_routine=[{text,key}](本机设置,不进云同步);
    每天打开"今天"/启动/跨零点时由 ensure_daily_routine 幂等补进当天。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("每日例行模板")
        self.geometry("460x420")
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0,
                              height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="⚙ 每日例行模板", font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=24, pady=10)
        ctk.CTkLabel(content,
                     text="每行一条,格式「任务文本 @分类」;@分类可省略(默认第一个分类)。\n"
                          "每天打开\"今天\"时自动补进当天,已有的不重复加。",
                     text_color=T.SUBTLE, font=(T.FONT, 11),
                     justify="left").pack(anchor="w")
        self.box = ctk.CTkTextbox(content, font=(T.FONT, 13))
        self.box.pack(fill="both", expand=True, pady=(6, 8))
        secs = {s["key"]: s["name"] for s in self.parent.data["sections"]}
        lines = []
        for it in (self.parent.data.get("settings") or {}).get(
                "daily_routine") or []:
            if isinstance(it, dict) and it.get("text"):
                name = secs.get(it.get("key"), "")
                lines.append(it["text"] + (f" @{name}" if name else ""))
        if lines:
            self.box.insert("1.0", "\n".join(lines))

        ctk.CTkButton(content, text="💾 保存模板", height=38, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      text_color="#FFFFFF", font=(T.FONT, 13, "bold"),
                      command=self._save).pack(fill="x")
        self.bind("<Escape>", lambda e: self.destroy())

    def _parse_lines(self):
        """把文本框各行解析回 [{text,key}];解析走 core 共享(夜班2 dev33)。"""
        return data_api.parse_routine_lines(
            self.box.get("1.0", "end").splitlines(),
            self.parent.data.get("sections") or [])

    def _save(self):
        self.parent.data.setdefault("settings", {})[
            "daily_routine"] = self._parse_lines()
        data_api.save_data(self.parent.data)
        self.destroy()


class ManualStudyDialog(ctk.CTkToplevel):
    """手动补记/减去今日学习时长:宽容解析时长输入,可选归属项目。

    mode="add"(补记,默认) / "reduce"(减去,手动计错后的补救,减到 0 为止)。
    result = (秒数, 项目key 或 None);取消返回 None。"""

    def __init__(self, parent, mode="add"):
        super().__init__(parent)
        self.parent = parent
        self.mode = mode
        is_add = mode == "add"
        self.result = None
        self.title("手动增加学习时长" if is_add else "减少今日学习时长")
        self.geometry("400x330")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 400, 330)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header,
                     text="⏱ 手动增加学习时长" if is_add else "⏱ 减少今日学习时长",
                     font=(T.FONT, 14, "bold"),
                     text_color=T.TEXT).pack(pady=12)

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=26, pady=12)

        ctk.CTkLabel(content,
                     text="增加时长(如 1:30 / 90 / 1小时30分 / 1.5小时):" if is_add
                     else "减少时长(如 1:30 / 90 / 1小时30分,减到 0 为止):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.dur_entry = ctk.CTkEntry(content, height=36, corner_radius=8,
                                      fg_color=T.FIELD, border_color=T.ACCENT,
                                      border_width=2, justify="center",
                                      font=(T.FONT, 14))
        self.dur_entry.pack(fill="x", pady=(4, 10))
        self.dur_entry.focus_set()

        ctk.CTkLabel(content,
                     text="归属项目(可选,会计入该项目卡片右上角):" if is_add
                     else "归属项目(可选,会从该项目分摊中同步扣减):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        names = ["未分项目"] + [s["name"] for s in self.parent.data["sections"]]
        self.key_menu = ctk.CTkOptionMenu(
            content, values=names, height=36, corner_radius=8,
            fg_color=T.PANEL2, button_color=T.ACCENT,
            button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT,
            dropdown_text_color=T.TEXT, font=(T.FONT, 12))
        self.key_menu.set("未分项目")
        self.key_menu.pack(fill="x", pady=(4, 2))

        self.err_label = ctk.CTkLabel(content, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w")

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(btns, text="取消", width=96, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 12), command=self._cancel).pack(side="right")
        ctk.CTkButton(btns, text="添加" if is_add else "减去",
                      width=110, height=36, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"), command=self._ok).pack(
            side="right", padx=(0, 8))

        self.dur_entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())

    @staticmethod
    def parse_duration(s):
        """宽容解析时长 → 秒;非法返回 None。

        支持 1:30(时分) / 90(裸数字=分钟) / 90分钟 / 1小时30分 / 1.5小时 / 45m。"""
        s = (s or "").strip().replace("：", ":")
        if not s:
            return None
        if ":" in s:  # H:MM 或 H:MM:SS
            parts = s.split(":")
            if len(parts) not in (2, 3) or not all(p.isascii() and p.isdigit() for p in parts):
                return None
            parts = [int(p) for p in parts]
            while len(parts) < 3:  # "1:30" → 1小时30分0秒
                parts.append(0)
            h, m, sec = parts
            if m > 59 or sec > 59:
                return None
            total = h * 3600 + m * 60 + sec
            return total if total > 0 else None
        m = re.match(r"^(?:(\d+(?:\.\d+)?)\s*(?:小时|h|时)\s*)?"
                     r"(?:(\d+)\s*(?:分钟|m|分)\s*)?$", s)
        if m and (m.group(1) or m.group(2)):
            hours = float(m.group(1)) if m.group(1) else 0.0
            mins = int(m.group(2)) if m.group(2) else 0
            return int(hours * 3600 + mins * 60) or None
        if s.isdigit():  # 裸数字:按分钟
            return int(s) * 60 or None
        return None

    def _ok(self):
        secs = self.parse_duration(self.dur_entry.get())
        if secs is None:
            self.err_label.configure(text="格式看不懂,试试 1:30 或 90分钟")
            return
        if secs < 60:
            self.err_label.configure(
                text="至少增加 1 分钟" if self.mode == "add" else "至少减少 1 分钟")
            return
        key = None
        name = self.key_menu.get()
        if name != "未分项目":
            for sec in self.parent.data["sections"]:
                if sec["name"] == name:
                    key = sec["key"]
                    break
        self.result = (secs, key)
        self.destroy()

    def _cancel(self):
        self.result = None
        self.destroy()

    def get_result(self):
        self.wait_window()
        return self.result


class SleepDialog(ctk.CTkToplevel):
    """起居记录:手动输入每天起床/睡觉时间,按日期留存,可翻看最近记录。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.date = dt.date.today()
        self.title("起居记录")
        self.geometry("420x640")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 420, 640)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🛏 起居记录", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=13)

        # 日期导航
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", padx=20, pady=(12, 0))
        ctk.CTkButton(nav, text="‹", width=36, height=32, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      command=lambda: self._shift(-1)).pack(side="left")
        self.date_lbl = ctk.CTkLabel(nav, text="", font=(T.FONT, 14, "bold"),
                                     text_color=T.TEXT, width=170)
        self.date_lbl.pack(side="left", padx=8)
        ctk.CTkButton(nav, text="›", width=36, height=32, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      command=lambda: self._shift(1)).pack(side="left")
        ctk.CTkButton(nav, text="今天", width=64, height=32, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      text_color="#FFFFFF", font=(T.FONT, 12, "bold"),
                      command=self._today).pack(side="left", padx=(8, 0))

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(body, text="起床时间(留空清除,如 7:30 / 7点30):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        wrow = ctk.CTkFrame(body, fg_color="transparent")
        wrow.pack(fill="x", pady=(4, 8))
        self.wake_entry = ctk.CTkEntry(wrow, height=36, corner_radius=8,
                                       fg_color=T.FIELD, border_color=T.ACCENT,
                                       border_width=2, justify="center",
                                       font=(T.FONT, 14))
        self.wake_entry.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(wrow, text="此刻", width=64, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 11),
                      command=lambda: self._set_now(self.wake_entry)
                      ).pack(side="left", padx=(6, 0))

        ctk.CTkLabel(body, text="睡觉时间(留空清除,如 23:00 / 23点50):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        srow = ctk.CTkFrame(body, fg_color="transparent")
        srow.pack(fill="x", pady=(4, 8))
        self.sleep_entry = ctk.CTkEntry(srow, height=36, corner_radius=8,
                                        fg_color=T.FIELD, border_color=T.ACCENT,
                                        border_width=2, justify="center",
                                        font=(T.FONT, 14))
        self.sleep_entry.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(srow, text="此刻", width=64, height=36, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 11),
                      command=lambda: self._set_now(self.sleep_entry)
                      ).pack(side="left", padx=(6, 0))

        ctk.CTkLabel(body, text="学习时长(分钟,留空清除,可修正过往日期):",
                     text_color=T.SUBTLE, font=(T.FONT, 11)).pack(anchor="w")
        self.study_entry = ctk.CTkEntry(body, height=36, corner_radius=8,
                                        fg_color=T.FIELD, border_color=T.ACCENT,
                                        border_width=2, justify="center",
                                        font=(T.FONT, 14))
        self.study_entry.pack(fill="x", pady=(4, 2))

        self.err_label = ctk.CTkLabel(body, text="", text_color=T.DANGER,
                                      font=(T.FONT, 11))
        self.err_label.pack(anchor="w")

        ctk.CTkButton(body, text="💾 保存", height=40, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 13, "bold"),
                      command=self._save).pack(fill="x", pady=(8, 0))

        self._avg_lbl = ctk.CTkLabel(self, text="", text_color=T.SUBTLE,
                                     font=(T.FONT, 11))
        self._avg_lbl.pack(fill="x", padx=20, pady=(2, 0))
        ctk.CTkLabel(self, text="─ 最近记录 ─", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(pady=(8, 2))
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                                 height=200)
        self.list_frame.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        self.bind("<Escape>", lambda e: self.destroy())
        self._load_date()

    def _set_now(self, entry):
        """把输入框回填为当前时间(HH:MM)。"""
        entry.delete(0, "end")
        entry.insert(0, data_api.now_hm())

    def _shift(self, days):
        self.date += dt.timedelta(days=days)
        self._load_date()

    def _today(self):
        self.date = dt.date.today()
        self._load_date()

    def _load_date(self):
        """载入所选日期:刷新标题并把已有记录填回输入框。"""
        self.date_lbl.configure(text=self.date.isoformat()
                                + ("(今天)" if self.date == dt.date.today() else ""))
        rec = data_api.get_sleep_record(self.parent.data, self.date.isoformat())
        self.wake_entry.delete(0, "end")
        self.sleep_entry.delete(0, "end")
        if rec.get("wake"):
            self.wake_entry.insert(0, rec["wake"])
        if rec.get("sleep"):
            self.sleep_entry.insert(0, rec["sleep"])
        self.study_entry.delete(0, "end")
        study_v = data_api.get_study_seconds(self.parent.data,
                                             self.date.isoformat())
        if study_v:
            self.study_entry.insert(0, str(study_v // 60))
        self.err_label.configure(text="")
        self._render_recent()

    def _save(self):
        raw_wake = self.wake_entry.get().strip()
        raw_sleep = self.sleep_entry.get().strip()
        wake = DoneTimeDialog.parse(raw_wake) if raw_wake else None
        sleep = DoneTimeDialog.parse(raw_sleep) if raw_sleep else None
        if raw_wake and wake is None:
            self.err_label.configure(text="起床时间格式应为 HH:MM,如 7:30")
            return
        if raw_sleep and sleep is None:
            self.err_label.configure(text="睡觉时间格式应为 HH:MM,如 23:00")
            return
        raw_study = self.study_entry.get().strip()
        if raw_study:
            if not raw_study.isdigit():
                self.err_label.configure(text="学习时长应为分钟数,如 90")
                return
            data_api.set_study_seconds(self.parent.data, self.date.isoformat(),
                                       int(raw_study) * 60)
        else:
            data_api.set_study_seconds(self.parent.data, self.date.isoformat(),
                                       None)
        data_api.set_sleep_record(self.parent.data, self.date.isoformat(), wake, sleep)
        data_api.save_data(self.parent.data)
        self._load_date()
        # 学习时长可能被本弹窗修正:同步顶栏计时显示与悬浮窗速览
        if hasattr(self.parent, "_study_paint"):
            self.parent._study_paint()
        if hasattr(self.parent, "float_window") and self.parent.float_window \
                is not None and self.parent.float_window.winfo_exists():
            self.parent.float_window.refresh()
        self.err_label.configure(text="✓ 已保存", text_color=T.GOOD)

    def _render_recent(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        recs = self.parent.data.get("sleep_records") or {}

        def _mins(v):
            """宽松解析 "H:MM" → 分钟;非法返回 None。"""
            try:
                p2 = v.split(":")
                if len(p2) == 2 and all(x.isdigit() for x in p2):
                    return int(p2[0]) * 60 + int(p2[1])
            except (ValueError, AttributeError):
                pass
            return None

        wakes = [_mins(r.get("wake")) for r in recs.values()]
        sleeps = [_mins(r.get("sleep")) for r in recs.values()]
        wakes = [x for x in wakes if x is not None]
        sleeps = [x for x in sleeps if x is not None]
        stat_txt = ""
        if wakes:
            aw = sum(wakes) // len(wakes)
            stat_txt += f"  ·  平均起床 {aw // 60}:{aw % 60:02d}"
        if sleeps:
            adj = [x + 1440 if x < 720 else x for x in sleeps]  # 凌晨入睡按次日算
            a = sum(adj) // len(adj)
            a %= 1440
            stat_txt += f"  ·  平均入睡 {a // 60}:{a % 60:02d}"
        self._avg_lbl.configure(text=("📊" + stat_txt) if stat_txt else "")

        dates = sorted(recs, reverse=True)[:7]
        if not dates:
            ctk.CTkLabel(self.list_frame, text="还没有记录", text_color=T.SUBTLE,
                         font=(T.FONT, 11)).pack(pady=10)
            return
        for d in dates:
            rec = recs[d]
            study_m = data_api.get_study_seconds(self.parent.data, d) // 60
            study_txt = f"    📖 {study_m}分" if study_m else ""
            sleep_txt = ""
            w, s = rec.get("wake"), rec.get("sleep")

            def _hm_min(v):
                """宽容解析 "H:MM"/"HH:MM" → 分钟;异常数据返回 None。"""
                try:
                    parts = v.split(":")
                    if len(parts) == 2 and all(x.isdigit() for x in parts):
                        return int(parts[0]) * 60 + int(parts[1])
                except (ValueError, AttributeError):
                    pass
                return None

            wm, sm = _hm_min(w), _hm_min(s)
            if wm is not None and sm is not None:
                dur = (1440 - sm) + wm if wm <= sm else wm - sm
                sleep_txt = f"    😴 {dur // 60}小时{dur % 60:02d}分"
            ctk.CTkLabel(
                self.list_frame,
                text=f"● {d[5:]}   起床 {w or '—'}    "
                     f"睡觉 {s or '—'}{sleep_txt}{study_txt}",
                text_color=T.TEXT, font=(T.FONT, 12), anchor="w"
            ).pack(fill="x", pady=2)


class TestTimerDialog(ctk.CTkToplevel):
    """测试计时:秒表式正计时,开始/暂停/清零/记录;记录按日期留存,可改备注。

    关闭对话框即停止计时(已保存的记录不受影响)。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.elapsed = 0.0   # 累计秒(浮点,显示取整)
        self.running = False
        self._last = None    # 本段计时起点时间戳
        self._job = None
        self.title("测试计时")
        self.geometry("440x600")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        self.attributes("-topmost", True)
        make_modal(self, parent)

        center_on(self, parent, 440, 600)

        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=52)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="⏱ 测试计时", font=(T.FONT, 15, "bold"),
                     text_color=T.TEXT).pack(pady=13)

        self.time_lbl = ctk.CTkLabel(self, text="0:00:00", font=(T.FONT, 52, "bold"),
                                     text_color=T.TEXT)
        self.time_lbl.pack(pady=(18, 4))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=6)
        self.btn = ctk.CTkButton(btns, text="▶ 开始", width=96, height=40, corner_radius=10,
                                 fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                                 text_color="#FFFFFF", font=(T.FONT, 13, "bold"),
                                 command=self._toggle)
        self.btn.pack(side="left", padx=5)
        ctk.CTkButton(btns, text="清零", width=84, height=40, corner_radius=10,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 13), command=self._reset).pack(side="left", padx=5)
        ctk.CTkButton(btns, text="📌 记录", width=96, height=40, corner_radius=10,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
                      font=(T.FONT, 13, "bold"), command=self._record).pack(side="left", padx=5)

        self.hint = ctk.CTkLabel(self, text="记录会保存时长与时刻,可后续修改备注",
                                 text_color=T.SUBTLE, font=(T.FONT, 11))
        self.hint.pack(pady=(2, 6))

        list_head = ctk.CTkFrame(self, fg_color="transparent")
        list_head.pack(fill="x", padx=18, pady=(2, 4))
        ctk.CTkLabel(list_head, text="─ 记录(最近 30 条) ─", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(side="left")
        ctk.CTkButton(list_head, text="📤 导出 CSV", width=96, height=26,
                      corner_radius=8, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 11),
                      command=self._export_csv).pack(side="right")
        self.list_frame = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                                 height=300)
        self.list_frame.pack(fill="both", expand=True, padx=18, pady=(0, 12))

        self.bind("<Escape>", lambda e: self.destroy())
        self._render_records()
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    def destroy(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self.running = False
        super().destroy()

    def _paint(self):
        self.time_lbl.configure(text=data_api.format_hms(self.elapsed))

    def _toggle(self):
        if self.running:
            self._sync_clock()
            self.running = False
            if self._job is not None:
                try:
                    self.after_cancel(self._job)
                except Exception:
                    pass
                self._job = None
            self.btn.configure(text="▶ 继续")
        else:
            self.running = True
            self._last = time.monotonic()
            self.btn.configure(text="⏸ 暂停")
            self._tick()

    def _tick(self):
        if not self.running or not self.winfo_exists():
            return
        self._sync_clock()
        self._job = self.after(1000, self._tick)

    def _sync_clock(self):
        if not self.running or self._last is None:
            return
        now = time.monotonic()
        self.elapsed += max(0, now - self._last)
        self._last = now
        self._paint()

    def _reset(self):
        self.running = False
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self.elapsed = 0.0
        self.btn.configure(text="▶ 开始")
        self.hint.configure(text="已清零", text_color=T.SUBTLE)
        self._paint()

    def _record(self):
        self._sync_clock()
        if self.elapsed < 1:
            self.hint.configure(text="计时不足 1 秒,先按「▶ 开始」", text_color=T.DANGER)
            return
        rec = data_api.add_test_record(self.parent.data, dt.date.today().isoformat(),
                                       data_api.format_hms(self.elapsed))
        data_api.save_data(self.parent.data)
        self.hint.configure(text=f"✓ 已记录 {rec['elapsed']}(本次计时继续/清零均可)",
                            text_color=T.GOOD)
        self._render_records()

    def _export_csv(self):
        """把全部测试计时记录导出为 CSV(UTF-8 BOM,Excel 可直接打开)。"""
        recs = data_api.get_test_records(self.parent.data)
        if not recs:
            self.hint.configure(text="还没有可导出的记录", text_color=T.DANGER)
            return
        path = filedialog.asksaveasfilename(
            title="导出测试计时记录", defaultextension=".csv",
            initialfile=f"测试计时记录_{dt.date.today().isoformat()}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["日期", "时刻", "时长", "备注"])
                for rec in recs:
                    w.writerow([rec.get("date", ""), rec.get("at", ""),
                                rec.get("elapsed", ""), rec.get("note", "")])
        except Exception as exc:  # 文件被占用/只读/路径失效等,提示而非裸崩
            self.hint.configure(text=f"✗ 导出失败:{exc}", text_color=T.DANGER)
            return
        self.hint.configure(text=f"✓ 已导出 {len(recs)} 条到 "
                                 f"{os.path.basename(path)}", text_color=T.GOOD)

    def _render_records(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        recs = data_api.get_test_records(self.parent.data)
        if not recs:
            ctk.CTkLabel(self.list_frame, text="还没有记录", text_color=T.SUBTLE,
                         font=(T.FONT, 11)).pack(pady=10)
            return
        for idx in range(len(recs) - 1, max(-1, len(recs) - 31), -1):
            rec = recs[idx]
            row = ctk.CTkFrame(self.list_frame, fg_color=T.HOVER_BG, corner_radius=8)
            row.pack(fill="x", pady=2)
            head = f"● {rec['date'][5:]} {rec['at']}  ⏱ {rec['elapsed']}"
            ctk.CTkLabel(row, text=head, text_color=T.TEXT, font=(T.FONT, 12, "bold"),
                         anchor="w").pack(anchor="w", padx=10, pady=(4, 0))
            ctk.CTkLabel(row, text=rec.get("note") or "(无备注,点 📝 添加)",
                         text_color=T.SUBTLE, font=(T.FONT, 11), anchor="w").pack(
                anchor="w", padx=10, pady=(0, 4))
            ctk.CTkButton(row, text="📝", width=34, height=28, corner_radius=8,
                          fg_color="transparent", text_color=T.TEXT,
                          hover_color=T.BTN_HOVER,
                          command=lambda i=idx: self._edit_note(i)
                          ).pack(side="right", padx=6)
            ctk.CTkButton(row, text="✕", width=34, height=28, corner_radius=8,
                          fg_color="transparent", text_color=T.SUBTLE,
                          hover_color=T.BTN_HOVER,
                          command=lambda i=idx: self._remove(i)
                          ).pack(side="right")

    def _edit_note(self, idx):
        recs = data_api.get_test_records(self.parent.data)
        if not (0 <= idx < len(recs)):
            return
        dlg = NoteDialog(self, recs[idx].get("note") or "")
        res = dlg.get_result()
        if res is None:  # 取消不改动
            return
        data_api.set_test_record_note(self.parent.data, idx, res)
        data_api.save_data(self.parent.data)
        self._render_records()

    def _remove(self, idx):
        if not messagebox.askyesno("删除记录", "确定删除这条测试记录吗?", parent=self):
            return
        data_api.remove_test_record(self.parent.data, idx)
        data_api.save_data(self.parent.data)
        self._render_records()


class DiaryDialog(ctk.CTkToplevel):
    """复盘日记:‹›切换日期查看/编辑历史,写入 data.diary;留空保存=清除。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.date = dt.date.today()
        self.title("📝 复盘日记")
        self.geometry("420x400")
        self.configure(fg_color=T.BG)
        ctk.CTkLabel(
            self, text="📝 复盘日记(今天做得怎样?明天改一点)",
            font=(T.FONT, 13, "bold"), text_color=T.TEXT
        ).pack(pady=(12, 4))
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", padx=16, pady=(0, 4))
        ctk.CTkButton(
            nav, text="‹", width=30, height=28,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
            font=(T.FONT, 12, "bold"), command=lambda: self._shift(-1)
        ).pack(side="left")
        self.date_lbl = ctk.CTkLabel(
            nav, text="", font=(T.FONT, 12, "bold"), text_color=T.TEXT)
        self.date_lbl.pack(side="left", expand=True)
        ctk.CTkButton(
            nav, text="›", width=30, height=28,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
            font=(T.FONT, 12, "bold"), command=lambda: self._shift(1)
        ).pack(side="left")
        ctk.CTkButton(
            nav, text="今天", width=52, height=28,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.ACCENT,
            font=(T.FONT, 12), command=self._today
        ).pack(side="left", padx=(6, 0))
        self.box = ctk.CTkTextbox(self, font=(T.FONT, 12))
        self.box.pack(padx=16, pady=4, fill="both", expand=True)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=10)
        ctk.CTkButton(
            row, text="💾 保存本页", width=110, height=34, corner_radius=10,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
            font=(T.FONT, 12, "bold"), command=self._save
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            row, text="关闭", width=90, height=34, corner_radius=10,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
            font=(T.FONT, 12), command=self.destroy
        ).pack(side="left", padx=6)
        self._load()

    def _load(self):
        """按当前导航日期刷新标题与内容(未保存的改动随切换丢弃)。"""
        self.date_lbl.configure(text=self.date.isoformat() + " "
                                + T.WEEK[self.date.weekday()])
        self.box.delete("1.0", "end")
        saved = self.parent.data.get("diary", {}).get(
            self.date.isoformat(), "")
        if saved:
            self.box.insert("1.0", saved)

    def _shift(self, days):
        self.date += dt.timedelta(days=days)
        self._load()

    def _today(self):
        self.date = dt.date.today()
        self._load()

    def _save(self):
        data_api.set_diary(self.parent.data, self.date.isoformat(),
                           self.box.get("1.0", "end"))
        data_api.save_data(self.parent.data)
        self.destroy()


class FloatWindow(ctk.CTkToplevel):
    """悬浮窗 - 今日任务快速查看。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent

        # 窗口配置
        self.title("今日任务")
        try:
            _ip = _tool_icon_path()
            if _ip:
                self.iconbitmap(_ip)  # 悬浮窗标题栏图标与主窗一致
        except Exception:
            pass
        self.geometry("320x600")
        self.attributes("-topmost", True)
        self.configure(fg_color=T.BG)
        self.attributes("-alpha", 0.92)

        # 恢复位置(夹回屏幕内,防止换显示器后窗口落到屏幕外)
        settings = parent.data["settings"]
        x, y = clamp_to_screen(self, settings.get("float_x", 100),
                               settings.get("float_y", 100))
        self.geometry(f"+{x}+{y}")

        # 绑定拖动
        self.bind("<Button-1>", self._start_drag)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._end_drag)

        # Alt+F4 关悬浮窗时同样走"唤回主窗口"路径,避免无窗口后台进程
        self.protocol("WM_DELETE_WINDOW", self._close_float)

        self._drag_x = 0
        self._drag_y = 0
        self._pos = None  # 拖动期间的目标位置,按下时锚定

        self._build_ui()

        # 订阅数据更新
        parent.float_window = self

    def _start_drag(self, event):
        """开始拖动。"""
        self._drag_x = event.x
        self._drag_y = event.y
        self._pos = (self.winfo_x(), self.winfo_y())

    def _open_diary(self):
        """打开今日复盘对话框(主窗隐藏时也可用)。"""
        DiaryDialog(self.parent)

    def _set_task_goal(self):
        """设置/修改每日任务目标(项数);0=清除。脏值按 0 处理。"""
        cur = (self.parent.data["settings"] or {}).get("task_goal") or 0
        try:
            cur = int(cur)
        except (TypeError, ValueError):
            cur = 0
        v = simpledialog.askinteger(
            "每日任务目标", "今日完成任务目标(项数,0=不设):",
            initialvalue=max(cur, 0), minvalue=0, maxvalue=999, parent=self)
        if v is None:
            return
        self.parent.data["settings"]["task_goal"] = int(v)
        data_api.save_data(self.parent.data)
        self.refresh()

    def _close_float(self):
        """关闭悬浮窗;主窗口处于隐藏态时先唤回,避免留下无窗口的后台进程。"""
        try:
            if self.parent.state() == "withdrawn":
                self.parent.deiconify()
        except tk.TclError:
            pass
        self.destroy()

    def _quit_app(self):
        """彻底退出程序(数据在每次操作后都已落盘)。"""
        if messagebox.askyesno("退出", "确定退出潼讯便签吗?", parent=self):
            self.parent.destroy()

    def _on_drag(self, event):
        """拖动中:geometry 请求异步,坐标按按点偏移确定性累加,不回读控件
        (与 CountdownWidget 同一套方案,回读写法会造成抖动/漂移)。"""
        if self._pos is None:  # 按下发生在本窗口之外时忽略
            return
        self._pos = (self._pos[0] + event.x - self._drag_x,
                     self._pos[1] + event.y - self._drag_y)
        self._drag_x, self._drag_y = event.x, event.y
        self.geometry(f"+{self._pos[0]}+{self._pos[1]}")

    def _end_drag(self, event):
        """结束拖动。"""
        if self._pos is None:
            return
        settings = self.parent.data["settings"]
        settings["float_x"], settings["float_y"] = self._pos
        data_api.save_data(self.parent.data)

    def _build_ui(self):
        """构建UI。"""
        # 标题栏
        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=50)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header, text="📋 今日任务",
            font=(T.FONT, 14, "bold"), text_color=T.TEXT
        ).pack(side="left", padx=15)

        # 按钮
        btn_frame = ctk.CTkFrame(header, fg_color="transparent")
        btn_frame.pack(side="right", padx=10)

        ctk.CTkButton(
            btn_frame, text="🔄", width=30, height=30,
            fg_color="transparent", text_color=T.TEXT, hover_color=T.BTN_HOVER,
            command=self.refresh
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_frame, text="📝", width=30, height=30,
            fg_color="transparent", text_color=T.TEXT, hover_color=T.BTN_HOVER,
            command=self._open_diary
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_frame, text="🏠", width=30, height=30,
            fg_color="transparent", text_color=T.TEXT, hover_color=T.BTN_HOVER,
            command=self.parent.deiconify
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_frame, text="⏻", width=30, height=30,
            fg_color="transparent", text_color=T.TEXT, hover_color=T.DANGER,
            command=self._quit_app
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            btn_frame, text="✕", width=30, height=30,
            fg_color="transparent", text_color=T.TEXT, hover_color=T.DANGER,
            command=self._close_float
        ).pack(side="left", padx=2)

        # 内容区
        self.content = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=10, pady=10)

        self.refresh()

    def refresh(self):
        """刷新任务列表。主窗口可能正浏览别的日期,悬浮窗永远按真实今天显示。"""
        for w in self.content.winfo_children():
            w.destroy()

        today = dt.date.today().isoformat()
        d_today = dt.date.today()
        ctk.CTkLabel(
            self.content, text=f"📅 {today[5:]} {T.WEEK[d_today.weekday()]}",
            text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
        ).pack(fill="x", pady=(0, 2))
        # 考研倒计时(与主窗徽章/挂件/手机头部同口径;未设置不显示)
        cd = self.parent._countdown_text()
        if cd:
            ctk.CTkLabel(
                self.content, text=f"⏳ {cd[0]}",
                text_color=cd[1], font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(0, 2))
        study = data_api.get_study_seconds(self.parent.data, today)
        if study:  # 今日学习时长速览(与顶栏计时同口径)
            ctk.CTkLabel(
                self.content, text=f"📖 今日学习 {data_api.format_hms(study)}",
                text_color=T.GOOD, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(0, 2))
        # 今日任务完成数速览(与下方列表同口径:任务+日程;当天无任务不显示)
        # 可点击设置每日任务目标(settings.task_goal),达标变绿+🎉
        t_total = t_done = 0
        for sec in self.parent.data["sections"]:
            for it in data_api.get_items(self.parent.data, today, sec["key"]):
                t_total += 1
                t_done += 1 if it["done"] else 0
        if t_total:
            goal = (self.parent.data["settings"] or {}).get("task_goal") or 0
            try:
                goal = int(goal)
            except (TypeError, ValueError):
                goal = 0
            hit = goal > 0 and t_done >= goal
            txt = f"✅ 今日任务 {t_done}/{t_total}"
            if goal > 0:
                txt += f"(目标 {goal})"
            if hit:
                txt += " 🎉"
            task_lbl = ctk.CTkLabel(
                self.content, text=txt,
                text_color=T.GOOD if hit else T.TEXT,
                font=(T.FONT, 12, "bold"), anchor="w", cursor="hand2"
            )
            task_lbl.pack(fill="x", pady=(0, 2))
            task_lbl.bind("<Button-1>", lambda e: self._set_task_goal())
        # 今日专注次数(任意时长的番茄完成任务,按「🍅 专注」前缀统计)
        focus_n = 0
        for sec in self.parent.data["sections"]:
            for it in data_api.get_items(self.parent.data, today, sec["key"]):
                if it["kind"] == "task" and it["done"] \
                        and it["text"].startswith("🍅 专注"):
                    focus_n += 1
        if focus_n:
            ctk.CTkLabel(
                self.content, text=f"🍅 今日专注 {focus_n} 次",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(0, 2))
        # 今日任务耗时(有开始+结束时间的任务区间合计;无记录不显示)
        dur = data_api.task_minutes(self.parent.data, today)
        if dur:
            dur_txt = (f"{dur // 60} 时 {dur % 60} 分" if dur >= 60
                       else f"{dur} 分钟")
            ctk.CTkLabel(
                self.content, text=f"⏱ 今日任务耗时 {dur_txt}",
                text_color=T.TEXT, font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", pady=(0, 2))
        for sec in self.parent.data["sections"]:
            items = data_api.get_items(self.parent.data, today, sec["key"])
            if not items:
                continue

            # 分类标题
            ctk.CTkLabel(
                self.content, text=f"● {sec['name']}",
                font=(T.FONT, 12, "bold"),
                text_color=T.TEXT, anchor="w"
            ).pack(fill="x", pady=(10, 5))

            # 任务列表（普通任务 + 日程）
            for it in items:
                self._create_float_task(sec["key"], it).pack(fill="x", pady=2)

        # 每日一句(考研向,按日期轮换;与手机统计页同源同句)
        ctk.CTkLabel(
            self.content, text=f"💬 {quotes_api.quote_of_day(d_today)}",
            text_color=T.SUBTLE, font=(T.FONT, 11), anchor="w",
            wraplength=280, justify="left"
        ).pack(fill="x", pady=(8, 0))

    def _create_float_task(self, key, item):
        """创建悬浮窗任务行。"""
        row = ctk.CTkFrame(self.content, fg_color=T.HOVER_BG, corner_radius=6, height=35)

        done = item["done"]

        # 复选框
        cb = ctk.CTkCheckBox(
            row, text="", width=20, height=20,
            fg_color=T.GOOD, corner_radius=10,
            command=lambda: self._toggle(key, item)
        )
        if done:
            cb.select()
        cb.pack(side="left", padx=8)

        # 文字
        text = item["text"]
        if done:
            text = ''.join([c + '̶' for c in text])
        if item["kind"] == "schedule":
            text = "🔁 " + text
        if done and item.get("done_at"):
            text += (f"  ⏱{item['start_at']}-{item['done_at']}"
                     if item.get("start_at") else f"  ⏱{item['done_at']}")

        ctk.CTkLabel(
            row, text=text,
            text_color=T.DONE_C if done else T.TEXT,
            font=(T.FONT, 11), anchor="w"
        ).pack(side="left", fill="x", expand=True, padx=5)

        if done and item.get("note"):  # 备注第二行
            ctk.CTkLabel(
                row, text=f"📝 {item['note']}",
                text_color=T.SUBTLE, font=(T.FONT, 10),
                wraplength=250, justify="left", anchor="w"
            ).pack(side="bottom", anchor="w", padx=(38, 10), pady=(0, 4))

        return row

    def _toggle(self, key, item):
        """切换任务:标记完成时弹窗选择完成时间和备注。写入真实今天。"""
        today = dt.date.today().isoformat()
        if item["done"]:  # 取消完成
            if item["kind"] == "schedule":
                data_api.toggle_schedule(self.parent.data, item["sid"], today)
            else:
                data_api.toggle_task(self.parent.data, today, key, item["idx"])
            data_api.save_data(self.parent.data)
            self.parent.render_cards()
            return
        is_task = item["kind"] != "schedule"
        dlg = DoneTimeDialog(self, "完成时间", show_start=is_task)
        t = dlg.get_result()
        if t is None:  # 取消 → 恢复勾选框视觉
            self.parent.render_cards()
            return
        if item["kind"] == "schedule":
            data_api.toggle_schedule(self.parent.data, item["sid"], today,
                                     t, dlg.note)
        else:
            data_api.toggle_task(self.parent.data, today, key, item["idx"],
                                 t, dlg.note, start_at=dlg.start_result)
        data_api.save_data(self.parent.data)
        sound_api.play_done(self.parent.data)
        self.parent.render_cards()  # 会顺带 refresh 悬浮窗


class CalendarWindow(ctk.CTkToplevel):
    """日历窗口。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("日历 · 任务档案")
        self.geometry("900x600")
        self.configure(fg_color=T.BG)

        self.view_date = dt.date.today()
        self.selected = dt.date.today()

        self._build_ui()

    def _build_ui(self):
        """构建日历UI。"""
        # 顶部导航
        top = ctk.CTkFrame(self, fg_color=T.BG_LIGHT, height=60, corner_radius=0)
        top.pack(fill="x")
        top.pack_propagate(False)

        ctk.CTkButton(
            top, text="‹", width=40, command=self.prev_month,
            fg_color=T.PANEL2, text_color=T.TEXT, corner_radius=8
        ).pack(side="left", padx=10, pady=10)

        self.month_label = ctk.CTkLabel(
            top, text="", font=(T.FONT, 16, "bold"), text_color=T.TEXT
        )
        self.month_label.pack(side="left", padx=10)

        ctk.CTkButton(
            top, text="›", width=40, command=self.next_month,
            fg_color=T.PANEL2, text_color=T.TEXT, corner_radius=8
        ).pack(side="left", padx=5)

        ctk.CTkButton(
            top, text="今天", width=60, command=self.go_today,
            fg_color=T.ACCENT, text_color="#FFFFFF", corner_radius=8
        ).pack(side="left", padx=10)

        # 当月学习总时长(随翻月刷新;无记录不显示)
        self.month_study_lbl = ctk.CTkLabel(
            top, text="", font=(T.FONT, 12), text_color=T.SUBTLE
        )
        self.month_study_lbl.pack(side="right", padx=14)

        # 主内容
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=20, pady=20)

        # 左：日历
        cal_frame = ctk.CTkFrame(content, fg_color=T.PANEL, corner_radius=12)
        cal_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # 星期
        week_frame = ctk.CTkFrame(cal_frame, fg_color="transparent")
        week_frame.pack(fill="x", padx=10, pady=(10, 5))

        for day in ["一", "二", "三", "四", "五", "六", "日"]:
            ctk.CTkLabel(
                week_frame, text=day, width=80,
                text_color=T.SUBTLE, font=(T.FONT, 11, "bold")
            ).pack(side="left", padx=2)

        # 网格
        self.grid_frame = ctk.CTkFrame(cal_frame, fg_color="transparent")
        self.grid_frame.pack(fill="both", expand=True, padx=10, pady=10)

        # 右：详情
        detail_frame = ctk.CTkFrame(content, fg_color=T.PANEL, corner_radius=12, width=300)
        detail_frame.pack(side="right", fill="both", padx=(10, 0))
        detail_frame.pack_propagate(False)

        self.detail_title = ctk.CTkLabel(
            detail_frame, text="",
            font=(T.FONT, 13, "bold"), text_color=T.TEXT, justify="left"
        )
        self.detail_title.pack(padx=15, pady=15)

        self.detail_scroll = ctk.CTkScrollableFrame(
            detail_frame, fg_color="transparent"
        )
        self.detail_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self._build_calendar()
        self._show_detail()  # 初始选中今天,详情面板同步显示

    def _build_calendar(self):
        """构建日历。"""
        for w in self.grid_frame.winfo_children():
            w.destroy()

        year, month = self.view_date.year, self.view_date.month
        self.month_label.configure(text=f"{year}年{month:02d}月")
        secs = data_api.month_study_seconds(self.parent.data, year, month)
        self.month_study_lbl.configure(
            text=f"📖 本月学习 {secs // 60} 分钟" if secs else "")

        days_in_month = calendar.monthrange(year, month)[1]
        offset = dt.date(year, month, 1).weekday()

        for i in range(42):
            day_num = i - offset + 1
            row, col = divmod(i, 7)

            if day_num < 1 or day_num > days_in_month:
                ctk.CTkLabel(
                    self.grid_frame, text="", width=80, height=60
                ).grid(row=row, column=col, padx=2, pady=2)
                continue

            date = dt.date(year, month, day_num)
            is_today = date == dt.date.today()
            is_selected = date == self.selected

            total, done = data_api.day_stats(self.parent.data, date.isoformat())
            study_v = data_api.get_study_seconds(self.parent.data,
                                                 date.isoformat())

            # 格子文字:选中/今天格底色是中调色,用白字;普通格随主题文字色
            # 当日有学习计时记录时加 📖 标记(学习热力)
            text = f"{day_num}{' 📖' if study_v else ''}"
            if total > 0:
                text += f"\n{done}/{total}"
            fg_color = T.ACCENT if is_selected else (T.GOOD if is_today else T.PANEL2)
            if study_v and not (is_selected or is_today):
                fg_color = T.lerp_hex(T.PANEL2, T.GOOD, 0.28)  # 学习热力浅染
            cell_text = "#FFFFFF" if (is_selected or is_today) else T.TEXT

            btn = ctk.CTkButton(
                self.grid_frame, text=text, width=80, height=60,
                fg_color=fg_color, text_color=cell_text, corner_radius=8,
                font=(T.FONT, 12),
                command=lambda d=date: self.select_date(d)
            )
            btn.grid(row=row, column=col, padx=2, pady=2)
            # 双击某天:主窗跳到该日期并关闭日历
            btn.bind("<Double-Button-1>",
                     lambda e, d=date: self._jump_to_day(d))

    def select_date(self, date):
        """选择日期。"""
        self.selected = date
        self._build_calendar()
        self._show_detail()

    def _jump_to_day(self, date):
        """双击某天:主窗跳到该日期并关闭日历。"""
        self.parent.jump(date.isoformat())
        self.destroy()

    def _show_detail(self):
        """显示详情。"""
        for w in self.detail_scroll.winfo_children():
            w.destroy()

        date = self.selected
        iso = date.isoformat()
        total, done = data_api.day_stats(self.parent.data, iso)

        self.detail_title.configure(text=f"{iso}\n共{total}项 完成{done}项")

        # 学习计时与测试记录(该日有数据才显示)
        study = data_api.get_study_seconds(self.parent.data, iso)
        tests = [r for r in data_api.get_test_records(self.parent.data)
                 if r.get("date") == iso]
        if study:
            self._study_lbl = ctk.CTkLabel(
                self.detail_scroll,
                text=f"📖 学习 {data_api.format_hms(study)}"
                     f"({study // 3600} 小时 {study % 3600 // 60} 分钟)",
                text_color=T.GOOD, font=(T.FONT, 12, "bold"), anchor="w")
            self._study_lbl.pack(fill="x", padx=10, pady=(8, 0))
        if tests:
            ctk.CTkLabel(self.detail_scroll,
                         text=f"⏱ 测试计时 {len(tests)} 次",
                         text_color=T.INFO, font=(T.FONT, 11, "bold"),
                         anchor="w").pack(fill="x", padx=10, pady=(4, 0))

        for sec in self.parent.data["sections"]:
            items = data_api.get_items(self.parent.data, iso, sec["key"])
            if not items:
                continue

            ctk.CTkLabel(
                self.detail_scroll, text=f"● {sec['name']}",
                font=(T.FONT, 12, "bold"), anchor="w"
            ).pack(fill="x", padx=10, pady=(10, 5))

            for it in items:
                status = "✓" if it["done"] else "○"
                mark = "🔁 " if it["kind"] == "schedule" else ""
                when = (f" ({it['start_at']}-{it['done_at']})"
                        if it["done"] and it.get("start_at")
                        else f" {it['done_at']}") \
                    if it["done"] and it.get("done_at") else ""
                ctk.CTkLabel(
                    self.detail_scroll, text=f"  {status}{when} {mark}{it.get('text', '')}",
                    anchor="w", text_color=T.DONE_C if it["done"] else T.TEXT
                ).pack(fill="x", padx=10, pady=2)
                if it["done"] and it.get("note"):
                    ctk.CTkLabel(
                        self.detail_scroll, text=f"      📝 {it['note']}",
                        anchor="w", text_color=T.SUBTLE,
                        font=(T.FONT, 10), wraplength=250, justify="left"
                    ).pack(fill="x", padx=10)

    def prev_month(self):
        """上月。"""
        self.view_date = dt.date(self.view_date.year, self.view_date.month, 1) - dt.timedelta(days=1)
        self._build_calendar()

    def next_month(self):
        """下月。"""
        y, m = self.view_date.year, self.view_date.month
        self.view_date = dt.date(y + 1, 1, 1) if m == 12 else dt.date(y, m + 1, 1)
        self._build_calendar()

    def go_today(self):
        """今天。"""
        self.view_date = dt.date.today()
        self.selected = dt.date.today()
        self._build_calendar()
        self._show_detail()


class MajorProjectsWindow(ctk.CTkToplevel):
    """主要项目(🎯):大项目管理,不占主页卡片界面。

    大项目下添加小项(如高等数学→第一章习题),勾掉小项时自动把该小项
    作为已完成任务转入主页指定分类(可提前选择,样式与主页卡片一致)。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.title("主要项目")
        self.geometry("880x580")
        self.resizable(False, False)
        self.configure(fg_color=T.BG)
        make_modal(self, parent)

        center_on(self, parent, 880, 580)

        self.sel_id = None
        self._name2key = {}
        self._build_ui()
        self._refresh_majors()
        self.bind("<Escape>", lambda e: self._cancel_close())
        self.protocol("WM_DELETE_WINDOW", self._cancel_close)

    def _cancel_close(self):
        try:
            self.parent.focus_set()
        except Exception:
            pass
        self.destroy()

    # ---------- UI ----------
    def _build_ui(self):
        header = ctk.CTkFrame(self, fg_color=T.DIALOG_HEAD_BG, corner_radius=0, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="🎯 主要项目",
                     font=(T.FONT, 16, "bold"),
                     text_color=T.TEXT).pack(pady=15)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=16)

        # 左:大项目列表 + 新增/删除
        left = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                            border_width=1, border_color=T.LINE_LIGHT, width=270)
        left.pack(side="left", fill="y", padx=(0, 14))
        left.pack_propagate(False)

        ctk.CTkLabel(left, text="大项目", font=(T.FONT, 13, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=16, pady=(14, 4))
        self.major_list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.major_list.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        self.name_entry = ctk.CTkEntry(
            left, placeholder_text="新大项目,如:高等数学", height=36, corner_radius=8,
            fg_color=T.FIELD, border_color=T.ACCENT, border_width=2,
            font=(T.FONT, 12))
        self.name_entry.pack(fill="x", padx=14)
        self.name_entry.bind("<Return>", lambda e: self._add_major())
        ctk.CTkButton(left, text="＋ 新增大项目", height=36, corner_radius=8,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"),
                      command=self._add_major).pack(fill="x", padx=14, pady=(8, 4))
        ctk.CTkButton(left, text="🗑 删除选中大项目", height=32, corner_radius=8,
                      fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.DANGER,
                      font=(T.FONT, 12),
                      command=self._delete_major).pack(fill="x", padx=14, pady=(0, 14))

        # 右:选中大项目的小项
        right = ctk.CTkFrame(body, fg_color=T.PANEL, corner_radius=14,
                             border_width=1, border_color=T.LINE_LIGHT)
        right.pack(side="left", fill="both", expand=True)

        self.detail_title = ctk.CTkLabel(right, text="← 左侧选择或新建大项目",
                                         font=(T.FONT, 14, "bold"),
                                         text_color=T.SUBTLE, anchor="w")
        self.detail_title.pack(fill="x", padx=18, pady=(14, 4))

        # 目标数行:(goal 可选)进度条 + 设定入口
        goal_row = ctk.CTkFrame(right, fg_color="transparent")
        goal_row.pack(fill="x", padx=18, pady=(0, 4))
        self.goal_lbl = ctk.CTkLabel(goal_row, text="", font=(T.FONT, 11),
                                     text_color=T.TEXT)
        self.goal_lbl.pack(side="left")
        self.goal_prog = ctk.CTkProgressBar(goal_row, height=8, corner_radius=4,
                                            fg_color=T.PANEL2,
                                            progress_color=T.GOOD)
        self.goal_prog.set(0)
        self.goal_prog.pack(side="left", fill="x", expand=True, padx=8)
        ctk.CTkButton(goal_row, text="🎯 目标数", width=76, height=24,
                      corner_radius=6, fg_color=T.PANEL2, text_color=T.TEXT,
                      hover_color=T.BTN_HOVER, font=(T.FONT, 10),
                      command=self._ask_goal).pack(side="left")

        trow = ctk.CTkFrame(right, fg_color="transparent")
        trow.pack(fill="x", padx=18, pady=(2, 6))
        ctk.CTkLabel(trow, text="小项勾掉后自动转入主页:", text_color=T.SUBTLE,
                     font=(T.FONT, 11)).pack(side="left")
        self.target_menu = ctk.CTkOptionMenu(
            trow, values=["(暂无分类)"], height=30, corner_radius=8, width=170,
            fg_color=T.FIELD, button_color=T.ACCENT, button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT, dropdown_text_color=T.TEXT,
            font=(T.FONT, 11),
            command=self._set_target)
        self.target_menu.pack(side="left", padx=8)

        self.item_list = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.item_list.pack(fill="both", expand=True, padx=14, pady=(2, 8))

        irow = ctk.CTkFrame(right, fg_color="transparent")
        irow.pack(fill="x", padx=18, pady=(0, 14))
        self.item_entry = ctk.CTkEntry(
            irow, placeholder_text="添加小项,如:第一章习题", height=38, corner_radius=8,
            fg_color=T.FIELD, border_color=T.ACCENT, border_width=2,
            font=(T.FONT, 12))
        self.item_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.item_entry.bind("<Return>", lambda e: self._add_item())
        ctk.CTkButton(irow, text="添加小项", width=96, height=38, corner_radius=10,
                      fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
                      font=(T.FONT, 12, "bold"),
                      command=self._add_item).pack(side="left")

    # ---------- 数据 ----------
    def _selected(self):
        return data_api.find_major(self.parent.data, self.sel_id) \
            if self.sel_id else None

    def _add_major(self):
        text = self.name_entry.get().strip()
        if not text:
            return
        m = data_api.add_major(self.parent.data, text)
        data_api.save_data(self.parent.data)
        self.sel_id = m["id"]
        self.name_entry.delete(0, "end")
        self._refresh_majors()
        self._refresh_items()

    def _delete_major(self):
        m = self._selected()
        if m is None:
            return
        if not messagebox.askyesno(
                "删除大项目", f"删除「{m['name']}」?\n小项定义一起删除,"
                             "已转入主页的任务不受影响。", parent=self):
            return
        data_api.delete_major(self.parent.data, m["id"])
        data_api.save_data(self.parent.data)
        self.sel_id = None
        self._refresh_majors()
        self._refresh_items()

    def _add_item(self):
        m = self._selected()
        if m is None:
            return
        text = self.item_entry.get().strip()
        if not text:
            return
        data_api.add_major_item(self.parent.data, m["id"], text)
        data_api.save_data(self.parent.data)
        self.item_entry.delete(0, "end")
        self._refresh_items()
        self._refresh_majors()

    def _delete_item(self, idx):
        m = self._selected()
        if m is None:
            return
        data_api.delete_major_item(self.parent.data, m["id"], idx)
        data_api.save_data(self.parent.data)
        self._refresh_items()
        self._refresh_majors()

    def _set_target(self, name):
        m = self._selected()
        if m is None:
            return
        key = self._name2key.get(name)
        if key:
            data_api.set_major_target(self.parent.data, m["id"], key)
            data_api.save_data(self.parent.data)

    def _ask_goal(self):
        """设定/清除大项目目标数(小项完成数;0=不设)。"""
        m = self._selected()
        if m is None:
            return
        cur = int(m.get("goal") or 0)
        v = simpledialog.askinteger(
            "目标数", "大项目目标数(小项完成多少个算达成;0=不设目标):",
            initialvalue=cur or len(m["items"]), minvalue=0, maxvalue=9999,
            parent=self)
        if v is None:
            return
        data_api.set_major_goal(self.parent.data, m["id"], v)
        data_api.save_data(self.parent.data)
        self._refresh_items()
        self._refresh_majors()

    def _toggle(self, idx):
        """勾掉/取消小项;勾掉 → 主页对应分类加同文任务并直接勾掉。"""
        m = self._selected()
        if m is None:
            return
        res = data_api.toggle_major_item(self.parent.data, m["id"], idx)
        keys = [s["key"] for s in self.parent.data["sections"]]
        tkey = m.get("target_key") if m.get("target_key") in keys \
            else (keys[0] if keys else None)
        if res and res["done"]:
            today = dt.date.today().isoformat()
            data_api.add_task(self.parent.data, today, tkey, res["text"])
            tasks = data_api.get_day(self.parent.data, today).get(tkey) or []
            data_api.toggle_task(self.parent.data, today, tkey,
                                 len(tasks) - 1, res["done_at"])
            sound_api.play_done(self.parent.data)
        data_api.save_data(self.parent.data)
        # 主页立即显示(悬浮窗随 render_cards 一并刷新);只刷目标分类单卡
        self.parent.render_cards(tkey)
        self._refresh_items()
        self._refresh_majors()

    # ---------- 刷新 ----------
    def _refresh_majors(self):
        for w in self.major_list.winfo_children():
            w.destroy()
        majors = data_api.get_majors(self.parent.data)
        if self.sel_id and not any(m["id"] == self.sel_id for m in majors):
            self.sel_id = None
        for m in majors:
            done = sum(1 for it in m["items"] if it["done"])
            goal = int(m.get("goal") or 0)
            label = f"{m['name']}  {done}/{len(m['items'])}"
            if goal:
                label += f" · 目标{goal}" + (" 🎉" if done >= goal else "")
            sel = m["id"] == self.sel_id
            ctk.CTkButton(
                self.major_list,
                text=label,
                height=38, corner_radius=8, anchor="w",
                fg_color=T.ACCENT if sel else T.PANEL2,
                hover_color=T.ACCENT_LIGHT if sel else T.BTN_HOVER,
                text_color=text_on(T.ACCENT) if sel else T.TEXT,
                font=(T.FONT, 12),
                command=lambda mid=m["id"]: self._select(mid)
            ).pack(fill="x", pady=3)

    def _select(self, mid):
        self.sel_id = mid
        self._refresh_majors()
        self._refresh_items()

    def _refresh_items(self):
        m = self._selected()
        for w in self.item_list.winfo_children():
            w.destroy()
        names = [s["name"] for s in self.parent.data["sections"]]
        self._name2key = {s["name"]: s["key"] for s in self.parent.data["sections"]}
        self.target_menu.configure(values=names or ["(暂无分类)"])
        has = m is not None
        self.item_entry.configure(state="normal" if has else "disabled")
        if not has:
            self.detail_title.configure(text="← 左侧选择或新建大项目",
                                        text_color=T.SUBTLE)
            self.target_menu.set("(暂无分类)")
            self.goal_lbl.configure(text="")
            self.goal_prog.set(0)
            return
        done = sum(1 for it in m["items"] if it["done"])
        goal = int(m.get("goal") or 0)
        if goal:
            self.goal_lbl.configure(text=f"🎯 {done}/{goal}")
            self.goal_prog.set(min(done / goal, 1.0))
            goal_tail = f" · 目标 {goal}" + (" 🎉" if done >= goal else "")
        else:
            self.goal_lbl.configure(text="🎯 未设目标数")
            self.goal_prog.set(0)
            goal_tail = ""
        self.detail_title.configure(
            text=f"📚 {m['name']}   已完成 {done}/{len(m['items'])}{goal_tail}",
            text_color=T.TEXT)
        cur = m.get("target_key", "")
        for s in self.parent.data["sections"]:
            if s["key"] == cur:
                self.target_menu.set(s["name"])
                break
        else:
            self.target_menu.set(names[0] if names else "(暂无分类)")
        for i, it in enumerate(m["items"]):
            self._create_item_row(i, it).pack(fill="x", pady=3)

    def _create_item_row(self, idx, it):
        """小项行:与主页卡片任务行同一套样式。"""
        row = ctk.CTkFrame(self.item_list, fg_color=T.HOVER_BG,
                           corner_radius=8, height=42)
        done = it["done"]

        cb = ctk.CTkCheckBox(
            row, text="", width=24, height=24,
            fg_color=T.GOOD, hover_color=T.GOOD_LIGHT, corner_radius=12,
            command=lambda: self._toggle(idx)
        )
        if done:
            cb.select()
        cb.pack(side="left", padx=10)

        text = it["text"]
        if done:
            text = ''.join([c + '̶' for c in text])
        ctk.CTkLabel(
            row, text=text,
            text_color=T.DONE_C if done else T.TEXT,
            font=(T.FONT, 12), anchor="w"
        ).pack(side="left", fill="x", expand=True, padx=8)

        if done and it.get("done_at"):
            ctk.CTkLabel(row, text=f"⏱{it['done_at']}", text_color=T.SUBTLE,
                         font=(T.FONT, 11)).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            row, text="×", width=30, height=30, corner_radius=8,
            fg_color="transparent", hover_color=T.DANGER, text_color=T.SUBTLE,
            command=lambda: self._delete_item(idx)
        ).pack(side="right", padx=8)

        return row


class ConfettiBurst(ctk.CTkToplevel):
    """当天全部完成时的彩带庆祝:透明覆盖层上撒落彩色纸屑,落完自动关闭。"""
    COLORS = ["#FFD166", "#6FB3FF", "#7BDC9E", "#FF9E7D", "#B79CFF", "#FF8FB8"]

    def __init__(self, app):
        super().__init__(app)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.attributes("-transparentcolor", "black")  # 黑色不可见,只露纸屑
        w = max(app.winfo_width(), 400)
        h = max(app.winfo_height(), 400)
        self.geometry(f"{w}x{h}+{app.winfo_rootx()}+{app.winfo_rooty()}")
        self.cv = tk.Canvas(self, bg="black", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.bits = [{"x": random.uniform(0, w), "y": random.uniform(-h * 0.4, -6),
                      "v": random.uniform(2.5, 6.5), "s": random.uniform(4, 9),
                      "c": random.choice(self.COLORS), "d": random.uniform(0, math.pi)}
                     for _ in range(130)]
        self.ticks = 0
        self._after_id = None
        self._paint()

    def destroy(self):
        """先取消挂起的动画帧,应用退出时不留会触发 bgerror 的定时器。"""
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        super().destroy()

    def _paint(self):
        try:
            if not self.winfo_exists():
                return
            self.ticks += 1
            self.cv.delete("all")
            w = int(self.cv.winfo_width() or 800)
            h = int(self.cv.winfo_height() or 600)
            alive = False
            for b in self.bits:
                b["y"] += b["v"]
                b["d"] += 0.22
                x = b["x"] + math.sin(b["d"]) * 16
                if b["y"] < h + 12:
                    alive = True
                self.cv.create_rectangle(x, b["y"], x + b["s"], b["y"] + b["s"] * 1.6,
                                         fill=b["c"], outline="")
            if alive and self.ticks < 170:
                self._after_id = self.after(33, self._paint)
            else:
                self.destroy()
        except tk.TclError:
            pass  # 应用退出后挂起的 after 回调,静默结束,不触发 bgerror


class CountdownWidget(ctk.CTkToplevel):
    """桌面考研倒计时挂件:无边框置顶小窗,可拖动,右键菜单关闭/唤回主窗。"""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.92)
        self.configure(fg_color=T.HEAD_C1)
        try:
            _ip = _tool_icon_path()
            if _ip:
                self.iconbitmap(_ip)  # 挂件图标与主窗一致(无边框下仅在系统需要时用到)
        except Exception:
            pass
        s = app.data["settings"]
        self.geometry(f"186x94+{s.get('cdw_x', 60)}+{s.get('cdw_y', 60)}")
        self.study_lbl = ctk.CTkLabel(self, text="", font=(T.FONT, 10, "bold"),
                                      text_color="#FFFFFF")
        self.study_lbl.pack(side="bottom", pady=(0, 3))
        self.lbl = ctk.CTkLabel(self, text="", font=(T.FONT, 16, "bold"),
                                cursor="hand2")
        self.lbl.pack(expand=True, fill="both")
        self._drag = None
        for wgt in (self, self.lbl):
            wgt.bind("<Button-1>", self._down)
            wgt.bind("<B1-Motion>", self._move)
            wgt.bind("<ButtonRelease-1>", self._up)
        self.lbl.bind("<Double-Button-1>", lambda e: self.app.deiconify())
        self.lbl.bind("<Button-3>", self._menu)
        self.refresh()

    def refresh(self):
        txt = self.app._countdown_text()
        if txt is None:
            self.lbl.configure(text="点击设置\n考研日期", text_color=T.SUBTLE)
            self.lbl.unbind("<Double-Button-1>")
            self.lbl.bind("<Double-Button-1>",
                          lambda e: (self.app.set_exam_countdown(), self.refresh()))
        else:
            self.lbl.configure(text=txt[0], text_color=txt[1])
            # 无日期态曾把双击改绑到"设置日期",这里恢复双击唤回主窗
            self.lbl.bind("<Double-Button-1>", lambda e: self.app.deiconify())
        study = data_api.get_study_seconds(
            self.app.data, dt.date.today().isoformat())
        self.study_lbl.configure(
            text=f"📖 今日 {data_api.format_hms(study)}" if study else "")

    def _down(self, e):
        self._drag = (e.x, e.y)
        self._pos = (self.winfo_x(), self.winfo_y())

    def _move(self, e):
        if self._drag is None:
            return
        # geometry 请求异步,坐标按按点偏移确定性累加,不回读控件
        self._pos = (self._pos[0] + e.x - self._drag[0],
                     self._pos[1] + e.y - self._drag[1])
        self._drag = (e.x, e.y)
        self.geometry(f"+{self._pos[0]}+{self._pos[1]}")

    def _up(self, e):
        if self._drag is None:
            return
        self._drag = None
        s = self.app.data["settings"]
        s["cdw_x"], s["cdw_y"] = self._pos
        data_api.save_data(self.app.data)

    def _menu(self, e):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="显示主窗口", command=self.app.deiconify)
        menu.add_command(label="关闭挂件", command=self.app.toggle_countdown_widget)
        menu.tk_popup(e.x_root, e.y_root)


class FinalWindow(ctk.CTk):
    """终极版主窗口。"""

    def __init__(self):
        super().__init__()

        # 窗口
        self.title("潼讯便签")
        # 宽度需容纳 导航(~540px) + 工具栏 16 个按钮(实际每枚约占 45px,共 ~740px),
        # 不够宽会把末尾按钮裁到窗口外,默认看不到;
        # 尺寸同时不超过屏幕(小屏笔记本上会超出)
        self.geometry(f"{min(1340, max(self.winfo_screenwidth() - 40, 900))}x"
                      f"{min(790, max(self.winfo_screenheight() - 80, 650))}")
        self.minsize(900, 650)
        self.configure(fg_color=T.BG)
        self.attributes("-alpha", 0.96)

        # 数据
        self.data = data_api.load_data()
        from ui.theme import Theme as WorkspaceTheme
        from ui import theme_facade
        theme_facade.set_mode("classic")
        workspace_theme = self.data.get("settings", {}).get("theme_name")
        WorkspaceTheme.set_theme(workspace_theme if workspace_theme in themes_api.THEMES else "深紫魅影")
        WorkspaceTheme.FONT_FAMILY = self.data.get("settings", {}).get("font_family") or "Microsoft YaHei UI"
        self._status_filter = "全部"
        self._workspace_panel = None
        T.apply_theme(self.data["settings"])
        # 外观模式必须在外观主题载入之后设置:浅色主题下 CTk 默认字色自动变黑
        # (之前放在载入前,保存了 A 主题启动时仍是 dark,"仅今天"等默认字发白)
        ctk.set_appearance_mode(getattr(T, "MODE", "dark"))
        self.configure(fg_color=T.BG)  # 主题在configure之后才载入,这里按主题重设底色
        # 压暗最小化/还原瞬间的黑闪:①禁用本窗口的 DWM 还原过渡动画
        # (动画期间展示的是尚未重绘的黑底);②把窗口类背景刷从黑换成
        # 主题底色,擦底瞬间与深色界面融为一体(2026-09-15 用户报告)
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetAncestor(self.winfo_id(), 2)  # GA_ROOT
            val = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), 3, ctypes.byref(val), 4)  # TRANSITIONS_FORCEDISABLED
            col = T.BG.lstrip("#")
            if len(col) == 6:
                r, g, b = int(col[0:2], 16), int(col[2:4], 16), int(col[4:6], 16)
                brush = ctypes.windll.gdi32.CreateSolidBrush(
                    ctypes.c_int(r | (g << 8) | (b << 16)))
                # GCLP_HBRBACKGROUND=-10:换成主题底色刷,本进程所有 Tk 顶层窗口共用
                ctypes.windll.user32.SetClassLongPtrW(
                    ctypes.c_void_p(hwnd), -10, ctypes.c_void_p(brush))
        except Exception:
            pass
        self.current = dt.date.today().isoformat()
        self._auto_today = True  # 正停在"自动跟踪的今天"(未被手动导航到别的日期)
        self._ensure_routine()  # 每日例行模板:启动时补进今天(幂等)
        self.topmost = False
        self.float_window = None
        self._cards = {}
        self._freq_menus = {}
        self._filter = {}  # 分类key -> 筛选关键词(小写);仅内存,重启清空
        self._collapsed = set()  # 已折叠的分类 key;仅内存,重启清空
        self._last_date = None
        # 今日学习计时:运行状态仅内存,累计秒数按自然日落盘(0 点后自动记入新一天)
        self._study_running = False
        self._study_last = None   # 本段计时的起点时间戳
        self._study_job = None
        self._study_ticks = 0     # 每 30 秒落盘一次
        self._study_key = None    # 当前分摊的项目 key(None=只计总数)
        self._key_last = None     # 本段项目分摊的起点时间戳
        # 学习活动小窗(在干什么/去干什么了/结束项目):X 掉只收起,草稿留在内存
        self.activity_dlg = None
        self._activity_doing = ""      # 收起小窗时保留的"在干什么"草稿
        self._activity_away = ""       # 收起小窗时保留的"去干什么了"草稿(不落盘)
        self._activity_started = None  # 本轮活动第一次开始计时的 HH:MM(结束项目作开始时间)
        self._activity_start_date = None  # 该开始时间所属日期(跨零点则不写开始时间)
        # 学习时间段日志:段起点时间戳与归属 key(暂停/切归属/结束时结清成段)
        self._seg_start = None
        self._seg_key = ""

        # 关闭行为
        self.protocol("WM_DELETE_WINDOW", self.hide_to_float)

        self._build_ui()
        self.start_reminder_loop()
        self._midnight_watch()  # 跨零点自动翻日巡检
        self._auto_backup()
        self.bind("<Control-f>", lambda e: SearchDialog(self))
        self.cdw = None
        self._cdw_job = None
        self._ach_job = None
        self._rem_after = None
        if self.data["settings"].get("cdw_on"):
            self._cdw_job = self.after(300, self.toggle_countdown_widget)
        self.desktop_clock = None
        if (self.data.get("settings") or {}).get("desktop_clock_on"):
            self.after(400, self.toggle_desktop_clock)
        self._ach_job = self.after(600, self._check_achievements)

    # ── 今日学习计时 ──

    def toggle_study_timer(self):
        """开始/暂停今日学习计时(暂停即落盘)。"""
        if self._study_running:
            self._study_running = False
            if self._study_job is not None:
                try:
                    self.after_cancel(self._study_job)
                except Exception:
                    pass
                self._study_job = None
            self._study_flush()
            self._flush_seg()  # 本段学习时间写进时间段日志
            self.study_btn.configure(text="▶ 开始", fg_color=T.ACCENT,
                                     hover_color=T.ACCENT_LIGHT,
                                     text_color="#FFFFFF")
            self._sync_activity_state()  # 停止后"去干什么了"开放输入
        else:
            panel = getattr(self, "_workspace_panel", None)
            if panel and panel.winfo_exists() and hasattr(panel.active_view, "pause_and_checkpoint"):
                panel.active_view.pause_and_checkpoint()
            self._study_running = True
            self._study_last = self._key_last = time.time()
            if self._seg_start is None:  # 段起点:计时开始/恢复计段
                self._seg_start = time.time()
                self._seg_key = self._study_key or ""
            if self._activity_started is None:  # 新一轮活动:记住第一次开始时刻
                self._activity_started = dt.datetime.now().strftime("%H:%M")
                self._activity_start_date = dt.date.today().isoformat()
            self.study_btn.configure(text="⏸ 暂停", fg_color=T.PANEL2,
                                     text_color=T.TEXT, hover_color=T.BTN_HOVER)
            self._open_activity()  # 开始计时自动弹学习活动小窗(可随时写"在干什么")
            self._study_tick()

    def _flush_seg(self, end_ts=None):
        """把当前段(_seg_start→end_ts)写进 study_log(归开始日),并清段起点。

        跨零点的段归开始日、end 以 23:59 截尾;不足 5 秒的段不记(去噪)。"""
        if self._seg_start is None:
            return
        start_ts = self._seg_start
        self._seg_start = None
        end_ts = end_ts or time.time()
        if end_ts - start_ts < 5:
            return
        cursor = dt.datetime.fromtimestamp(start_ts)
        try:
            for iso, duration in data_api._iter_span_days(cursor, end_ts - start_ts):
                end = cursor + dt.timedelta(seconds=duration)
                end_hm = end.strftime("%H:%M") if end.date() == cursor.date() else "23:59"
                data_api.add_study_segment(self.data, iso, cursor.strftime("%H:%M"), end_hm, self._seg_key)
                cursor = end
            data_api.save_data(self.data)
        except Exception:
            pass

    def _study_tick(self):
        """每秒把时长按自然日累计(跨 0 点自动记入新一天),30 秒落盘一次。"""
        if not self._study_running:
            return
        now = time.time()
        crossed_midnight = (dt.datetime.fromtimestamp(self._study_last).date()
                            != dt.datetime.fromtimestamp(now).date())
        if now - self._study_last > data_api.STUDY_GAP_LIMIT:
            # 心跳断档=系统休眠/挂起(或节拍曾被中断):断档的墙钟时间
            # 不计入,段流在断档前结清、从现在重开
            # (2026-10-03 通宵挂机 8 小时被整段补进当天的事故)
            self._flush_seg(self._study_last)
            self._seg_start = now
            self._seg_key = self._study_key or ""
        else:
            data_api.add_study_span(self.data, dt.datetime.fromtimestamp(self._study_last),
                                    now - self._study_last)
            if self._study_key:  # 分摊到当前选中项目
                data_api.add_study_span_key(self.data,
                                            dt.datetime.fromtimestamp(self._key_last),
                                            now - self._key_last, self._study_key)
        self._study_last = self._key_last = now
        self._study_ticks += 1
        # 先续排下一拍再做界面刷新:paint 等任何异常都不得停掉节拍,
        # 否则 _study_last 冻结、下次操作把挂机时长整段补进账本
        try:
            self._study_job = self.after(1000, self._study_tick)
        except Exception:
            self._study_job = None
            return
        if crossed_midnight or self._study_ticks % 30 == 0 or getattr(self, "_study_save_pending", False):
            self._study_save_pending = True
            try:
                data_api.save_data(self.data)
                self._study_save_pending = False
            except OSError:
                pass
        try:
            self._study_paint()
            _adlg = getattr(self, "activity_dlg", None)
            if _adlg is not None and _adlg.winfo_exists():
                _adlg.update_seg()  # 活动小窗本段计时实时刷新
            if self.cdw is not None and self.cdw.winfo_exists():
                self.cdw.refresh()  # 挂件底部的今日学习速览同步刷新
        except Exception:
            pass

    def _study_flush(self):
        """把上一 tick 到现在的残余时长落盘(暂停/退出/切换项目时调用)。"""
        now = time.time()
        if self._study_last is not None:
            if now - self._study_last > data_api.STUDY_GAP_LIMIT:
                # 断档(休眠/挂起)不计入:段流在断档前结清
                self._flush_seg(self._study_last)
                self._seg_start = None
            else:
                data_api.add_study_span(self.data,
                                        dt.datetime.fromtimestamp(self._study_last),
                                        now - self._study_last)
            self._study_last = None
        if self._key_last is not None:
            if now - self._key_last <= data_api.STUDY_GAP_LIMIT:
                data_api.add_study_span_key(self.data,
                                            dt.datetime.fromtimestamp(self._key_last),
                                            now - self._key_last,
                                            self._study_key)
            self._key_last = None
        data_api.save_data(self.data)
        self._study_paint()

    def _open_study_key_menu(self):
        """项目分摊选择菜单:计时中可随意切换,切换前后各归各项目。"""
        menu = tk.Menu(self, tearoff=0, font=(T.FONT, 10),
                       bg=T.PANEL2, fg=T.TEXT, activebackground=T.ACCENT,
                       activeforeground="#FFFFFF")
        menu.add_command(label="＋ 手动补记时长…",
                         command=self._manual_study_add)
        menu.add_command(label="➖ 减去今日时长…",
                         command=self._manual_study_reduce)
        menu.add_separator()
        mark = "✓ " if self._study_key is None else "   "
        menu.add_command(label=f"{mark}未分项目(只计总数)",
                         command=lambda: self._study_switch_key(None))
        menu.add_separator()
        for sec in self.data["sections"]:
            mark = "✓ " if self._study_key == sec["key"] else "   "
            menu.add_command(label=f"{mark}{sec['name']}",
                             command=lambda k=sec["key"]: self._study_switch_key(k))
        try:
            menu.tk_popup(self.study_key_btn.winfo_rootx(),
                          self.study_key_btn.winfo_rooty()
                          + self.study_key_btn.winfo_height())
        finally:
            menu.grab_release()

    def _study_switch_key(self, key):
        """切换分摊项目:先把前一段时长结清给原项目,再换目标。"""
        if self._study_running:
            now = time.time()
            if now - self._key_last > data_api.STUDY_GAP_LIMIT:
                # 断档(休眠/挂起)不计入:段流在断档前结清,从现在重开
                self._flush_seg(self._key_last)
            else:
                data_api.add_study_span_key(self.data,
                                            dt.datetime.fromtimestamp(self._key_last),
                                            now - self._key_last, self._study_key)
                self._flush_seg(now)  # 旧归属的段到此结清,新归属从现在起段
            self._key_last = now
            self._seg_start = now
            self._seg_key = key or ""
        self._study_key = key
        self._study_paint()

    def _manual_study_add(self):
        """手动补记今日学习时长(可指定归属项目),补完即落盘刷新。"""
        dlg = ManualStudyDialog(self)
        res = dlg.get_result()
        if res is None:
            return
        secs, key = res
        today = dt.date.today().isoformat()
        data_api.add_study_seconds(self.data, today, secs)
        if key:
            data_api.add_study_by_key_seconds(self.data, today, key, secs)
        data_api.save_data(self.data)
        self._study_paint()

    def _manual_study_reduce(self):
        """减去今日学习时长(手动计错后的补救,可指定归属项目),减到 0 为止。"""
        dlg = ManualStudyDialog(self, mode="reduce")
        res = dlg.get_result()
        if res is None:
            return
        secs, key = res
        today = dt.date.today().isoformat()
        data_api.add_study_seconds(self.data, today, -secs)
        if key:
            data_api.add_study_by_key_seconds(self.data, today, key, -secs)
        data_api.save_data(self.data)
        self._study_paint()

    def _set_study_goal(self):
        """设置/清除每日学习目标(分钟),存 settings 随本机设置保留。"""
        dlg = StudyGoalDialog(self, self.data["settings"].get("study_goal_minutes"))
        res = dlg.get_result()
        if res is None:  # 取消
            return
        if res > 0:
            self.data["settings"]["study_goal_minutes"] = res
        else:
            self.data["settings"].pop("study_goal_minutes", None)
        data_api.save_data(self.data)
        self._study_paint()

    def _study_paint(self):
        today = dt.date.today().isoformat()
        selected = self.current
        s = data_api.study_view_seconds(self.data, selected)
        panel = getattr(self, '_workspace_panel', None)
        focus = panel.active_view if panel and panel.winfo_exists() else None
        pending = focus.pending_for_date(selected) if hasattr(focus, 'pending_for_date') else 0
        s += pending
        txt = ("📖 今日学习 " if selected == today else "📖 本日学习 ") + data_api.format_hms(s)
        try:  # 目标值容错:settings 被手改成非数字时按无目标处理
            goal = int(self.data["settings"].get("study_goal_minutes") or 0)
        except (TypeError, ValueError):
            goal = 0
        if goal > 0:
            # 每日学习目标:达成 ✅,未达成显示剩余口径
            txt += (f" ✅目标{goal}分" if s >= goal * 60
                    else f" / 目标{goal}分")
        self.study_lbl.configure(text=txt)
        # 各项目分得的时长:卡片标题条右上角
        for key, card in getattr(self, "_cards", {}).items():
            lbl = getattr(card, "study_lbl", None)
            if lbl is None:
                continue
            try:
                v = data_api.study_view_seconds(self.data, selected, key=key)
                name = next((sec['name'] for sec in self.data.get('sections',[]) if sec['key']==key), '')
                if pending and focus.subject_dropdown.get() == name:
                    v += pending
                lbl.configure(text=f"📖 {data_api.format_hms(v)}")
            except Exception:
                pass

    def _open_activity(self):
        """打开学习活动小窗(非模态):开始计时时调用,已存在只同步状态。"""
        if self.activity_dlg is not None and self.activity_dlg.winfo_exists():
            self._sync_activity_state()
            return
        self.activity_dlg = ActivityDialog(self)

    def _sync_activity_state(self):
        """活动小窗跟随计时状态:运行中"去干什么了"禁写,停止后开放。"""
        dlg = getattr(self, "activity_dlg", None)
        if dlg is not None and dlg.winfo_exists():
            dlg.sync_state(self._study_running)

    def _finish_activity(self):
        """🏁 结束项目:"在干什么"以完成态落进当天卡片(带起止时间),
        "去干什么了"按约定不保存;计时若仍在跑先停表落盘,活动状态清零。"""
        dlg = getattr(self, "activity_dlg", None)
        doing = ""
        if dlg is not None and dlg.winfo_exists():
            doing = dlg.get_doing().strip()
        if not doing:  # 小窗被收起过的场合:用暂存草稿兜底
            doing = (self._activity_doing or "").strip()
        if self._study_running:
            self.toggle_study_timer()
        if doing:
            secs = self.data["sections"] or []
            key = self._study_key
            if not key or key not in {s.get("key") for s in secs}:
                key = secs[0]["key"] if secs else None  # 无归属落第一个分类
            if key:
                # 跨零点的前一天开始时间与今天的完成时间拼不成区间,不写开始时间
                start = self._activity_started if \
                    self._activity_start_date == dt.date.today().isoformat() else ""
                data_api.add_done_task(self.data, dt.date.today().isoformat(),
                                       key, doing, start_at=start)
                data_api.save_data(self.data)
                self.render_cards(only_key=key)
                try:
                    sound_api.play_done(self.data)  # 与完成任务/番茄专注一致
                except Exception:
                    pass
                if getattr(self, "float_window", None) is not None \
                        and self.float_window.winfo_exists():
                    self.float_window.refresh()
        self._activity_doing = self._activity_away = ""
        self._activity_started = self._activity_start_date = None
        if dlg is not None and dlg.winfo_exists():
            dlg.destroy()
        self.activity_dlg = None

    def destroy(self):
        """退出前取消所有挂起定时器,避免销毁后仍触发(bgerror 噪音)。

        除了本类自己的周期任务,customtkinter 的 DPI 检查/标题栏图标循环
        定时器在控件销毁后也会照常触发(库已知问题),统一清空。"""
        panel = getattr(self, "_workspace_panel", None)
        if panel and panel.winfo_exists():
            panel.destroy()
        if self._study_running:  # 运行中的学习计时先把残余时长落盘
            self._study_running = False
            try:
                self._study_flush()
                self._flush_seg()  # 本段学习时间写进时间段日志
            except Exception:
                pass
        for name in ("_cdw_job", "_ach_job", "_rem_after", "_bg_job",
                     "_bg_resize_job", "_study_job"):
            job = getattr(self, name, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, name, None)
        try:
            # 只在 Tcl 层取消定时器:after_cancel 还会删回调命令注册,
            # 会碰坏子控件 destroy 时自己的 deletecommand 流程
            for aid in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", str(aid))
        except Exception:
            pass
        super().destroy()

    def _build_ui(self):
        """构建UI(Claude Desktop 式:左侧导航栏 + 右侧内容区)。"""
        # ── 左侧导航栏 ──
        side = ctk.CTkFrame(self, fg_color=T.BG_LIGHT, corner_radius=0, width=178)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        bottom = ctk.CTkFrame(side, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=10, pady=8)
        ctk.CTkButton(
            bottom, text="📌 置顶", anchor="w", height=32, corner_radius=8,
            fg_color="transparent", hover_color=T.HOVER_BG,
            text_color=T.TEXT, font=(T.FONT, 12),
            command=self.toggle_pin).pack(fill="x", pady=1)
        ctk.CTkButton(
            bottom, text="🎨 主题 / 字体", anchor="w", height=32, corner_radius=8,
            fg_color="transparent", hover_color=T.HOVER_BG,
            text_color=T.TEXT, font=(T.FONT, 12),
            command=self._open_theme_menu).pack(fill="x", pady=1)

        ctk.CTkLabel(side, text="潼讯便签", font=(T.FONT, 17, "bold"),
                     text_color=T.TEXT).pack(anchor="w", padx=20, pady=(16, 0))
        ctk.CTkLabel(side, text="考研加油 💪", font=(T.FONT, 10),
                     text_color=T.SUBTLE).pack(anchor="w", padx=20, pady=(2, 4))
        ctk.CTkButton(  # 新建分类:侧栏唯一实心强调按钮
            side, text="＋ 新建分类", height=36, corner_radius=8,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT, text_color="#FFFFFF",
            font=(T.FONT, 12, "bold"),
            command=self.add_section).pack(fill="x", padx=14, pady=(4, 0))

        ctk.CTkButton(side, text="完整工具箱  →", height=34, corner_radius=8,
            fg_color=T.PANEL2, hover_color=T.HOVER_BG, text_color=T.TEXT,
            font=(T.FONT, 12, "bold"), command=self._open_full_tools).pack(fill="x", padx=14, pady=8)
        nav_scroll = ctk.CTkScrollableFrame(side, fg_color="transparent", corner_radius=0)
        nav_scroll.pack(fill="both", expand=True)

        def nav(text, cmd):
            ctk.CTkButton(
                nav_scroll, text=text, anchor="w", height=32, corner_radius=8,
                fg_color="transparent", hover_color=T.HOVER_BG,
                text_color=T.TEXT, font=(T.FONT, 12),
                command=cmd).pack(fill="x", padx=10, pady=1)

        def cap(t):
            ctk.CTkLabel(nav_scroll, text=t, font=(T.FONT, 10), text_color=T.SUBTLE,
                         anchor="w").pack(fill="x", padx=20, pady=(10, 2))

        cap("记 录")
        nav("📅 日历", self.show_calendar)
        nav("🔁 长期日程", self.show_schedules)
        nav("🎯 主要项目", self.show_majors)
        nav("⏰ 提醒", self.show_reminders)
        nav("🛏 起居记录", lambda: SleepDialog(self))
        cap("工 具")
        def _open_ai():
            from ui.ai_assistant_dialog import AIAssistantDialog
            AIAssistantDialog(self, self.data)

        def _open_ai_settings():
            from ui.ai_settings_dialog import AISettingsDialog
            AISettingsDialog(self, self.data)

        nav("🤖 AI 考研助教", _open_ai)
        nav("🔍 搜索", lambda: SearchDialog(self))
        nav("📊 统计", lambda: StatsDialog(self))
        nav("🍅 专注工作台", lambda: self._open_workspace_page("focus"))
        nav("⏱ 测试计时", lambda: TestTimerDialog(self))
        nav("🗑 回收站", lambda: TrashDialog(self))
        nav("🗒 悬浮窗", self.toggle_float)
        nav("📋 复制今日清单", self.copy_day_text)
        cap("数 据")
        nav("⚙️ 模型设置", _open_ai_settings)
        nav("☁ 同步", lambda: CloudDialog(self))
        nav("✨ 2.0 新界面", self.switch_to_modern_ui)
        nav("📤 导出 Excel", self.export_excel)
        nav("📥 导入任务表", self.import_table)
        nav("📁 数据文件夹", lambda: os.startfile(data_api.DATA_DIR))
        # 侧栏与内容的分隔线
        ctk.CTkFrame(self, fg_color=T.LINE, corner_radius=0,
                     width=1).pack(side="left", fill="y")

        # ── 右侧内容区 ──
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.pack(side="left", fill="both", expand=True)
        top = ctk.CTkFrame(content, fg_color="transparent", height=116)
        top.pack(fill="x")
        top.pack_propagate(False)
        self._top_bar = top  # 背景图开启时顶栏也铺同一张混合图

        nav = ctk.CTkFrame(top, fg_color="transparent")
        nav.pack(side="top", anchor="w", padx=22, pady=(10, 2))

        ctk.CTkButton(
            nav, text="‹", width=40, height=40, corner_radius=10,
            fg_color=T.PANEL2, hover_color=T.BTN_HOVER, text_color=T.TEXT,
            font=("Arial", 18, "bold"),
            command=lambda: self.shift_day(-1)
        ).pack(side="left", padx=2)

        self.date_label = ctk.CTkLabel(
            nav, text="", font=(T.FONT, 18, "bold"),
            text_color=T.TEXT, width=200
        )
        self.date_label.pack(side="left", padx=12)

        ctk.CTkButton(
            nav, text="›", width=40, height=40, corner_radius=10,
            fg_color=T.PANEL2, hover_color=T.BTN_HOVER, text_color=T.TEXT,
            font=("Arial", 18, "bold"),
            command=lambda: self.shift_day(1)
        ).pack(side="left", padx=2)

        ctk.CTkButton(
            nav, text="今天", width=66, height=40, corner_radius=10,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT, text_color="#FFFFFF",
            font=(T.FONT, 13, "bold"),            command=lambda: self.jump(dt.date.today().isoformat())
        ).pack(side="left", padx=10)

        self.count_lbl = ctk.CTkLabel(nav, text="", font=(T.FONT, 14, "bold"))
        self.count_lbl.pack(side="left", padx=6)
        # 倒计时徽章可点:有考研日=开关桌面挂件,没有=先设置日期(与注释意图一致)
        self.count_lbl.configure(cursor="hand2")
        self.count_lbl.bind(
            "<Button-1>",
            lambda e: self.toggle_countdown_widget() if self._countdown_text()
            else self.set_exam_countdown())

        # ── 今日学习计时(顶栏右侧;只有开始/暂停,累计时长按自然日落盘) ──
        timer = ctk.CTkFrame(top, fg_color="transparent")
        timer.pack(side="bottom", anchor="e", padx=(6, 18), pady=(2, 8))
        self.study_lbl = ctk.CTkLabel(timer, text="", font=(T.FONT, 14, "bold"),
                                      text_color=T.TEXT)
        self.study_lbl.pack(side="left", padx=(0, 8))
        self.study_lbl.configure(cursor="hand2")
        self.study_lbl.bind("<Button-1>", lambda e: self._set_study_goal())
        self.study_btn = ctk.CTkButton(
            timer, text="▶ 开始", width=78, height=36, corner_radius=8,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT, text_color="#FFFFFF",
            font=(T.FONT, 12, "bold"), command=self.toggle_study_timer)
        self.study_btn.pack(side="left")
        # 项目分摊选择器:计时中可随时切换,各项目分得的时长记在其卡片右上角
        self.study_key_btn = ctk.CTkButton(
            timer, text="🗂", width=56, height=36, corner_radius=8,
            fg_color=T.PANEL2, text_color=T.TEXT, hover_color=T.BTN_HOVER,
            font=(T.FONT, 13), command=self._open_study_key_menu)
        self.study_key_btn.pack(side="left", padx=(8, 0))
        # 整树重建(换主题/换字体)后恢复运行中状态与归属显示,
        # 否则按钮显示"开始"而计时仍在跑,再点一下会误执行暂停
        if getattr(self, "_study_running", False):
            self.study_btn.configure(text="⏸ 暂停", fg_color=T.PANEL2,
                                     text_color=T.TEXT, hover_color=T.BTN_HOVER)
        self._study_paint()

        from ui.components.day_plan import DayPlan
        self.day_plan = DayPlan(content, self.data, self.current)
        self.day_plan.pack(fill="x", padx=16, pady=(0, 8))
        controls = ctk.CTkFrame(content, fg_color="transparent")
        controls.pack(fill="x", padx=18, pady=(0, 4))
        ctk.CTkLabel(controls, text="本日任务", font=(T.FONT, 13, "bold"), text_color=T.TEXT).pack(side="left")
        self._status_switch = ctk.CTkSegmentedButton(controls, values=["全部", "待办", "完成"],
            height=28, width=180, font=(T.FONT, 11), command=self._set_status_filter)
        self._status_switch.set(self._status_filter)
        self._status_switch.pack(side="right")
        self.scroll = ctk.CTkScrollableFrame(content, fg_color=T.BG, corner_radius=0)
        self.scroll.pack(fill="both", expand=True)
        _cv = getattr(self.scroll, "_parent_canvas", None)
        if _cv is not None:
            # add='+':不能覆盖 ctk 自己的 <Configure> 处理器
            # (它负责让内部帧宽度跟随画布,覆盖了会导致卡片挤在左侧)
            _cv.bind("<Configure>", self._on_canvas_resize, add="+")

        self.update_date_display()
        self.render_cards()

    def render_cards(self, only_key=None):
        """渲染卡片。only_key:单卡操作(添加/勾选/删除)只增量刷新该分类,
        其余卡片的任务行与底图原地不动,不再整窗重画。"""
        if getattr(self, 'day_plan', None) and self.day_plan.winfo_exists():
            self.day_plan.current_date = self.current
            self.day_plan.refresh()
        # 首次渲染或日期切换时才重建
        if not hasattr(self, '_cards') or self._last_date != self.current:
            self._cards = {}
            self._freq_menus = {}
            self._last_date = self.current

            for w in self.scroll.winfo_children():
                w.destroy()

            first = None
            for i, sec in enumerate(self.data["sections"]):
                items = self._visible_items(sec["key"])
                card = self._create_card(sec, items)
                row, col = divmod(i, 2)
                card.grid(row=row, column=col, padx=15, pady=15, sticky="nsew")
                self._cards[sec["key"]] = card
                if first is None:
                    first = card

            if first is None:
                # sections 为空(异常云恢复/手改数据):渲染空态后直接返回,
                # 否则 first.master 对 None 取属性,此后每次刷新都崩(QA 待办)
                empty = ctk.CTkLabel(
                    self.scroll, text="暂无分类:请从回收站恢复或重新添加项目",
                    font=(T.FONT, 13), text_color=T.SUBTLE)
                empty.grid(row=0, column=0, padx=20, pady=30)
                self._cards = {}
                self._last_date = self.current
                return

            # 列宽随窗口伸展:必须配在卡片真实的父帧上
            # (CTkScrollableFrame 会把子件重定向到内部帧,配在外壳上无效 → 卡片挤在左侧)
            inner = first.master
            for col in (0, 1):
                inner.grid_columnconfigure(col, weight=1, uniform="card")
        else:
            # 只更新数据，不重建UI
            if only_key is not None and only_key not in self._cards:
                only_key = None  # 未知键退回全量,绝不漏刷
            self._update_cards(only_key)

        # 刷新悬浮窗
        if self.float_window and self.float_window.winfo_exists():
            self.float_window.refresh()

        # 卡片底图/窗口背景图依赖布局后的实际尺寸,延迟渲染
        if getattr(self, "_bg_job", None):
            self.after_cancel(self._bg_job)
        self._bg_job = self.after(80, self.refresh_bg)

    def _update_cards(self, only_key=None):
        """增量更新卡片内容，不重建UI;only_key 给定时只更新该分类卡片
        (单卡操作不必把其他卡片的任务行全部拆了重建)。"""
        for sec in self.data["sections"]:
            if only_key is not None and sec["key"] != only_key:
                continue
            if sec["key"] not in self._cards:
                continue

            card = self._cards[sec["key"]]
            items = self._visible_items(sec["key"])

            # 更新标题统计(含长期日程)——用存好的引用,不按序号猜
            done = sum(1 for it in items if it["done"])
            card.stat_lbl.configure(text=f"{done}/{len(items)}")
            card.prog.set(done / len(items) if items else 0)

            # 更新任务区域(保留卡片底图标签)
            task_area = card.winfo_children()[1]
            for w in task_area.winfo_children():
                if w is getattr(card, "_body_lbl", None):
                    continue
                w.destroy()

            if not items:
                _kw = self._filter.get(sec["key"])
                empty_txt = (f"🔍 无匹配『{_kw}』" if _kw else "✨ 暂无待办")
                empty = ctk.CTkLabel(
                    task_area, text=empty_txt,
                    text_color=T.SUBTLE, font=(T.FONT, 11)
                )
                empty.pack(pady=15)
                if not _kw:  # 筛选态不显示每日一句
                    self._quote_row(task_area)
            else:
                for it in items:
                    self._create_task(task_area, sec["key"], it).pack(fill="x", pady=3)

    def _create_card(self, section, items):
        """创建卡片(items = 普通任务 + 长期日程统一视图)。

        标题栏使用项目颜色:换色一眼可见;点标题栏直接换色。"""
        card = ctk.CTkFrame(
            self.scroll, fg_color=T.PANEL,
            corner_radius=16, border_width=1, border_color=T.LINE_LIGHT
        )

        sec_color = section.get("color") or "#FFD166"
        # 标题条:完整主题可指定向白混合成粉彩(浅色主题),深色主题保持原色
        blend = getattr(T, "CARD_HEADER_BLEND", 0.0)
        if blend > 0:
            header_bg = T.lerp_hex(sec_color, "#FFFFFF", blend)
            tcol = (T.lerp_hex(sec_color, "#3D3929", 0.72)
                    if getattr(T, "HEADER_TEXT_DARK", False) else text_on(sec_color))
        else:
            header_bg, tcol = sec_color, text_on(sec_color)

        # 标题(粉彩/原色条 + 自适应文字色)
        header = ctk.CTkFrame(card, fg_color=header_bg, corner_radius=14, height=50)
        header.pack(fill="x", padx=4, pady=4)
        header.pack_propagate(False)

        done = sum(1 for it in items if it["done"])
        kw = self._filter.get(section["key"], "")
        name_lbl = ctk.CTkLabel(
            header, text=f"🎨 {section['name']}" + (f"  🔍{kw}" if kw else ""),
            font=(T.FONT, 15, "bold"), text_color=tcol, cursor="hand2"
        )
        name_lbl.pack(side="left", padx=16)
        name_lbl.bind("<Button-1>", lambda e, s=section: self.change_color(s))

        # 右上角:该项目今日分得的学习时长(顶栏全局计时切换归属;无分摊则不显示文字)
        study_lbl = ctk.CTkLabel(header, text="", font=(T.FONT, 11, "bold"),
                                 text_color=tcol)
        study_lbl.pack(side="right", padx=(0, 10))

        stat_lbl = ctk.CTkLabel(
            header, text=f"{done}/{len(items)}",
            font=(T.FONT, 12), text_color=tcol
        )
        stat_lbl.pack(side="right", padx=(0, 10))

        # 标题条底部迷你进度条:随完成度填充,增量刷新同步。
        # 填充色:深色主题沿用标题文字色(白,高对比);浅色粉彩标题下
        # 文字色是深墨,满进度会成一条黑带(2026-09-15 用户报告),
        # 改用项目色向深色靠拢 50%,与粉彩标题同族且可辨。
        prog_col = (T.lerp_hex(sec_color, "#3D3929", 0.5) if blend > 0
                    else tcol)
        prog = ctk.CTkProgressBar(header, height=6, corner_radius=0,
                                  fg_color=T.PANEL2, progress_color=prog_col)
        prog.set(done / len(items) if items else 0)
        prog.place(x=0, rely=1.0, anchor="sw", relwidth=1.0)
        card.prog = prog

        ctk.CTkButton(  # ⋮ 项目菜单:重命名/换颜色/删除
            header, text="⋮", width=30, height=30, corner_radius=8,
            fg_color="transparent", hover_color=T.BTN_HOVER, text_color=tcol,
            font=("Arial", 16, "bold"),
            command=lambda: self._open_section_menu(section, header)
        ).pack(side="right")

        # 点标题空白处也能换色;右键打开项目菜单
        header.bind("<Button-1>", lambda e, s=section: self.change_color(s))
        header.bind("<Button-3>", lambda e, s=section, w=header: self._open_section_menu(s, w))

        # 存引用:增量刷新直接更新,不再按子控件序号猜
        card.name_lbl = name_lbl
        card.stat_lbl = stat_lbl
        card.study_lbl = study_lbl
        try:  # 初值:该分类今日已分得的时长
            v0 = data_api.study_view_seconds(self.data, self.current,
                                             key=section["key"])
            study_lbl.configure(text=f"📖 {data_api.format_hms(v0)}")
        except Exception:
            pass

        # 任务
        task_area = ctk.CTkFrame(card, fg_color="transparent")
        task_area.pack(fill="both", expand=True, padx=12, pady=8)

        if not items:
            empty_txt = (f"🔍 无匹配『{kw}』" if kw else "✨ 暂无待办")
            ctk.CTkLabel(
                task_area, text=empty_txt,
                text_color=T.SUBTLE, font=(T.FONT, 11)
            ).pack(pady=15)
            if not kw:
                self._quote_row(task_area)
        else:
            for it in items:
                self._create_task(task_area, section["key"], it).pack(fill="x", pady=3)

        # 添加
        add_frame = ctk.CTkFrame(card, fg_color="transparent", height=50)
        add_frame.pack(fill="x", padx=12, pady=12)
        add_frame.pack_propagate(False)

        # 存引用供折叠/展开使用;已折叠的卡片只留标题条
        card.task_area = task_area
        card.add_frame = add_frame
        if section["key"] in self._collapsed:
            task_area.pack_forget()
            add_frame.pack_forget()

        entry = ctk.CTkEntry(
            add_frame, placeholder_text="添加新任务...",
            fg_color=T.FIELD, border_color=T.LINE, corner_radius=10, height=40
        )
        entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        freq = ctk.CTkOptionMenu(
            add_frame, width=88, height=40, corner_radius=10,
            values=["仅今天", "每天", "每周", "每月"],
            fg_color=T.PANEL2, button_color=T.ACCENT, button_hover_color=T.ACCENT_LIGHT,
            dropdown_fg_color=T.PANEL2, text_color=T.TEXT, dropdown_text_color=T.TEXT,
            font=(T.FONT, 12)
        )
        freq.set("仅今天")
        freq.pack(side="left", padx=(0, 10))
        self._freq_menus[section["key"]] = freq

        btn = ctk.CTkButton(
            add_frame, text="添加", width=70, height=40, corner_radius=10,
            fg_color=T.ACCENT, hover_color=T.ACCENT_LIGHT,
            command=lambda: self._add_task(section["key"], entry, freq.get())
        )
        btn.pack(side="left")

        entry.bind("<Return>", lambda e: self._add_task(section["key"], entry, freq.get()))

        return card

    def _create_task(self, parent, key, item):
        """创建任务/日程行(统一视图)。"""
        row = ctk.CTkFrame(parent, fg_color=T.HOVER_BG, corner_radius=8, height=42)

        done = item["done"]
        is_sched = item["kind"] == "schedule"

        def toggle():
            if is_sched:
                self._toggle_schedule_flow(item["sid"], done)
            else:
                self._toggle_task_flow(key, item["idx"], done)

        def remove():
            if is_sched:
                self._delete_schedule(item["sid"], item["text"])
            else:
                self._delete_task(key, item["idx"])

        def edit_time():
            if is_sched:
                self._edit_schedule_time(item["sid"], item.get("done_at", ""))
            else:
                self._edit_task_time(key, item["idx"], item.get("done_at", ""),
                                     item.get("start_at", ""))

        def toggle_pin():
            tasks = data_api.get_day(self.data, self.current).get(key) or []
            if 0 <= item["idx"] < len(tasks):
                tasks[item["idx"]]["pinned"] = not tasks[item["idx"]].get("pinned")
                data_api.save_data(self.data)
                self.render_cards(key)

        def edit_due():
            self.set_due_time(key, item["idx"], item.get("due", ""))

        overdue = (not done and not is_sched
                   and self.current == dt.date.today().isoformat()
                   and data_api.is_overdue(item))

        def edit_note():
            if is_sched:
                self._edit_schedule_note(item["sid"], item.get("note", ""))
            else:
                self._edit_task_note(key, item["idx"], item.get("note", ""))

        cb = ctk.CTkCheckBox(
            row, text="", width=24, height=24,
            fg_color=T.GOOD, hover_color=T.GOOD_LIGHT, corner_radius=12,
            command=toggle
        )
        if done:
            cb.select()
        cb.pack(side="left", padx=10)

        text = item["text"]
        if is_sched:
            text = "🔁 " + text
        if done:
            text = ''.join([c + '̶' for c in text])

        t_lbl = ctk.CTkLabel(
            row, text=text,
            text_color=T.DONE_C if done else (T.DANGER if overdue else T.TEXT),
            font=(T.FONT, 12), anchor="w"
        )
        if not is_sched:  # 双击编辑任务文本(日程文本影响所有日期,仍走删除重建)
            t_lbl.configure(cursor="hand2")
            t_lbl.bind("<Double-Button-1>",
                       lambda e, k=key, i=item["idx"], old=item["text"]:
                       self._edit_task_text(k, i, old))
        t_lbl.pack(side="left", fill="x", expand=True, padx=8)
        # 悬停显示备注气泡(有备注的任务/日程;实时读,改备注立即生效)
        t_lbl._note_tip = _bind_note_tooltip(
            t_lbl, lambda it=item: it.get("note"))

        if overdue:  # 逾期标记
            ctk.CTkLabel(row, text="已逾期", text_color=T.DANGER,
                         font=(T.FONT, 10, "bold")).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            row, text="×", width=30, height=30, corner_radius=8,
            fg_color="transparent", hover_color=T.DANGER, text_color=T.SUBTLE,
            command=remove
        ).pack(side="right", padx=8)

        if not is_sched:  # 截止时间:任务可设当天 HH:MM,逾期红显
            ctk.CTkButton(
                row, text="⏰" + (item.get("due", "") or ""), width=64, height=26,
                corner_radius=6, fg_color="transparent", hover_color=T.PANEL2,
                text_color=T.DANGER if overdue else T.SUBTLE,
                font=(T.FONT, 10), command=edit_due
            ).pack(side="right", padx=(0, 2))

        if not is_sched:  # 置顶:任务可钉在卡片最前
            ctk.CTkButton(
                row, text="📌" if item.get("pinned") else "📍", width=30, height=26,
                corner_radius=6, fg_color="transparent", hover_color=T.PANEL2,
                text_color=T.WARNING if item.get("pinned") else T.SUBTLE,
                font=(T.FONT, 11), command=toggle_pin
            ).pack(side="right", padx=(0, 2))

        if done:  # 备注按钮:完成后可添加/编辑备注
            ctk.CTkButton(
                row, text="📝", width=36, height=26, corner_radius=6,
                fg_color="transparent", hover_color=T.PANEL2, text_color=T.SUBTLE,
                font=(T.FONT, 12), command=edit_note
            ).pack(side="right", padx=(0, 2))

        if (done and not is_sched and item.get("est")
                and item.get("start_at") and item.get("done_at")):
            # 预估 vs 实际:跨零点按次日完成归算;同分钟完成不显示
            s_m = data_api._hm_minutes(item["start_at"])
            e_m = data_api._hm_minutes(item["done_at"])
            if s_m is not None and e_m is not None:
                mins = (e_m - s_m) % (24 * 60)
                if mins > 0:
                    over = mins > item["est"]
                    ctk.CTkLabel(
                        row, text=(f"预估{item['est']}分 实际{mins}分"
                                   + (" ⏳超时" if over else " ✅")),
                        text_color=T.DANGER if over else T.GOOD,
                        font=(T.FONT, 10)).pack(side="right", padx=(0, 4))

        if done and item.get("done_at"):  # 完成时间徽标(有开始时间显示区间),点击可修改
            rng = (f"{item['start_at']}-{item['done_at']}"
                   if item.get("start_at") else item["done_at"])
            ctk.CTkButton(
                row, text=f"⏱{rng}", width=96, height=26, corner_radius=6,
                fg_color="transparent", hover_color=T.PANEL2, text_color=T.SUBTLE,
                font=(T.FONT, 11), command=edit_time
            ).pack(side="right", padx=(0, 2))

        if done and item.get("note"):  # 备注独占一行,显示在任务文字下方
            ctk.CTkLabel(
                row, text=f"📝 {item['note']}",
                text_color=T.SUBTLE, font=(T.FONT, 10),
                wraplength=380, justify="left", anchor="w"
            ).pack(side="bottom", anchor="w", padx=(44, 90), pady=(0, 6))

        return row

    def _add_task(self, key, entry, freq_name="仅今天"):
        """添加:仅今天=普通任务;每天/每周=长期日程(选起止日期)。
        支持 @分类 自动归类、#HH:MM 设当天截止、`任务 *` 置顶、`任务 ~45` 预估
        (解析统一走 core/data.parse_task_input,与 modern2/jimi 三代共用)。"""
        text = entry.get().strip()
        if not text:
            return
        p = data_api.parse_task_input(text, self.data["sections"], key)
        text, target_key, due = p["text"], p["key"], p["due"]
        pinned, est = p["pinned"], p["est"]
        if not text:
            return
        if freq_name == "仅今天":
            data_api.add_task(self.data, self.current, target_key, text)
            tasks = data_api.get_day(self.data, self.current).get(target_key) or []
            if due:
                tasks[-1]["due"] = due
            if pinned:
                tasks[-1]["pinned"] = True
            if est:
                tasks[-1]["est"] = est
            data_api.save_data(self.data)
            entry.delete(0, "end")
            self.render_cards(target_key)
            return
        dlg = QuickScheduleDialog(self, freq_name, text)
        res = dlg.get_result()
        if not res:
            return  # 取消 → 保留输入内容,可重选频率
        if data_api.add_schedule_from_task(self.data, p, freq_name, res["start"], res["end"]) is None:
            return
        data_api.save_data(self.data)
        entry.delete(0, "end")
        self.render_cards(target_key)

    def _toggle_task(self, key, idx):
        """切换。"""
        data_api.toggle_task(self.data, self.current, key, idx)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _delete_task(self, key, idx):
        """删除(先进回收站,可恢复)。"""
        tasks = data_api.get_day(self.data, self.current).get(key) or []
        if 0 <= idx < len(tasks):
            data_api.push_trash(self.data, self.current, key, "task", dict(tasks[idx]))
        data_api.delete_task(self.data, self.current, key, idx)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _edit_task_text(self, key, idx, cur):
        """双击任务文本编辑内容;清空或未改动则不动。"""
        v = simpledialog.askstring("编辑任务", "任务内容:", initialvalue=cur, parent=self)
        if v is None:
            return
        v = v.strip()
        if not v or v == cur:
            return
        data_api.edit_task(self.data, self.current, key, idx, v)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _toggle_schedule(self, sid):
        """勾选/取消长期日程(按日记录,互不影响其他天)。"""
        data_api.toggle_schedule(self.data, sid, self.current)
        data_api.save_data(self.data)
        self.render_cards()

    # ── 完成时间/备注流程 ──
    def _ask_completion(self, prefill_time="", start_prefill="", show_start=True):
        """弹完成时间+备注窗;返回 (时间, 备注, 开始时间) 或 None(取消)。"""
        dlg = DoneTimeDialog(self, "完成时间", prefill_time,
                             start_prefill=start_prefill, show_start=show_start)
        t = dlg.get_result()
        if t is None:
            return None
        return t, dlg.note, dlg.start_result

    def _toggle_task_flow(self, key, idx, was_done):
        if was_done:  # 取消完成 → 直接翻回,时间与备注一并清除
            self._toggle_task(key, idx)
            return
        res = self._ask_completion()
        if res is None:  # 取消 → 恢复勾选框视觉
            self.render_cards(key)
            return
        t, note, start = res
        data_api.toggle_task(self.data, self.current, key, idx, t, note,
                             start_at=start)
        data_api.save_data(self.data)
        self.render_cards(key)
        sound_api.play_done(self.data)
        self._check_celebrate()
        self._check_achievements()

    def _toggle_schedule_flow(self, sid, was_done):
        if was_done:
            self._toggle_schedule(sid)
            return
        res = self._ask_completion(show_start=False)  # 长期日程只记结束时间
        if res is None:
            self.render_cards()
            return
        t, note, _ = res
        data_api.toggle_schedule(self.data, sid, self.current, t, note)
        data_api.save_data(self.data)
        self.render_cards()
        sound_api.play_done(self.data)
        self._check_celebrate()
        self._check_achievements()

    def _check_achievements(self):
        """新达成的成就弹一次提示(settings 记录已提醒过的)。

        差异计算/标记已下沉 core(夜班2 dev26 换用,语义一致)。"""
        newly = data_api.new_achievements(self.data)
        if not newly:
            return
        data_api.mark_achievements_toasted(self.data, [a[0] for a in newly])
        data_api.save_data(self.data)
        lines = "\n".join(f"{a[1]} {a[2]} — {a[3]}" for a in newly)
        messagebox.showinfo("🏆 成就达成", lines, parent=self)

    def _check_celebrate(self):
        """当天任务全部完成(且当天有任务)时撒一次彩带,每天最多一次。

        判定/标记已下沉 core(should_celebrate/mark_celebrated),三代共用
        同一实现(夜班2 dev25 换用,语义与原内联版一致)。"""
        if not data_api.should_celebrate(self.data, self.current):
            return
        data_api.mark_celebrated(self.data, self.current)
        data_api.save_data(self.data)
        try:
            ConfettiBurst(self)
        except Exception:
            pass

    def _edit_task_note(self, key, idx, cur):
        dlg = NoteDialog(self, cur)
        res = dlg.get_result()
        if res is None:  # 取消不改动
            return
        data_api.set_task_note(self.data, self.current, key, idx, res)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _edit_schedule_note(self, sid, cur):
        dlg = NoteDialog(self, cur)
        res = dlg.get_result()
        if res is None:
            return
        data_api.set_schedule_note(self.data, sid, self.current, res)
        data_api.save_data(self.data)
        self.render_cards()

    def _ask_time(self, cur):
        """⏱ 徽标点击入口:弹窗修改完成时间,取消返回 None。"""
        return DoneTimeDialog(self, "完成时间", cur).get_result()

    def _edit_task_time(self, key, idx, cur, start=""):
        """⏱ 徽标编辑:结束+开始时间一并修改。"""
        dlg = DoneTimeDialog(self, "完成时间", cur, start_prefill=start)
        t = dlg.get_result()
        if t is None:
            return
        data_api.set_task_time(self.data, self.current, key, idx, t)
        data_api.set_task_start(self.data, self.current, key, idx,
                                dlg.start_result or None)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _edit_schedule_time(self, sid, cur):
        t = self._ask_time(cur)
        if t is None:
            return
        data_api.set_schedule_time(self.data, sid, self.current, t)
        data_api.save_data(self.data)
        self.render_cards()

    def _delete_schedule(self, sid, text):
        """删除整个长期日程(先进回收站,可恢复)。"""
        if not messagebox.askyesno(
                "删除长期日程", f"删除「{text}」?\n删除后它在所有日期都不再出现。"):
            return
        for s in data_api.get_schedules(self.data):
            if s["id"] == sid:
                data_api.push_trash(self.data, self.current,
                                    s.get("key", ""), "schedule", s)
                break
        data_api.delete_schedule(self.data, sid)
        data_api.save_data(self.data)
        self.render_cards()

    def show_schedules(self):
        """长期日程管理(新建/查看/删除)。"""
        ScheduleDialog(self)

    def show_majors(self):
        """主要项目管理(大项目→小项,勾掉自动转主页)。"""
        MajorProjectsWindow(self)

    def show_reminders(self):
        """定时提醒管理。"""
        RemindDialog(self)

    # ── 主题与背景图 ──
    def set_theme(self, colors):
        s = self.data["settings"]
        for key, value in zip(T.THEME_KEYS, colors):
            s[key] = value
        data_api.save_data(self.data)
        T.apply_theme(s)
        self._rebuild_ui()  # 渐变换色也整树重建,立即生效

    def custom_theme(self):
        c = colorchooser.askcolor(color=T.HEAD_C1,
                                  title="挑一个主题色(渐变自动生成)", parent=self)
        if not c or not c[1]:
            return
        hexc = c[1].upper()
        if len(hexc) != 7 or not hexc.startswith("#"):
            return
        self.set_theme((T.lerp_hex(hexc, "#000000", 0.45), hexc,
                        hexc, T.lerp_hex(hexc, "#FFFFFF", 0.45),
                        T.lerp_hex(hexc, "#000000", 0.3), T.lerp_hex(hexc, "#FFFFFF", 0.2)))

    def _open_theme_menu(self, e=None):
        menu = tk.Menu(self, tearoff=0, font=(T.FONT, 9),
                       bg=T.PANEL2, fg=T.TEXT, activebackground=T.ACCENT,
                       activeforeground="#FFFFFF")
        # 顶层主题选择：基米 vs 经典
        menu.add_command(label="✨ 切换至主题「基米」(新一代工作区)", command=self._switch_to_jimi)
        menu.add_command(label="🤖 模型设置 (管理 AI 供应商)...", command=self._open_ai_settings)
        menu.add_separator()

        # 原有全部色板收归到「经典」次级下拉菜单中
        full = tk.Menu(menu, tearoff=0, font=(T.FONT, 9),
                       bg=T.PANEL2, fg=T.TEXT, activebackground=T.ACCENT,
                       activeforeground="#FFFFFF")
        for name in themes_api.THEMES:
            mark = " ✔" if name == self.data["settings"].get("theme_name") else ""
            full.add_command(label=f"{name}{mark}",
                             command=lambda n=name: self.set_full_theme(n))
        menu.add_cascade(label="🎨 主题「经典」(全部 30 款色板)", menu=full)
        # 更换字体(Word 式:列出本机全部已装字体,超长菜单自动分列)
        import tkinter.font as tkfont
        fmenu = tk.Menu(menu, tearoff=0, font=(T.FONT, 9),
                        bg=T.PANEL2, fg=T.TEXT, activebackground=T.ACCENT,
                        activeforeground="#FFFFFF")
        cur_font = (self.data["settings"].get("font_family") or T.FONT).lstrip("@")
        for fam in sorted(set(tkfont.families(self)), key=str.lower):
            if fam.startswith("@"):  # @ 前缀是 Windows 竖排变体字体,选了字会躺倒
                continue
            mark = " ✔" if fam == cur_font else ""
            fmenu.add_command(label=f"{fam}{mark}",
                              command=lambda f=fam: self.set_font_family(f))
        menu.add_cascade(label="🔤 更换字体(点击即换)", menu=fmenu)
        menu.add_separator()
        cur_grad = tuple(self.data["settings"].get(k, "") for k in T.THEME_KEYS)
        for name, colors in T.THEME_PRESETS.items():
            mark = "✓ " if cur_grad == colors else "   "
            menu.add_command(label=f"{mark}{name}", command=lambda c=colors: self.set_theme(c))
        menu.add_separator()
        menu.add_command(label="自定义主题色...", command=self.custom_theme)
        menu.add_command(label="恢复默认紫色", command=lambda: self.set_theme(T.THEME_DEFAULTS))
        menu.add_separator()
        menu.add_command(label="考研倒计时设置...", command=self.set_exam_countdown)
        menu.add_command(label="背景/卡片图片...", command=lambda: BgDialog(self))
        # 按钮 command 触发时没有事件对象;右键事件才有
        if e is not None and getattr(e, "widget", None) is not None:
            btn = e.widget
            x, y = btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height()
        else:
            x, y = self.winfo_pointerx(), self.winfo_pointery()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _switch_to_jimi(self):
        """保存设置并切换至「基米」工作区:写盘 + _switch_ui_mode + 优雅退出,
        由 main.py 重启进入新界面。

        (2026-09-26 修复遗留缺陷:原实现销毁自身后在本回调里嵌套跑第二个
        mainloop——基米窗口一关,嵌套 mainloop 返回,外层 mainloop 也随
        销毁的窗口立即退出,进程直接终止、无法切回。现与 switch_to_modern_ui
        同范式。)"""
        self.data.setdefault("settings", {})["ui_mode"] = "jimi"
        data_api.save_data(self.data)
        self._switch_ui_mode = True  # mainloop 返回后由 main.py 重启进入 jimi
        self.destroy()

    def _open_ai_settings(self):
        """打开通用 AI 模型设置弹窗"""
        from ui.ai_settings_dialog import AISettingsDialog
        AISettingsDialog(self, self.data)

    def set_full_theme(self, name):
        """切换完整主题(ui/themes.py):整树换色,无需重启。"""
        s = self.data["settings"]
        s["theme_name"] = name
        for key in T.THEME_KEYS:  # 清掉手动渐变,让主题自己的渐变生效
            s.pop(key, None)
        data_api.save_data(self.data)
        T.apply_theme(s)
        ctk.set_appearance_mode(getattr(T, "MODE", "dark"))
        self._rebuild_ui()

    def set_font_family(self, fam):
        """切换界面字体(settings.font_family):整树重建,无需重启。"""
        s = self.data["settings"]
        s["font_family"] = fam
        data_api.save_data(self.data)
        T.apply_font(s)
        self._rebuild_ui()

    def _rebuild_ui(self):
        """换主题/字体后整树重建:主窗全部子控件、悬浮窗、倒计时挂件
        都按新配色/新字体重新创建,不重启应用。"""
        panel = getattr(self, "_workspace_panel", None)
        if panel and panel.winfo_exists():
            panel.destroy()
        from ui.theme import Theme as WorkspaceTheme
        workspace_theme=self.data['settings'].get('theme_name')
        WorkspaceTheme.set_theme(workspace_theme if workspace_theme in themes_api.THEMES else '深紫魅影')
        WorkspaceTheme.FONT_FAMILY = self.data['settings'].get('font_family') or T.FONT
        was_float = bool(self.float_window and self.float_window.winfo_exists())
        if was_float:
            self.float_window.destroy()
            self.float_window = None
        for w in self.winfo_children():
            w.destroy()
        self._cards = {}
        self._freq_menus = {}
        self._last_date = None
        self.configure(fg_color=T.BG)
        self._build_ui()
        self.refresh_bg()
        if self.cdw is not None and self.cdw.winfo_exists():
            self.cdw.destroy()
            self.cdw = CountdownWidget(self)
        if was_float:
            self.float_window = FloatWindow(self)

    def pick_card_image(self, sec):
        p = filedialog.askopenfilename(
            title=f"「{sec['name']}」卡片图片", parent=self,
            filetypes=[("图片", "*.jpg *.jpeg *.png *.bmp *.webp"), ("所有文件", "*.*")])
        if p:
            sec["card_img"] = p
            self._struct_change()

    def clear_card_image(self, sec):
        sec["card_img"] = None
        self._struct_change()

    def _on_canvas_resize(self, e=None):
        if getattr(self, "_bg_resize_job", None):
            self.after_cancel(self._bg_resize_job)
        self._bg_resize_job = self.after(300, self.refresh_bg)

    def refresh_bg(self):
        """渲染窗口背景图与卡片底图(依 settings,PIL 混合不透明度)。

        背景标签必须放进滚动内容帧(self.scroll 本体,卡片同层)并压到
        堆叠最底层。Tk 规定内嵌控件永远画在 canvas 图元之上,早先把
        图画在 canvas 上被不透明卡片整个盖住,所以一直显示不出来;
        也不要放 _parent_frame(外壳层),那里在 canvas 下面同样看不见。

        签名分两层:窗口级(背景图/顶栏图)与卡片级(每张卡自己的底图),
        哪层输入变了只重做哪层——最小化还原全部输入没变,直接返回
        (2026-09-15 黑屏修复);卡片里增删任务只有该卡长高,不再把整窗
        背景和全部卡片底图拆掉重做(2026-09-16 用户报告的整窗闪烁)。
        已有底图标签原地 configure 换图,不再先拆后建。"""
        s = self.data["settings"]

        def _alive(w):
            return bool(w is not None and w.winfo_exists())

        if self.state() == "iconic":  # 最小化中不折腾,还原时会再触发
            return

        # ---- 窗口级:背景图 + 顶栏图 ----
        sc_ok = self.scroll.winfo_exists()
        win_sig = (s.get("bg_img"), s.get("bg_fade"), T.BG,
                   max(self.scroll.winfo_width(), 400) if sc_ok else 0,
                   max(self.scroll.winfo_height(), 400) if sc_ok else 0,
                   _alive(getattr(self, "_bg_lbl", None)),
                   _alive(getattr(self, "_topbar_lbl", None)))
        if getattr(self, "_bg_sig", None) != win_sig:
            self._bg_sig = win_sig
            old = getattr(self, "_bg_lbl", None)
            if _alive(old):
                old.destroy()
            self._bg_lbl = None
            old_top = getattr(self, "_topbar_lbl", None)
            if _alive(old_top):
                old_top.destroy()
            self._topbar_lbl = None
            p = s.get("bg_img")
            if p and os.path.exists(p) and self.scroll.winfo_exists():
                try:
                    w = max(int(self.scroll.winfo_width()), 400)
                    h = max(int(self.scroll.winfo_height()), 400)
                    photo = _cover_blend(p, (w, h), T.BG, s.get("bg_fade", 70) / 100)
                    lbl = tk.Label(self.scroll, image=photo, bd=0, highlightthickness=0)
                    lbl.image = photo
                    lbl.place(x=0, y=0, relwidth=1, relheight=1)
                    lbl.lower()
                    self._bg_lbl = lbl
                except Exception:
                    pass
                # 顶栏铺同一张图(与顶栏底色混合),整窗一体
                top = getattr(self, "_top_bar", None)
                if top is not None and top.winfo_exists():
                    try:
                        tw = max(int(top.winfo_width()), 400)
                        th = max(int(top.winfo_height()), 40)
                        tphoto = _cover_blend(p, (tw, th), T.BG_LIGHT,
                                              s.get("bg_fade", 70) / 100 * 0.85)
                        tlbl = tk.Label(top, image=tphoto, bd=0, highlightthickness=0)
                        tlbl.image = tphoto
                        tlbl.place(x=0, y=0, relwidth=1, relheight=1)
                        tlbl.lower()
                        self._topbar_lbl = tlbl
                    except Exception:
                        pass

        # ---- 卡片级:谁的图/尺寸变了只重做谁,其余卡片底图原地不动 ----
        for sec in self.data["sections"]:
            card = self._cards.get(sec["key"])
            if card is None or not card.winfo_exists():
                continue
            ch = card.winfo_children()
            area = ch[1] if len(ch) >= 2 else None
            # 尺寸钳制与 _cover_blend 一致:还原窗口瞬间尺寸短暂抖动不误触发
            size = ((max(area.winfo_width(), 120), max(area.winfo_height(), 90))
                    if area is not None else None)
            csig = (sec.get("card_img"), s.get("card_img"), s.get("card_fade"),
                    T.PANEL, size, _alive(getattr(card, "_body_lbl", None)))
            if getattr(card, "_body_sig", None) == csig:
                continue
            card._body_sig = csig
            old_lbl = getattr(card, "_body_lbl", None)
            p = sec.get("card_img") or s.get("card_img")
            photo = None
            if p and os.path.exists(p) and area is not None:
                try:
                    photo = _cover_blend(p, size, T.PANEL, s.get("card_fade", 25) / 100)
                except Exception:
                    photo = None
            if photo is not None:
                if _alive(old_lbl):
                    # 原地换图:卡片长高/缩短时底图平滑过渡,不消失再出现
                    old_lbl.configure(image=photo)
                    old_lbl.image = photo
                    old_lbl.lower()
                else:
                    lbl = tk.Label(area, image=photo, bd=0, highlightthickness=0)
                    lbl.image = photo
                    lbl.place(relwidth=1, relheight=1)
                    lbl.lower()
                    card._body_lbl = lbl
            else:
                if _alive(old_lbl):
                    old_lbl.destroy()
                card._body_lbl = None

    def export_excel(self):
        """导出 Excel:长期日程清单 + 每日完成记录。"""
        path = filedialog.asksaveasfilename(
            title="导出 Excel", defaultextension=".xlsx",
            initialfile=f"潼讯便签_导出_{dt.date.today().isoformat()}.xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx")], parent=self)
        if not path:
            return
        try:
            importer_api.export_excel(self.data, path)
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入 Excel 出错:\n{exc}", parent=self)
            return
        if messagebox.askyesno("导出成功", f"已导出到:\n{path}\n\n现在打开所在文件夹吗?", parent=self):
            os.startfile(os.path.dirname(path))

    def import_table(self):
        """导入任务表(xlsx/csv):自动识别日期/时间/分类列,导入为主页任务。"""
        p = filedialog.askopenfilename(
            title="导入任务表(xlsx/csv)", parent=self,
            filetypes=[("表格", "*.xlsx *.xlsm *.csv"), ("所有文件", "*.*")])
        if not p:
            return
        try:
            headers, rows = importer_api.read_table(p)
            items = importer_api.normalize_import_rows(
                headers, rows, dt.date.fromisoformat(self.current),
                self.data["sections"])
        except Exception as exc:
            messagebox.showerror("导入失败", f"读取表格出错:\n{exc}", parent=self)
            return
        items = [it for it in items if it["content"]]
        if not items:
            messagebox.showinfo("导入结果", "表格里没有可导入的任务", parent=self)
            return
        if not messagebox.askyesno(
                "确认导入",
                f"识别到 {len(items)} 条任务,将导入便签(有日期列按日期分日,"
                "无分类列按关键词自动归类),继续?", parent=self):
            return
        for it in items:
            data_api.add_task(self.data, it["date"], it["key"], it["content"])
            if it["time"]:
                tasks = data_api.get_day(self.data, it["date"]).get(it["key"]) or []
                tasks[-1]["due"] = it["time"]
        data_api.save_data(self.data)
        self._struct_change()
        messagebox.showinfo("导入完成", f"已导入 {len(items)} 条任务", parent=self)

    def start_reminder_loop(self):
        """启动到点检查循环(每15秒),软件运行期间有效。"""
        self._rem_fired = {}
        self._daily_fired = None  # 每日固定提醒:记录已弹日期,次日自动重置
        self._rem_after = self.after(15000, self._check_reminders)

    def _check_reminders(self):
        try:
            now = data_api.now_hm()
            today = dt.date.today().isoformat()
            for r in data_api.get_reminders(self.data):
                if not r.get("enabled", True):
                    continue
                if r.get("time") == now and self._rem_fired.get(r["id"]) != today:
                    self._rem_fired[r["id"]] = today
                    try:
                        ReminderPopup(self, r)
                    except Exception:
                        pass
            # 每日固定提醒(如作息提醒):settings.daily_remind={time,text}
            dr = (self.data.get("settings") or {}).get("daily_remind") or {}
            if (isinstance(dr, dict) and dr.get("time") == now
                    and self._daily_fired != today):
                self._daily_fired = today
                try:
                    DailyRemindPopup(self, dr.get("time"), dr.get("text"))
                except Exception:
                    pass
        finally:
            if self.winfo_exists():
                self._rem_after = self.after(15000, self._check_reminders)

    def shift_day(self, n):
        """切换日期。"""
        d = dt.date.fromisoformat(self.current)
        d += dt.timedelta(days=n)
        self.jump(d.isoformat())

    def jump(self, date):
        """跳转。手动导航到历史/未来日期时关闭自动跟踪,跨零点不再拉回。"""
        self.current = date
        self._auto_today = date == dt.date.today().isoformat()
        if self._auto_today:
            self._ensure_routine()
        self.update_date_display()
        self.render_cards()
        self._study_paint()
        panel=getattr(self, '_workspace_panel', None)
        if panel and panel.winfo_exists():
            panel.sync_date(self.current)

    def _ensure_routine(self):
        """把每日例行模板补进今天(幂等);有补入即落盘。"""
        try:
            n = data_api.ensure_daily_routine(
                self.data, dt.date.today().isoformat())
        except Exception:
            return
        if n:
            data_api.save_data(self.data)

    def _midnight_watch(self):
        """跨零点巡检:应用运行中过了 0 点,把停在"今天"的视图自动翻到
        新的一天(否则新任务会误记到昨天,且与悬浮窗的真实今天矛盾)。
        每 30 秒检查一次;用户手动浏览其他日期时不打扰。
        try/finally 兜底:翻日分支内任何异常不得杀死巡检本身
        (挂机整夜的应用失去翻日保护 = 退化为"记到昨天")。"""
        try:
            if self.winfo_exists():
                today = dt.date.today().isoformat()
                if (self._study_running and self._study_last is not None
                        and dt.datetime.fromtimestamp(self._study_last).date().isoformat() != today):
                    self._study_flush()
                    self._study_last = self._key_last = time.time()
                if getattr(self, "_study_day", today) != today:
                    data_api.save_data(self.data)
                self._study_day = today
                if getattr(self, "_auto_today", True) and self.current != today:
                    self.current = today
                    panel=getattr(self, '_workspace_panel', None)
                    if panel and panel.winfo_exists():
                        panel.sync_date(today)
                    self._last_date = None  # 强制整树重建到新一天
                    self._ensure_routine()  # 新一天的例行模板补入
                    self.update_date_display()
                    self.render_cards()
                    self._study_paint()
                    if self.float_window is not None and \
                            self.float_window.winfo_exists():
                        self.float_window.refresh()
                    if self.cdw is not None and self.cdw.winfo_exists():
                        self.cdw.refresh()
        except Exception:
            pass
        finally:
            if self.winfo_exists():
                self.after(30000, self._midnight_watch)

    def update_date_display(self):
        """更新日期。"""
        d = dt.date.fromisoformat(self.current)
        weekday = T.WEEK[d.weekday()]
        color = T.WEEKEND_FG if d.weekday() >= 5 else T.TEXT
        self.date_label.configure(text=f"{self.current}  {weekday}", text_color=color)
        self._update_countdown()

    def _tray_study_minutes(self):
        """托盘信息行用:今日学习分钟数(真实今天,跨零点自动正确)。"""
        return data_api.get_study_seconds(
            self.data, dt.date.today().isoformat()) // 60

    def _countdown_text(self):
        """考研倒计时文案与颜色;未设置返回 None。主窗徽章与桌面挂件共用。"""
        exam = (self.data.get("settings") or {}).get("exam_date")
        if not exam:
            return None
        try:
            days = (dt.date.fromisoformat(exam) - dt.date.today()).days
        except ValueError:
            return None
        if days > 30:
            return f"距考研 {days} 天", T.ACCENT_LIGHT
        if days > 7:
            return f"距考研 {days} 天", T.WEEKEND_FG
        if days > 0:
            return f"距考研仅 {days} 天!", T.DANGER
        if days == 0:
            return "今天考研,加油!", T.DANGER
        return "考研必胜!", T.GOOD

    def toggle_countdown_widget(self):
        """开关桌面倒计时挂件(徽章点击/挂件右键菜单)。"""
        if self.cdw is not None and self.cdw.winfo_exists():
            self.cdw.destroy()
            self.cdw = None
            self.data["settings"]["cdw_on"] = False
        else:
            self.cdw = CountdownWidget(self)
            self.data["settings"]["cdw_on"] = True
        data_api.save_data(self.data)
        self._update_countdown()

    def toggle_desktop_clock(self):
        """开关桌面北京时间挂件 (置于桌面最底层、纯透明悬浮)。"""
        if getattr(self, "desktop_clock", None) is not None and self.desktop_clock.winfo_exists():
            self.desktop_clock.destroy()
            self.desktop_clock = None
            self.data.setdefault("settings", {})["desktop_clock_on"] = False
        else:
            from ui.components.desktop_clock import DesktopClockWidget
            self.desktop_clock = DesktopClockWidget(self, self.data)
            self.data.setdefault("settings", {})["desktop_clock_on"] = True
        data_api.save_data(self.data)

    def _update_countdown(self):
        """考研倒计时徽章:≤7天红、≤30天橙、其余紫,过期显示考研必胜。"""
        if not getattr(self, "count_lbl", None):
            return
        txt = self._countdown_text()
        if txt is None:
            self.count_lbl.configure(text="")
            return
        self.count_lbl.configure(text=txt[0], text_color=txt[1])

    def set_exam_countdown(self):
        cur = (self.data.get("settings") or {}).get("exam_date") or ""
        v = simpledialog.askstring("考研倒计时", "考研日期(YYYY-MM-DD,留空清除):",
                                   initialvalue=cur, parent=self)
        if v is None:
            return
        v = v.strip()
        if not v:
            self.data["settings"]["exam_date"] = None
        else:
            try:
                self.data["settings"]["exam_date"] = parse_date_loose(v)
            except ValueError:
                messagebox.showinfo("提示", "日期格式应为 YYYY-MM-DD", parent=self)
                return
        data_api.save_data(self.data)
        self._update_countdown()

    def toggle_pin(self):
        """置顶。"""
        self.topmost = not self.topmost
        self.attributes("-topmost", self.topmost)

    # ── 大项目管理 ──
    def _open_section_menu(self, section, widget):
        """卡片 ⋮ / 右键菜单:排序、重命名、换颜色、删除。"""
        menu = tk.Menu(self, tearoff=0, font=(T.FONT, 10))
        keys = [s["key"] for s in self.data["sections"]]
        pos = keys.index(section["key"]) if section["key"] in keys else -1
        if pos > 0:  # 排序:顺序存于 sections 列表,落盘即记忆
            menu.add_command(label="⬆ 上移",
                             command=lambda: self._move_section(section, -1))
        if 0 <= pos < len(keys) - 1:
            menu.add_command(label="⬇ 下移",
                             command=lambda: self._move_section(section, 1))
        menu.add_command(label="重命名", command=lambda: self.rename_section(section))
        menu.add_command(label="换颜色", command=lambda: self.change_color(section))
        menu.add_command(label="搬运昨日未完成",
                         command=lambda: self.carry_yesterday(section))
        n_todo = sum(1 for t in (data_api.get_day(self.data, self.current)
                                 .get(section["key"]) or [])
                     if not t.get("done", False))
        menu.add_command(label="未完成顺延到明天", state="normal" if n_todo else "disabled",
                         command=lambda: self.postpone_unfinished(section))
        if section["key"] in self._collapsed:
            menu.add_command(label="展开卡片",
                             command=lambda: self._toggle_collapse(section))
        else:
            menu.add_command(label="折叠卡片",
                             command=lambda: self._toggle_collapse(section))
        kw = self._filter.get(section["key"])
        if kw:
            menu.add_command(label=f"清除筛选(当前:『{kw}』)",
                             command=lambda: self._set_filter(section, ""))
        menu.add_command(label="筛选任务…",
                         command=lambda: self._ask_filter(section))
        menu.add_separator()
        menu.add_command(label="卡片图片...", command=lambda: self.pick_card_image(section))
        if section.get("card_img"):
            menu.add_command(label="清除本卡片图片", command=lambda: self.clear_card_image(section))
        menu.add_separator()
        menu.add_command(label="删除项目", command=lambda: self.remove_section(section))
        try:
            menu.tk_popup(widget.winfo_rootx(),
                          widget.winfo_rooty() + widget.winfo_height())
        finally:
            menu.grab_release()

    def _move_section(self, sec, delta):
        """上移/下移项目卡片(顺序存于 sections 列表,落盘即记忆)。"""
        keys = [s["key"] for s in self.data["sections"]]
        pos = keys.index(sec["key"]) if sec["key"] in keys else -1
        new_pos = pos + delta
        if not (0 <= pos < len(keys)) or not (0 <= new_pos < len(keys)):
            return
        lst = self.data["sections"]
        lst[pos], lst[new_pos] = lst[new_pos], lst[pos]
        self._struct_change()

    def _struct_change(self):
        """结构性变更(增删/改名/换色):落盘并强制整树重建卡片。"""
        data_api.save_data(self.data)
        self._last_date = None  # 增量刷新不重建卡片,必须走完全重建
        self.render_cards()

    def rename_section(self, sec):
        name = simpledialog.askstring("重命名项目", "新名称:",
                                      initialvalue=sec["name"], parent=self)
        if name and name.strip():
            sec["name"] = name.strip()
            self._struct_change()

    def change_color(self, sec):
        c = colorchooser.askcolor(color=sec.get("color"),
                                  title=f"「{sec['name']}」的圆点颜色", parent=self)
        if c and c[1] and len(c[1]) >= 7:
            sec["color"] = c[1].upper()[:7]
            self._struct_change()

    def remove_section(self, sec):
        """删除大项目:连同其所有日期的待办和长期日程。"""
        if len(self.data["sections"]) <= 1:
            messagebox.showinfo("提示", "至少保留一个项目", parent=self)
            return
        if not messagebox.askyesno(
                "删除项目",
                f"删除「{sec['name']}」?\n该项目所有日期下的待办和长期日程也会一并删除。",
                parent=self):
            return
        if self._study_key == sec['key']:
            if hasattr(self, '_change_study_key'):
                self._change_study_key(None)
            else:
                self._study_switch_key(None)
        self.data["sections"] = [s for s in self.data["sections"]
                                 if s["key"] != sec["key"]]
        for day in self.data["days"].values():
            day.pop(sec["key"], None)
        scheds = data_api.get_schedules(self.data)
        scheds[:] = [s for s in scheds if s.get("key") != sec["key"]]
        rems = data_api.get_reminders(self.data)
        rems[:] = [r for r in rems if r.get("key") != sec["key"]]  # 否则每天弹已删项目的提醒
        self._filter.pop(sec["key"], None)  # 顺带清掉该卡片的筛选
        self._collapsed.discard(sec["key"])
        if self._study_key == sec["key"]:  # 分摊归属的项目被删:切回未分项目
            self._study_key = None
            self._key_last = time.time()
        self._struct_change()

    def add_section(self):
        """添加分类。"""
        dialog = AddSectionDialog(self)
        name = dialog.get_result()
        if name and name.strip():
            key = f"s_{dt.datetime.now().strftime('%H%M%S%f')}"
            color = T.COLOR_PRESETS[len(self.data["sections"]) % len(T.COLOR_PRESETS)]
            self.data["sections"].append({
                "key": key, "name": name.strip(),
                "color": color, "tags": [name.strip()]
            })
            self._struct_change()

    def switch_to_modern_ui(self):
        """切换到 2.0 组件化新界面:写入 ui_mode 后优雅重启生效。"""
        if not messagebox.askyesno(
                "切换界面",
                "切换到 2.0 组件化新界面?\n"
                "(同一份数据,侧栏里随时可切回经典界面;应用会自动重启一次)",
                parent=self):
            return
        st = self.data.get("settings") or {}
        st["ui_mode"] = "modern2"
        self.data["settings"] = st
        data_api.save_data(self.data)
        self._switch_ui_mode = True  # mainloop 返回后由 main.py 重启进入新界面
        self.destroy()

    def copy_day_text(self):
        """复制今日清单为纯文本,方便发给同学/贴到别处。"""
        d = dt.date.fromisoformat(self.current)
        lines = [f"【潼讯便签】{self.current} {T.WEEK[d.weekday()]}"]
        for sec in self.data["sections"]:
            items = data_api.get_items(self.data, self.current, sec["key"])
            if not items:
                continue
            done = sum(1 for it in items if it["done"])
            lines.append(f"● {sec['name']} {done}/{len(items)}")
            for it in items:
                mark = "✓" if it["done"] else "○"
                pre = "🔁 " if it["kind"] == "schedule" else ""
                when = (f" ({it['start_at']}-{it['done_at']})"
                        if it["done"] and it.get("start_at")
                        else f" {it['done_at']}") \
                    if it["done"] and it.get("done_at") else ""
                lines.append(f"  {mark} {pre}{it['text']}{when}")
                if it["done"] and it.get("note"):
                    lines.append(f"     📝 {it['note']}")
        # 当日学习时长与番茄专注(有数据才追加)
        study = data_api.get_study_seconds(self.data, self.current)
        pomo = sum(1 for tasks in (data_api.get_day(self.data, self.current) or {}).values()
                   for t in tasks if t.get("done")
                   and str(t.get("text", "")).startswith("🍅 专注"))
        if study or pomo:
            lines.append("")
            if study:
                lines.append(f"📖 今日学习 {data_api.format_hms(study)}")
            if pomo:
                lines.append(f"🍅 专注 {pomo} 次")
        text = "\n".join(lines)
        self.clipboard_clear()
        self.clipboard_append(text)
        messagebox.showinfo("已复制", f"今日清单已复制到剪贴板:\n\n{text[:400]}", parent=self)

    # ── 卡片任务筛选/折叠/每日一句 ──
    def _ask_filter(self, sec):
        cur = self._filter.get(sec["key"], "")
        v = simpledialog.askstring("筛选任务", "只显示内容包含关键词的任务(留空清除):",
                                   initialvalue=cur, parent=self)
        if v is None:
            return
        self._set_filter(sec, v)

    def _set_filter(self, sec, kw):
        """设置/清除卡片任务筛选(仅内存,重启清空)。"""
        kw = (kw or "").strip().lower()
        if kw:
            self._filter[sec["key"]] = kw
        else:
            self._filter.pop(sec["key"], None)
        self._struct_change()

    def _toggle_collapse(self, sec):
        """折叠/展开卡片(仅内存,重启清空);走整树重建以保证布局正确。"""
        key = sec["key"]
        if key in self._collapsed:
            self._collapsed.discard(key)
        else:
            self._collapsed.add(key)
        self._last_date = None
        self.render_cards()

    def _visible_items(self, key):
        """卡片统一视图 + 关键词筛选。

        只影响卡片列表与卡片头部计数;统计/庆祝/悬浮窗等全量口径不走这里。"""
        items = data_api.get_items(self.data, self.current, key)
        kw = self._filter.get(key)
        if kw:
            items = [it for it in items if kw in it["text"].lower()]
        if self._status_filter != "全部":
            wanted = self._status_filter == "完成"
            items = [it for it in items if bool(it.get("done")) == wanted]
        return items

    def _set_status_filter(self, value):
        if value in ("全部", "待办", "完成"):
            self._status_filter = value
            self._last_date = None
            self.render_cards()

    def _open_full_tools(self):
        from ui.workspace_tools import FullToolbox
        return FullToolbox(self)

    def _open_workspace_page(self, tab):
        from ui.workspace_tools import open_panel
        return open_panel(self, tab)

    def _before_data_restore(self):
        if self._study_running:
            self.toggle_study_timer()
        panel = getattr(self, "_workspace_panel", None)
        if panel and panel.winfo_exists():
            panel.destroy()

    def _quote_row(self, parent):
        """空卡片底部的每日一句 + ↻ 换一句按钮。"""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(row, text=f"「{data_api.get_quote_for(self.data, self.current)}」",
                     text_color=T.SUBTLE, font=(T.FONT, 10)).pack(side="left")
        ctk.CTkButton(row, text="↻ 换一句", width=64, height=22, corner_radius=6,
                      fg_color="transparent", hover_color=T.PANEL2,
                      text_color=T.SUBTLE, font=(T.FONT, 10),
                      command=self._shuffle_quote).pack(side="left", padx=(4, 0))
        row.pack(pady=(0, 8))

    def _shuffle_quote(self):
        """手动换一句:当日偏移 +1(持久化),刷新空卡片文案。"""
        data_api.shuffle_quote(self.data, self.current)
        data_api.save_data(self.data)
        self.render_cards()

    def carry_yesterday(self, sec):
        """把昨天该分类未完成的任务复制到当前查看的一天。"""
        yesterday = (dt.date.fromisoformat(self.current)
                     - dt.timedelta(days=1)).isoformat()
        n = data_api.carry_over(self.data, yesterday, self.current, sec["key"])
        if n:
            self._struct_change()
            messagebox.showinfo("搬运完成", f"已把昨天 {n} 条未完成任务搬到 {self.current}",
                                parent=self)
        else:
            messagebox.showinfo("提示", "昨天该分类没有未完成的任务", parent=self)

    def postpone_unfinished(self, sec):
        """把当前查看日期该分类未完成的任务顺延到明天(搬家,原日不再保留)。"""
        tomorrow = (dt.date.fromisoformat(self.current)
                    + dt.timedelta(days=1)).isoformat()
        tasks = data_api.get_day(self.data, self.current).get(sec["key"]) or []
        idxs = [i for i, t in enumerate(tasks) if not t.get("done", False)]
        if not idxs:
            messagebox.showinfo("提示", "该分类没有未完成的任务", parent=self)
            return
        if not messagebox.askyesno(
                "顺延确认",
                f"把 {len(idxs)} 条未完成任务顺延到 {tomorrow}?\n"
                "顺延是搬家:任务将从今天移走。", parent=self):
            return
        moved = 0
        for i in reversed(idxs):  # 从后往前搬,前面的下标不漂移
            if data_api.move_task(self.data, self.current, tomorrow,
                                  sec["key"], i):
                moved += 1
        if moved:
            data_api.save_data(self.data)
            self.render_cards(sec["key"])
            messagebox.showinfo(
                "顺延完成", f"已把 {moved} 条未完成任务顺延到 {tomorrow}",
                parent=self)

    def set_due_time(self, key, idx, cur):
        v = simpledialog.askstring("截止时间", "当天截止时间 HH:MM(留空清除):",
                                   initialvalue=cur, parent=self)
        if v is None:
            return
        tasks = data_api.get_day(self.data, self.current).get(key) or []
        if not (0 <= idx < len(tasks)):  # 负下标会静默改到别的任务
            return
        v = v.strip().replace("点", ":").replace("：", ":")
        if not v:
            tasks[idx].pop("due", None)
        else:
            m = re.match(r"^(\d{1,2})(?::(\d{1,2}))?$", v)
            if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
                messagebox.showinfo("提示", "格式应为 HH:MM", parent=self)
                return
            tasks[idx]["due"] = f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"
        data_api.save_data(self.data)
        self.render_cards(key)

    def _auto_backup(self):
        """启动时快照 data.json 到 backups/,保留最近 7 份。"""
        try:
            bdir = os.path.join(os.path.dirname(data_api.DATA_FILE), "backups")
            os.makedirs(bdir, exist_ok=True)
            if os.path.exists(data_api.DATA_FILE):
                stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
                dst = os.path.join(bdir, f"data_{stamp}.json")
                if not os.path.exists(dst):
                    import shutil
                    shutil.copy2(data_api.DATA_FILE, dst)
                baks = sorted(f for f in os.listdir(bdir) if f.startswith("data_"))
                for f in baks[:-7]:
                    os.remove(os.path.join(bdir, f))
        except Exception:
            pass

    def show_calendar(self):
        """日历。"""
        CalendarWindow(self)

    def toggle_float(self):
        """悬浮窗。"""
        if self.float_window and self.float_window.winfo_exists():
            self.float_window.destroy()
            self.float_window = None
        else:
            self.float_window = FloatWindow(self)

    def hide_to_float(self):
        """隐藏到悬浮窗。"""
        if not (self.float_window and self.float_window.winfo_exists()):
            self.float_window = FloatWindow(self)
        self.withdraw()
