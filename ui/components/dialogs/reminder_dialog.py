# -*- coding: utf-8 -*-
"""智能提醒弹窗 (Reminder Dialog)
定时提醒到达时弹出，支持「稍后 10 分钟」贪睡与一键跳转主窗。
"""
import customtkinter as ctk
from ui.theme import Theme
from ui.components import ux

class ReminderDialog(ctk.CTkToplevel):
    def __init__(self, master, reminder_text, on_snooze=None, on_open_main=None, **kwargs):
        super().__init__(master, **kwargs)
        self.reminder_text = reminder_text
        self.on_snooze = on_snooze
        self.on_open_main = on_open_main

        self.title("⏰ 潼讯便签 · 考研日程提醒")
        self.geometry("380x240")
        # 提醒正文可能很长(项目名+完成度+若干项),给最小尺寸并允许缩放
        self.minsize(340, 210)
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)
        ux.center_on_parent(self, 380, 240)
        # Esc = 知道了(不贪睡),和关掉窗口等价
        ux.enable_close(self)

        self._build_ui()

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=20)

        # 闹钟图标与标题
        header = ctk.CTkFrame(container, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))

        icon_lbl = ctk.CTkLabel(
            header,
            text="⏰",
            font=("Segoe UI Emoji", 26)
        )
        icon_lbl.pack(side="left", padx=(0, 10))

        title_lbl = ctk.CTkLabel(
            header,
            text="复习提醒时间到！",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_lbl.pack(side="left")

        # 提醒正文内容
        content_box = ctk.CTkFrame(container, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON)
        content_box.pack(fill="x", pady=(0, 16))

        msg_lbl = ctk.CTkLabel(
            content_box,
            text=self.reminder_text,
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            wraplength=310,
            justify="left"
        )
        msg_lbl.pack(padx=14, pady=12)

        # 动作操作区 (稍后 10 分钟 / 打开主窗口 / 知道了)
        actions = ctk.CTkFrame(container, fg_color="transparent")
        actions.pack(fill="x")

        snooze_btn = ctk.CTkButton(
            actions,
            text="😴 稍后 10 分钟",
            font=Theme.font_body(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_SECONDARY,
            hover_color=Theme.BORDER,
            height=34,
            corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2",
            command=self._handle_snooze
        )
        snooze_btn.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ux.bind(snooze_btn, "10 分钟后再提醒一次")

        ok_btn = ctk.CTkButton(
            actions,
            text="✓ 知道了",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER,
            height=34,
            corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2",
            command=self._handle_ok
        )
        ok_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))

    def _handle_snooze(self):
        if self.on_snooze:
            self.on_snooze()
        self.destroy()

    def _handle_ok(self):
        if self.on_open_main:
            self.on_open_main()
        self.destroy()
