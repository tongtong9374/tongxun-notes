# -*- coding: utf-8 -*-
"""⏰ 定时提醒设置 (Reminder Settings Dialog)

两类提醒的统一管理窗(经 theme_facade 适配 modern2/jimi 双界面):
- 项目提醒:到点弹该项目今日完成情况(reminders 键,core.add_reminder 等);
- 每日固定提醒:如作息提示(settings.daily_remind = {time, text},两项留空=清除)。
经典版的同功能窗口在 modern_final.ReminderSettingsDialog,口径一致。
"""
import re

import customtkinter as ctk
from ui.theme_facade import Theme
from core import data as data_api

_HM_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_hm(text):
    """HH:MM 宽松校验(全角冒号容错)→ 规范 'HH:MM' 或 None。"""
    t = (text or "").strip().replace("：", ":")
    m = _HM_RE.match(t)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    return f"{h:02d}:{mi:02d}"


class ReminderSettingsDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.title("⏰ 定时提醒设置")
        self.geometry("560x520")
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)

        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=20, pady=14)
        ctk.CTkLabel(container, text="⏰ 定时提醒",
                     font=Theme.font_title(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w")

        body = ctk.CTkFrame(container, fg_color="transparent")
        body.pack(fill="both", expand=True, pady=(8, 0))
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # ── 左:新建项目提醒 + 每日固定提醒 ──
        form = ctk.CTkFrame(body, fg_color=Theme.BG_INPUT,
                            corner_radius=Theme.RADIUS_CARD, width=250)
        form.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        form.pack_propagate(False)

        ctk.CTkLabel(form, text="新建项目提醒", font=Theme.font_bold(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=14,
                                                         pady=(12, 4))
        names = [s["name"] for s in self.data_store.get("sections", [])]
        ctk.CTkLabel(form, text="提醒项目", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=14)
        self.sec_menu = ctk.CTkOptionMenu(
            form, values=names or ["—"], height=32,
            font=Theme.font_body(), fg_color=Theme.BG_PILL,
            button_color=Theme.ACCENT, button_hover_color=Theme.ACCENT_HOVER,
            text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_BUTTON)
        if names:
            self.sec_menu.set(names[0])
        self.sec_menu.pack(fill="x", padx=14, pady=(2, 8))

        ctk.CTkLabel(form, text="提醒时间", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=14)
        self.time_entry = ctk.CTkEntry(
            form, placeholder_text="HH:MM,如 22:00", height=32,
            font=Theme.font_body(), fg_color=Theme.BG_PILL,
            border_color=Theme.BORDER, text_color=Theme.TEXT_PRIMARY,
            justify="center", corner_radius=Theme.RADIUS_BUTTON)
        self.time_entry.pack(fill="x", padx=14, pady=(2, 4))
        self.time_entry.insert(0, "22:00")
        self.err_label = ctk.CTkLabel(form, text="", font=Theme.font_caption(),
                                      text_color=Theme.DANGER)
        self.err_label.pack(anchor="w", padx=14)
        ctk.CTkButton(form, text="＋ 添加提醒", height=36,
                      font=Theme.font_bold(), fg_color=Theme.ACCENT,
                      hover_color=Theme.ACCENT_HOVER, text_color="#FFFFFF",
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self._add).pack(fill="x", padx=14, pady=(6, 8))
        ctk.CTkLabel(form, text="每天到点弹出该项目今日完成情况。",
                     font=Theme.font_caption(), justify="left",
                     text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=14,
                                                       pady=(0, 10))

        ctk.CTkFrame(form, fg_color=Theme.BORDER, height=1,
                     corner_radius=0).pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkLabel(form, text="📌 每日固定提醒(如作息)",
                     font=Theme.font_bold(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=14)
        ctk.CTkLabel(form, text="时间", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=14)
        self.daily_time = ctk.CTkEntry(
            form, placeholder_text="HH:MM,如 23:00", height=32,
            font=Theme.font_body(), fg_color=Theme.BG_PILL,
            border_color=Theme.BORDER, text_color=Theme.TEXT_PRIMARY,
            justify="center", corner_radius=Theme.RADIUS_BUTTON)
        self.daily_time.pack(fill="x", padx=14, pady=(2, 6))
        _dr = (self.data_store.get("settings") or {}).get("daily_remind") or {}
        if isinstance(_dr, dict) and _dr.get("time"):
            self.daily_time.insert(0, _dr["time"])
        ctk.CTkLabel(form, text="提醒文案", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=14)
        self.daily_text = ctk.CTkEntry(
            form, placeholder_text="如:该睡了,别熬大夜", height=32,
            font=Theme.font_body(), fg_color=Theme.BG_PILL,
            border_color=Theme.BORDER, text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_BUTTON)
        self.daily_text.pack(fill="x", padx=14, pady=(2, 6))
        if isinstance(_dr, dict) and _dr.get("text"):
            self.daily_text.insert(0, _dr["text"])
        self.daily_err = ctk.CTkLabel(form, text="", font=Theme.font_caption(),
                                      text_color=Theme.DANGER)
        self.daily_err.pack(anchor="w", padx=14)
        ctk.CTkButton(form, text="💾 保存每日固定提醒", height=34,
                      font=Theme.font_body(), fg_color=Theme.BG_PILL,
                      hover_color=Theme.BORDER, text_color=Theme.TEXT_PRIMARY,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self._save_daily_remind).pack(fill="x", padx=14,
                                                            pady=(2, 12))

        # ── 右:已有提醒列表 ──
        right = ctk.CTkFrame(body, fg_color=Theme.BG_INPUT,
                             corner_radius=Theme.RADIUS_CARD)
        right.grid(row=0, column=1, sticky="nsew")
        ctk.CTkLabel(right, text="已有提醒", font=Theme.font_bold(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=14,
                                                         pady=(12, 4))
        self.list_frame = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=8, pady=(0, 10))
        self._refresh_list()
        self.bind("<Escape>", lambda e: self.destroy())

    # ---------- 动作 ----------

    def _key_of(self, name):
        return next((s["key"] for s in self.data_store.get("sections", [])
                     if s["name"] == name), None)

    def _add(self):
        t = parse_hm(self.time_entry.get())
        if not t:
            self.err_label.configure(text="时间格式应为 HH:MM,如 22:00")
            return
        key = self._key_of(self.sec_menu.get())
        if not key:
            self.err_label.configure(text="请先在便签里创建项目")
            return
        data_api.add_reminder(self.data_store, key, t)
        data_api.save_data(self.data_store)
        self.err_label.configure(text="")
        self._refresh_list()

    def _save_daily_remind(self):
        """保存/清除每日固定提醒(time 合法;两项留空=清除)。"""
        t = parse_hm(self.daily_time.get())
        text = self.daily_text.get().strip()
        if not t and not self.daily_time.get().strip():
            self.data_store.get("settings", {}).pop("daily_remind", None)
            self.daily_err.configure(text="已清除每日固定提醒",
                                     text_color=Theme.TEXT_MUTED)
            data_api.save_data(self.data_store)
            return
        if not t:
            self.daily_err.configure(text="时间格式应为 HH:MM,如 23:00")
            return
        self.data_store.setdefault("settings", {})["daily_remind"] = {
            "time": t, "text": text}
        data_api.save_data(self.data_store)
        self.daily_err.configure(text="已保存,每天到点弹出",
                                 text_color=Theme.SUCCESS)

    def _toggle(self, rid):
        for r in data_api.get_reminders(self.data_store):
            if r.get("id") == rid:
                r["enabled"] = not r.get("enabled", True)
        data_api.save_data(self.data_store)
        self._refresh_list()

    def _delete(self, rid):
        data_api.delete_reminder(self.data_store, rid)
        data_api.save_data(self.data_store)
        self._refresh_list()

    def _refresh_list(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        secs = {s["key"]: s["name"]
                for s in self.data_store.get("sections", [])}
        reminders = data_api.get_reminders(self.data_store)
        if not reminders:
            ctk.CTkLabel(self.list_frame, text="还没有提醒——左侧新建一个 ⏰",
                         font=Theme.font_body(),
                         text_color=Theme.TEXT_MUTED).pack(pady=24)
            return
        for r in reminders:
            row = ctk.CTkFrame(self.list_frame, fg_color=Theme.BG_PILL,
                               corner_radius=Theme.RADIUS_BUTTON, height=44)
            row.pack(fill="x", pady=3)
            name = secs.get(r.get("key"), "项目")
            enabled = r.get("enabled", True)
            ctk.CTkLabel(
                row,
                text=(f"⏰ {r.get('time', '--:--')} · {name}"
                      + ("" if enabled else "(已停用)")),
                font=Theme.font_body(),
                text_color=Theme.TEXT_PRIMARY if enabled else Theme.TEXT_MUTED,
                anchor="w").pack(side="left", padx=12, fill="x", expand=True)
            ctk.CTkButton(
                row, text="停用" if enabled else "启用", width=52, height=26,
                font=Theme.font_caption(), fg_color=Theme.BG_PILL,
                hover_color=Theme.BORDER, text_color=Theme.TEXT_SECONDARY,
                corner_radius=Theme.RADIUS_BUTTON,
                command=lambda rid=r["id"]: self._toggle(rid)
            ).pack(side="right", padx=4)
            ctk.CTkButton(
                row, text="删除", width=52, height=26,
                font=Theme.font_caption(), fg_color="transparent",
                hover_color=Theme.DANGER_BG, text_color=Theme.DANGER,
                corner_radius=Theme.RADIUS_BUTTON,
                command=lambda rid=r["id"]: self._delete(rid)
            ).pack(side="right", padx=(4, 8))
