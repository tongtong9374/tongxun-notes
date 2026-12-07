# -*- coding: utf-8 -*-
"""日程流水与周期性打卡组件
"""
import customtkinter as ctk
from ui.theme_facade import Theme  # 门面:按 ui_mode 注入 modern2/jimi 主题
from core import data as data_api

class ScheduleView(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, on_toggle_schedule, on_add_schedule, on_delete_schedule, on_manage=None, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            **kwargs
        )
        self.data_store = data_store
        self.current_date = current_date
        self.on_toggle_schedule = on_toggle_schedule
        self.on_add_schedule = on_add_schedule
        self.on_delete_schedule = on_delete_schedule
        self.on_manage=on_manage

        self._build_ui()

    def _build_ui(self):
        # 顶部标题栏
        top_bar = ctk.CTkFrame(self, fg_color="transparent", height=40)
        top_bar.pack(fill="x", padx=16, pady=(10, 12))
        top_bar.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            top_bar,
            text="周期日程",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        title.grid(row=0, column=0, sticky="w")
        if self.on_manage:
            ctk.CTkButton(top_bar,text="编辑日程 / 新建周期",height=30,width=150,
                font=Theme.font_caption(),command=self.on_manage,
                fg_color=Theme.ACCENT_BG,text_color=Theme.ACCENT,
                hover_color=Theme.BG_PILL).grid(row=0, column=1, sticky="e", padx=(8, 0))

        hint = ctk.CTkLabel(
            top_bar,
            text="每天、每周、每月安排 · 按所选日期打卡",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        hint.grid(row=1, column=0, sticky="w", pady=(4, 0))

        # 列表滚动框
        self.scroll_frame = ctk.CTkScrollableFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.scroll_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        # 渲染日程条目
        schedules = data_api.get_schedules(self.data_store)
        active_items = []
        for s in schedules:
            if data_api.schedule_occurs(s, self.current_date):
                active_items.append(s)

        # 今日例行完成度胶囊(N/M,有日程才显示;全完成转绿底)
        if active_items:
            done_n = sum(1 for sch in active_items
                         if data_api.is_schedule_done(sch, self.current_date))
            all_done = done_n >= len(active_items)
            ctk.CTkLabel(
                top_bar,
                text=f"本日完成 {done_n}/{len(active_items)}",
                font=Theme.font_bold(),
                text_color=("#059669", "#34D399") if all_done
                else Theme.TEXT_SECONDARY,
                fg_color=Theme.SUCCESS_BG if all_done else "transparent",
                corner_radius=Theme.RADIUS_PILL,
                padx=10,
                pady=2
            ).grid(row=1, column=1, sticky="e", pady=(4, 0))

        if not active_items:
            empty = ctk.CTkLabel(
                self.scroll_frame,
                text="这天没有周期日程\n可在下方添加每日任务，或点「新建周期」设置频率。",
                font=Theme.font_body(),
                text_color=Theme.TEXT_MUTED
            )
            empty.pack(pady=40)
        else:
            for s in active_items:
                self._create_schedule_row(self.scroll_frame, s)

        # 底部快速添加框
        add_bar = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            height=54
        )
        add_bar.pack(fill="x", padx=16, pady=(0, 16))

        self.entry = ctk.CTkEntry(
            add_bar,
            placeholder_text="+ 添加新周期日程 (例如: 英语单词每天打卡 / 实验课每周三)...",
            font=Theme.font_body(),
            height=38,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=12, pady=8)
        self.entry.bind("<Return>", self._handle_add)

        add_btn = ctk.CTkButton(
            add_bar,
            text="添加日程",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER,
            width=90,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_add
        )
        add_btn.pack(side="right", padx=(0, 12), pady=8)

    def _create_schedule_row(self, parent, sch):
        is_done = data_api.is_schedule_done(sch, self.current_date)
        done_time = sch.get("done_times", {}).get(self.current_date, "")

        row = ctk.CTkFrame(
            parent,
            fg_color=Theme.BG_INPUT,
            corner_radius=Theme.RADIUS_BUTTON,
            height=46
        )
        row.pack(fill="x", padx=8, pady=4)
        row.grid_columnconfigure(1, weight=1)

        chk = ctk.CTkCheckBox(
            row,
            text="",
            width=20,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
            border_width=2,
            border_color=Theme.SUCCESS if is_done else Theme.ACCENT,
            fg_color=Theme.SUCCESS,
            command=lambda sid=sch.get("id"): self.on_toggle_schedule(sid)
        )
        chk.grid(row=0, column=0, sticky="n", padx=10, pady=12)
        if is_done:
            chk.select()

        text_color = Theme.TEXT_DONE if is_done else Theme.TEXT_PRIMARY
        title_lbl = ctk.CTkLabel(
            row,
            text=sch.get("text", ""),
            font=Theme.font_body(),
            text_color=text_color, width=100, anchor="w", justify="left", wraplength=300
        )
        title_lbl.grid(row=0, column=1, sticky="ew", pady=10)

        # 频率徽章
        freq = sch.get("freq", "daily")
        freq_text = {"daily":"每天", "weekly":"每周", "monthly":"每月"}.get(freq, "单次")
        freq_badge = ctk.CTkLabel(
            row,
            text=freq_text,
            font=Theme.font_caption(),
            text_color=Theme.INFO,
            fg_color=Theme.INFO_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        freq_badge.grid(row=0, column=2, sticky="n", padx=6, pady=12)

        if is_done and done_time:
            time_badge = ctk.CTkLabel(
                row,
                text=f"✓ {done_time}",
                font=Theme.font_caption(),
                text_color=Theme.SUCCESS,
                fg_color=Theme.SUCCESS_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=8,
                pady=2
            )
            time_badge.grid(row=1, column=1, sticky="w", pady=(0, 8))

        del_btn = ctk.CTkButton(
            row,
            text="×",
            width=22,
            height=22,
            font=("Arial", 14, "bold"),
            fg_color="transparent",
            text_color=Theme.TEXT_MUTED,
            hover_color=Theme.DANGER_BG,
            corner_radius=4,
            command=lambda sid=sch.get("id"): self.on_delete_schedule(sid)
        )
        del_btn.grid(row=0, column=3, sticky="n", padx=8, pady=12)
        def resize(event):
            if event.widget in (row, row._canvas):
                title_lbl.configure(wraplength=max(100, row._reverse_widget_scaling(row.winfo_width()) - 150))
        row.bind("<Configure>", resize, add="+")

    def _handle_add(self, event=None):
        text = self.entry.get().strip()
        if text:
            self.on_add_schedule(text)
            if self.entry.winfo_exists():
                self.entry.delete(0, "end")
