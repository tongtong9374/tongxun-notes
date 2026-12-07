# -*- coding: utf-8 -*-
"""全景月历中心工作台 (Calendar View)
展示全月学习打卡点阵、月总学时统计 (month_study_seconds) 与任意日期无缝跳转。
"""
import calendar
import datetime as dt
import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api

class CalendarView(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, on_select_date, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            corner_radius=0,
            **kwargs
        )
        self.data_store = data_store
        self.current_date = current_date
        self.on_select_date = on_select_date

        # 当前月历聚焦年月
        curr_dt = dt.date.fromisoformat(current_date)
        self.view_year = curr_dt.year
        self.view_month = curr_dt.month

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        # 1. 顶部月度统计横幅与控制栏
        top_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        top_card.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 12))

        # 控制栏
        ctrl_frame = ctk.CTkFrame(top_card, fg_color="transparent")
        ctrl_frame.pack(fill="x", padx=16, pady=(14, 8))

        prev_btn = ctk.CTkButton(
            ctrl_frame,
            text="◀ 上个月",
            width=80,
            height=32,
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BG_PILL,
            command=self._prev_month
        )
        prev_btn.pack(side="left")

        self.month_lbl = ctk.CTkLabel(
            ctrl_frame,
            text=f"{self.view_year} 年 {self.view_month} 月",
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        self.month_lbl.pack(side="left", padx=16)

        next_btn = ctk.CTkButton(
            ctrl_frame,
            text="下个月 ▶",
            width=80,
            height=32,
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BG_PILL,
            command=self._next_month
        )
        next_btn.pack(side="left")

        today_btn = ctk.CTkButton(
            ctrl_frame,
            text="回到今天",
            width=90,
            height=32,
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT_BG,
            text_color=Theme.ACCENT,
            hover_color=Theme.BG_PILL,
            command=self._go_today
        )
        today_btn.pack(side="right")

        # 月度指标条 (月学时 / 打卡天数，采用轻彩胶囊设计)
        stats_frame = ctk.CTkFrame(top_card, fg_color="transparent")
        stats_frame.pack(fill="x", padx=16, pady=(0, 14))

        month_secs = data_api.month_study_seconds(self.data_store, self.view_year, self.view_month)
        hrs = month_secs // 3600
        mins = (month_secs % 3600) // 60

        # 计算打卡天数
        prefix = f"{self.view_year:04d}-{self.view_month:02d}"
        active_days = set()
        for d, v in (self.data_store.get("study_time") or {}).items():
            if str(d).startswith(prefix) and v > 0:
                active_days.add(d)
        for d, day_dict in (self.data_store.get("days") or {}).items():
            if str(d).startswith(prefix):
                if any(t.get("done") for tasks in day_dict.values() for t in tasks):
                    active_days.add(d)

        p1 = ctk.CTkFrame(stats_frame, fg_color=("#EFF6FF", "#172740"), corner_radius=Theme.RADIUS_PILL, border_width=1, border_color=("#BFDBFE", "#26436E"))
        p1.pack(side="left", padx=(0, 12))
        p1_lbl = ctk.CTkLabel(
            p1,
            text=f"⏱️ 本月专注学时: {hrs} 小时 {mins} 分钟",
            font=Theme.font_bold(),
            text_color=("#0284C7", "#38BDF8")
        )
        p1_lbl.pack(padx=14, pady=4)

        p2 = ctk.CTkFrame(stats_frame, fg_color=("#ECFDF5", "#133024"), corner_radius=Theme.RADIUS_PILL, border_width=1, border_color=("#A7F3D0", "#1E543C"))
        p2.pack(side="left")
        p2_lbl = ctk.CTkLabel(
            p2,
            text=f"🔥 本月打卡天数: {len(active_days)} 天",
            font=Theme.font_bold(),
            text_color=("#059669", "#34D399")
        )
        p2_lbl.pack(padx=14, pady=4)

        p3 = ctk.CTkFrame(stats_frame, fg_color=("#FDF2F8", "#2B1A33"), corner_radius=Theme.RADIUS_PILL, border_width=1, border_color=("#FBCFE8", "#5B2555"))
        p3.pack(side="left", padx=(12, 0))
        pomo_n = 0
        for d, day_dict in (self.data_store.get("days") or {}).items():
            if not str(d).startswith(prefix):
                continue
            for tasks in day_dict.values():
                for t in tasks or []:
                    if (t or {}).get("done") and str(t.get("text", "")).startswith("🍅 专注"):
                        pomo_n += 1
        p3_lbl = ctk.CTkLabel(
            p3,
            text=f"🍅 本月番茄: {pomo_n} 次",
            font=Theme.font_bold(),
            text_color=("#DB2777", "#F472B6")
        )
        p3_lbl.pack(padx=14, pady=4)

        # 第四胶囊:本月每日学习目标达成天数(settings.study_goal_minutes 有值才显示)
        goal_min = 0
        try:
            _g = (self.data_store.get("settings") or {}).get(
                "study_goal_minutes")
            if isinstance(_g, (int, float)) and not isinstance(_g, bool) \
                    and _g > 0:
                goal_min = int(_g)
        except Exception:
            goal_min = 0
        if goal_min > 0:
            met_days = sum(
                1 for d, v in (self.data_store.get("study_time") or {}).items()
                if str(d).startswith(prefix) and v >= goal_min * 60)
            p4 = ctk.CTkFrame(
                stats_frame,
                fg_color=("#FEF3C7", "#2B2413"),
                corner_radius=Theme.RADIUS_PILL,
                border_width=1,
                border_color=("#FDE68A", "#5B4A1A"))
            p4.pack(side="left", padx=(12, 0))
            ctk.CTkLabel(
                p4,
                text=f"✅ 达标 {met_days} 天",
                font=Theme.font_bold(),
                text_color=("#B45309", "#FBBF24")
            ).pack(padx=14, pady=4)

        # 2. 月历主体网格
        self.cal_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.cal_card.grid(row=1, column=0, sticky="nsew")
        self._render_calendar_grid()

    def _render_calendar_grid(self):
        for w in self.cal_card.winfo_children():
            w.destroy()

        # 星期表头
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        for col_idx in range(7):
            self.cal_card.grid_columnconfigure(col_idx, weight=1, uniform="day_col")
            lbl = ctk.CTkLabel(
                self.cal_card,
                text=weekdays[col_idx],
                font=Theme.font_bold(),
                text_color=Theme.TEXT_SECONDARY if col_idx < 5 else Theme.WARNING,
                height=36
            )
            lbl.grid(row=0, column=col_idx, pady=(8, 4))

        cal = calendar.Calendar(firstweekday=0) # 0 = Monday
        month_days = cal.monthdatescalendar(self.view_year, self.view_month)

        today_iso = dt.date.today().isoformat()

        for row_idx, week in enumerate(month_days, start=1):
            self.cal_card.grid_rowconfigure(row_idx, weight=1)
            for col_idx, day_date in enumerate(week):
                iso_str = day_date.isoformat()
                is_curr_month = (day_date.month == self.view_month)
                is_today = (iso_str == today_iso)
                is_selected = (iso_str == self.current_date)

                # 获取当天学习与任务完成
                day_sec = (self.data_store.get("study_time") or {}).get(iso_str, 0)
                tot, done = data_api.day_stats(self.data_store, iso_str)
                pomo_n = 0
                for tasks in ((self.data_store.get("days") or {}).get(iso_str)
                              or {}).values():
                    for t in tasks or []:
                        if (t or {}).get("done") and str(
                                t.get("text", "")).startswith("🍅 专注"):
                            pomo_n += 1
                has_activity = (done > 0 or day_sec > 0)

                # 有打卡的日历格使用柔和马卡龙绿微底
                if is_selected:
                    cell_bg = Theme.ACCENT_BG
                    cell_border = Theme.BORDER_ACCENT
                elif is_today:
                    cell_bg = Theme.BG_CARD
                    cell_border = Theme.ACCENT
                elif is_curr_month and has_activity:
                    cell_bg = ("#F0FDF4", "#152E20")
                    cell_border = ("#BBF7D0", "#234D35")
                elif is_curr_month:
                    cell_bg = Theme.BG_CARD
                    cell_border = Theme.BORDER
                else:
                    cell_bg = Theme.BG_ROOT
                    cell_border = Theme.BORDER_LIGHT

                cell = ctk.CTkFrame(
                    self.cal_card,
                    fg_color=cell_bg,
                    corner_radius=Theme.RADIUS_BUTTON,
                    border_width=2 if (is_today or is_selected) else 1,
                    border_color=cell_border
                )
                cell.grid(row=row_idx, column=col_idx, padx=4, pady=4, sticky="nsew")

                # 日期数字
                day_num_lbl = ctk.CTkLabel(
                    cell,
                    text=str(day_date.day),
                    font=Theme.font_headline() if is_today else Theme.font_body(),
                    text_color=Theme.TEXT_PRIMARY if is_curr_month else Theme.TEXT_MUTED
                )
                day_num_lbl.pack(anchor="nw", padx=8, pady=(4, 0))

                # 状态点 / 徽标
                badge_box = ctk.CTkFrame(cell, fg_color="transparent")
                badge_box.pack(anchor="w", padx=6, pady=(2, 4))

                if day_sec > 0:
                    hrs = round(day_sec / 3600, 1)
                    s_lbl = ctk.CTkLabel(
                        badge_box,
                        text=f"⏱️{hrs}h",
                        font=Theme.font_caption(),
                        text_color=Theme.INFO
                    )
                    s_lbl.pack(anchor="w")

                if done > 0:
                    d_lbl = ctk.CTkLabel(
                        badge_box,
                        text=f"✓ {done}/{tot}",
                        font=Theme.font_caption(),
                        text_color=Theme.SUCCESS
                    )
                    d_lbl.pack(anchor="w")

                if pomo_n > 0:
                    p_lbl = ctk.CTkLabel(
                        badge_box,
                        text=f"🍅{pomo_n}",
                        font=Theme.font_caption(),
                        text_color=("#DB2777", "#F472B6")
                    )
                    p_lbl.pack(anchor="w")
                    p_lbl.bind("<Button-1>",
                               lambda e, d=iso_str: self._on_cell_click(d))

                # 点击跳转到该日期
                cell.bind("<Button-1>", lambda e, d=iso_str: self._on_cell_click(d))
                day_num_lbl.bind("<Button-1>", lambda e, d=iso_str: self._on_cell_click(d))
                badge_box.bind("<Button-1>", lambda e, d=iso_str: self._on_cell_click(d))

    def _on_cell_click(self, iso_str):
        self.current_date = iso_str
        self._render_calendar_grid()
        if self.on_select_date:
            self.on_select_date(iso_str)

    def _prev_month(self):
        if self.view_month == 1:
            self.view_year -= 1
            self.view_month = 12
        else:
            self.view_month -= 1
        self._refresh_view()

    def _next_month(self):
        if self.view_month == 12:
            self.view_year += 1
            self.view_month = 1
        else:
            self.view_month += 1
        self._refresh_view()

    def _go_today(self):
        today = dt.date.today()
        self.view_year = today.year
        self.view_month = today.month
        self.current_date = today.isoformat()
        self._refresh_view()
        if self.on_select_date:
            self.on_select_date(self.current_date)

    def _refresh_view(self):
        self.month_lbl.configure(text=f"{self.view_year} 年 {self.view_month} 月")
        self._render_calendar_grid()
