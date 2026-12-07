# -*- coding: utf-8 -*-
"""起居作息规律工作台 (Sleep View)
追踪入睡时间、起床时间，自动计算睡眠时长，可视化规律作息趋势。
"""
import datetime as dt
import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api

class SleepView(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, on_data_changed, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            corner_radius=0,
            **kwargs
        )
        self.data_store = data_store
        self.current_date = current_date
        self.on_data_changed = on_data_changed

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        # 1. 今日起居打卡大卡片 (微晕星空淡紫调色)
        today_card = ctk.CTkFrame(
            self,
            fg_color=("#F8F7FF", "#1D192B"),
            corner_radius=Theme.RADIUS_CARD,
            border_width=1.5,
            border_color=("#DDD6FE", "#3B2E59")
        )
        today_card.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 14))

        # 卡片标题
        header = ctk.CTkFrame(today_card, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(16, 12))

        t_lbl = ctk.CTkLabel(
            header,
            text=f"🛏️ {self.current_date} 作息规律打卡",
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        t_lbl.pack(side="left")

        # 保存按钮
        self.save_btn = ctk.CTkButton(
            header,
            text="💾 保存起居记录",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._save_record
        )
        self.save_btn.pack(side="right")

        # 打卡表单区域 (两列：月夜入睡 / 朝阳晨起)
        form_frame = ctk.CTkFrame(today_card, fg_color="transparent")
        form_frame.pack(fill="x", padx=20, pady=(0, 16))
        form_frame.grid_columnconfigure(0, weight=1)
        form_frame.grid_columnconfigure(1, weight=1)

        rec = data_api.get_sleep_record(self.data_store, self.current_date)

        # 昨晚入睡 (月夜深蓝调色)
        sleep_box = ctk.CTkFrame(
            form_frame,
            fg_color=("#EEF2FF", "#182038"),
            corner_radius=Theme.RADIUS_BUTTON,
            border_width=1,
            border_color=("#C7D2FE", "#2C395E")
        )
        sleep_box.grid(row=0, column=0, padx=(0, 10), pady=0, sticky="nsew")

        s_title = ctk.CTkLabel(
            sleep_box,
            text="🌙 昨晚入睡时间 (HH:MM)",
            font=Theme.font_headline(),
            text_color=("#4338CA", "#A5B4FC")
        )
        s_title.pack(anchor="w", padx=14, pady=(12, 6))

        self.sleep_entry = ctk.CTkEntry(
            sleep_box,
            font=Theme.font_headline(),
            height=36,
            fg_color=Theme.BG_CARD,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text="例: 23:30",
            corner_radius=Theme.RADIUS_INPUT
        )
        self.sleep_entry.pack(fill="x", padx=14, pady=(0, 8))
        if rec.get("sleep"):
            self.sleep_entry.insert(0, rec.get("sleep"))

        # 快捷填时间按钮
        s_quick = ctk.CTkFrame(sleep_box, fg_color="transparent")
        s_quick.pack(fill="x", padx=14, pady=(0, 12))
        for q_time in ["23:00", "23:30", "00:00"]:
            btn = ctk.CTkButton(
                s_quick,
                text=q_time,
                width=54,
                height=26,
                font=Theme.font_caption(),
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                command=lambda t=q_time: self._set_sleep_entry(t)
            )
            btn.pack(side="left", padx=(0, 6))

        # 今早起床 (朝阳晨光浅橙金调色)
        wake_box = ctk.CTkFrame(
            form_frame,
            fg_color=("#FFFBEB", "#332612"),
            corner_radius=Theme.RADIUS_BUTTON,
            border_width=1,
            border_color=("#FDE68A", "#5E461E")
        )
        wake_box.grid(row=0, column=1, padx=(10, 0), pady=0, sticky="nsew")

        w_title = ctk.CTkLabel(
            wake_box,
            text="☀️ 今早起床时间 (HH:MM)",
            font=Theme.font_headline(),
            text_color=("#B45309", "#FCD34D")
        )
        w_title.pack(anchor="w", padx=14, pady=(12, 6))

        self.wake_entry = ctk.CTkEntry(
            wake_box,
            font=Theme.font_headline(),
            height=36,
            fg_color=Theme.BG_CARD,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text="例: 07:00",
            corner_radius=Theme.RADIUS_INPUT
        )
        self.wake_entry.pack(fill="x", padx=14, pady=(0, 8))
        if rec.get("wake"):
            self.wake_entry.insert(0, rec.get("wake"))

        w_quick = ctk.CTkFrame(wake_box, fg_color="transparent")
        w_quick.pack(fill="x", padx=14, pady=(0, 12))
        for q_time in ["06:30", "07:00", "07:30", "现在"]:
            cmd = self._set_wake_now if q_time == "现在" else lambda t=q_time: self._set_wake_entry(t)
            btn = ctk.CTkButton(
                w_quick,
                text=q_time,
                width=54,
                height=26,
                font=Theme.font_caption(),
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                command=cmd
            )
            btn.pack(side="left", padx=(0, 6))

        # 睡眠指标展示 (时长 / 健康度)
        self.duration_card = ctk.CTkFrame(today_card, fg_color="transparent")
        self.duration_card.pack(fill="x", padx=20, pady=(0, 14))
        self._update_duration_display(rec.get("sleep"), rec.get("wake"))

        # 2. 历史作息记录列表
        history_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        history_card.grid(row=1, column=0, sticky="nsew")
        history_card.grid_rowconfigure(1, weight=1)
        history_card.grid_columnconfigure(0, weight=1)

        h_head = ctk.CTkLabel(
            history_card,
            text="📊 近期作息规律曲线 (近 14 天)",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        h_head.grid(row=0, column=0, sticky="w", padx=20, pady=(14, 8))

        self.history_scroll = ctk.CTkScrollableFrame(history_card, fg_color="transparent")
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self._render_history_list()

    def _render_history_list(self):
        for w in self.history_scroll.winfo_children():
            w.destroy()

        recs = self.data_store.get("sleep_records") or {}
        sorted_dates = sorted(recs.keys(), reverse=True)[:14]

        if not sorted_dates:
            lbl = ctk.CTkLabel(
                self.history_scroll,
                text="暂无起居记录，每天早起/入睡记得在上方打卡 ✨",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            lbl.pack(pady=30)
            return

        for d in sorted_dates:
            r = recs[d]
            s = r.get("sleep", "--:--")
            w = r.get("wake", "--:--")
            dur_str = self._calc_duration_str(s, w)

            row = ctk.CTkFrame(self.history_scroll, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON, height=36)
            row.pack(fill="x", pady=3, padx=4)

            d_lbl = ctk.CTkLabel(row, text=d, font=Theme.font_bold(), text_color=Theme.TEXT_PRIMARY, width=100, anchor="w")
            d_lbl.pack(side="left", padx=12)

            s_lbl = ctk.CTkLabel(row, text=f"🌙 入睡: {s}", font=Theme.font_body(), text_color=Theme.TEXT_SECONDARY, width=120, anchor="w")
            s_lbl.pack(side="left", padx=8)

            w_lbl = ctk.CTkLabel(row, text=f"☀️ 起床: {w}", font=Theme.font_body(), text_color=Theme.TEXT_SECONDARY, width=120, anchor="w")
            w_lbl.pack(side="left", padx=8)

            dur_lbl = ctk.CTkLabel(row, text=f"⏱️ {dur_str}", font=Theme.font_bold(), text_color=Theme.INFO)
            dur_lbl.pack(side="right", padx=16)

    def _set_sleep_entry(self, t):
        self.sleep_entry.delete(0, "end")
        self.sleep_entry.insert(0, t)
        self._update_duration_display(self.sleep_entry.get(), self.wake_entry.get())

    def _set_wake_entry(self, t):
        self.wake_entry.delete(0, "end")
        self.wake_entry.insert(0, t)
        self._update_duration_display(self.sleep_entry.get(), self.wake_entry.get())

    def _set_wake_now(self):
        now_str = dt.datetime.now().strftime("%H:%M")
        self._set_wake_entry(now_str)

    def _calc_duration_str(self, s, w):
        try:
            sh, sm = map(int, s.split(":"))
            wh, wm = map(int, w.split(":"))
            s_mins = sh * 60 + sm
            w_mins = wh * 60 + wm
            diff = w_mins - s_mins
            if diff < 0:
                diff += 24 * 60
            hrs = diff // 60
            mins = diff % 60
            return f"{hrs} 小时 {mins} 分钟"
        except Exception:
            return "计算中..."

    def _update_duration_display(self, s, w):
        for child in self.duration_card.winfo_children():
            child.destroy()
        if s and w and ":" in s and ":" in w:
            dur_text = self._calc_duration_str(s, w)
            lbl = ctk.CTkLabel(
                self.duration_card,
                text=f"😴 预估睡眠总时长: {dur_text}",
                font=Theme.font_bold(),
                text_color=Theme.SUCCESS
            )
            lbl.pack(anchor="w")

    def _save_record(self):
        s = self.sleep_entry.get().strip() or None
        w = self.wake_entry.get().strip() or None
        data_api.set_sleep_record(self.data_store, self.current_date, wake=w, sleep=s)
        data_api.save_data(self.data_store)
        self._update_duration_display(s, w)
        self._render_history_list()
        if self.on_data_changed:
            self.on_data_changed()

        orig = self.save_btn.cget("text")
        self.save_btn.configure(text="✅ 已保存", fg_color=Theme.SUCCESS)
        self.after(1500, lambda: self.save_btn.configure(text=orig, fg_color=Theme.ACCENT))
