# -*- coding: utf-8 -*-
"""每日复盘与周报工作台 (Diary View)
支持连续复盘打卡 (diary_streak)、今日自省总结与一键自动生成本周复盘草稿 (week_review_text)。
"""
import datetime as dt
import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api

class DiaryView(ctk.CTkFrame):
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
        # 1. 顶部状态横幅
        top_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        top_card.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 12))

        header_box = ctk.CTkFrame(top_card, fg_color="transparent")
        header_box.pack(fill="x", padx=16, pady=12)

        # 标题与连续天数
        left_info = ctk.CTkFrame(header_box, fg_color="transparent")
        left_info.pack(side="left")

        t_lbl = ctk.CTkLabel(
            left_info,
            text=f"📝 {self.current_date} 每日复盘",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        t_lbl.pack(side="left", padx=(0, 10))

        streak = data_api.diary_streak(self.data_store, self.current_date)
        streak_badge = ctk.CTkLabel(
            left_info,
            text=f"🔥 连续复盘 {streak} 天",
            font=Theme.font_caption(),
            text_color=Theme.WARNING,
            fg_color=Theme.WARNING_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        streak_badge.pack(side="left")

        # 动作按钮
        right_actions = ctk.CTkFrame(header_box, fg_color="transparent")
        right_actions.pack(side="right")

        week_draft_btn = ctk.CTkButton(
            right_actions,
            text="📄 生成周复盘草稿",
            font=Theme.font_body(),
            fg_color=Theme.ACCENT_BG,
            text_color=Theme.ACCENT,
            hover_color=Theme.BG_PILL,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._generate_week_draft
        )
        week_draft_btn.pack(side="left", padx=(0, 8))

        self.save_btn = ctk.CTkButton(
            right_actions,
            text="💾 保存今日复盘",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._save_diary
        )
        self.save_btn.pack(side="left")

        # 2. 主体编辑与历史区域
        main_body = ctk.CTkFrame(self, fg_color="transparent")
        main_body.grid(row=1, column=0, sticky="nsew")
        main_body.grid_rowconfigure(0, weight=1)
        main_body.grid_columnconfigure(0, weight=3) # 输入框
        main_body.grid_columnconfigure(1, weight=2) # 历史回顾

        # 左侧输入卡片
        editor_card = ctk.CTkFrame(
            main_body,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        editor_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        editor_card.grid_rowconfigure(1, weight=1)
        editor_card.grid_columnconfigure(0, weight=1)

        ed_head = ctk.CTkLabel(
            editor_card,
            text="今日自省：有什么收获？哪项任务卡住了？明天如何调整？",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        ed_head.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 6))

        self.textbox = ctk.CTkTextbox(
            editor_card,
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_INPUT,
            wrap="word"
        )
        self.textbox.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))

        # 加载今日复盘
        existing_text = (self.data_store.get("diary") or {}).get(self.current_date, "")
        if existing_text:
            self.textbox.insert("1.0", existing_text)

        # 右侧历史回顾卡片
        history_card = ctk.CTkFrame(
            main_body,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        history_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        history_card.grid_rowconfigure(1, weight=1)
        history_card.grid_columnconfigure(0, weight=1)

        h_title = ctk.CTkLabel(
            history_card,
            text="📜 近期复盘足迹",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        h_title.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 6))

        self.history_scroll = ctk.CTkScrollableFrame(history_card, fg_color="transparent")
        self.history_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self._render_history()

    def _render_history(self):
        for w in self.history_scroll.winfo_children():
            w.destroy()

        diary_dict = self.data_store.get("diary") or {}
        sorted_dates = sorted([d for d in diary_dict.keys() if d != self.current_date], reverse=True)[:10]

        if not sorted_dates:
            lbl = ctk.CTkLabel(
                self.history_scroll,
                text="暂无历史复盘记录\n坚持每天记录，看见自己的成长 ✨",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            lbl.pack(pady=30)
            return

        for d in sorted_dates:
            content = diary_dict.get(d, "").strip()
            item = ctk.CTkFrame(self.history_scroll, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON)
            item.pack(fill="x", pady=4, padx=4)

            d_lbl = ctk.CTkLabel(
                item,
                text=d,
                font=Theme.font_bold(),
                text_color=Theme.ACCENT
            )
            d_lbl.pack(anchor="w", padx=10, pady=(6, 2))

            snippet = content if len(content) <= 80 else content[:80] + "..."
            c_lbl = ctk.CTkLabel(
                item,
                text=snippet,
                font=Theme.font_caption(),
                text_color=Theme.TEXT_SECONDARY,
                anchor="w",
                justify="left",
                wraplength=260
            )
            c_lbl.pack(anchor="w", padx=10, pady=(0, 8))

    def _save_diary(self):
        text = self.textbox.get("1.0", "end-1c").strip()
        data_api.set_diary(self.data_store, self.current_date, text)
        data_api.save_data(self.data_store)
        self._render_history()
        if self.on_data_changed:
            self.on_data_changed()

        orig = self.save_btn.cget("text")
        self.save_btn.configure(text="✅ 已保存", fg_color=Theme.SUCCESS)
        self.after(1500, lambda: self.save_btn.configure(text=orig, fg_color=Theme.ACCENT))

    def _generate_week_draft(self):
        draft = data_api.week_review_text(self.data_store, self.current_date)
        if draft:
            self.textbox.delete("1.0", "end")
            self.textbox.insert("1.0", draft)
