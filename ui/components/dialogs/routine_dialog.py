# -*- coding: utf-8 -*-
"""⚙ 每日例行模板编辑 (Routine Dialog)

每行一条「任务文本 @分类」(@分类可省略=第一个分类,# 行为注释)。
模板存 settings.daily_routine=[{text,key}](本机设置);每天打开"今天"/启动/
跨零点时由 core.ensure_daily_routine 幂等补进当天。
解析走 core.parse_routine_lines(与 classic 同源,夜班2 dev33,经主题门面
适配 modern2/jimi 双界面)。
"""
import customtkinter as ctk
from ui.theme_facade import Theme
from ui.components import ux
from core import data as data_api


class RoutineDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.title("⚙ 每日例行模板")
        self.geometry("460x430")
        self.minsize(400, 360)
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)
        ux.center_on_parent(self, 460, 430)

        ctk.CTkLabel(self, text="⚙ 每日例行模板", font=Theme.font_title(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=20,
                                                         pady=(14, 2))
        ctk.CTkLabel(
            self,
            text="每行一条,格式「任务文本 @分类」;@分类可省略(默认第一个分类)。\n"
                 "每天打开\"今天\"时自动补进当天,已有的不重复加。# 开头为注释。",
            font=Theme.font_caption(), justify="left",
            text_color=Theme.TEXT_MUTED).pack(anchor="w", padx=20)

        self.box = ctk.CTkTextbox(self, font=Theme.font_body(), height=220)
        self.box.pack(fill="both", expand=True, padx=20, pady=(6, 8))
        secs = {s["key"]: s["name"]
                for s in self.data_store.get("sections", [])}
        lines = []
        for it in (self.data_store.get("settings") or {}).get(
                "daily_routine") or []:
            if isinstance(it, dict) and it.get("text"):
                name = secs.get(it.get("key"), "")
                lines.append(it["text"] + (f" @{name}" if name else ""))
        if lines:
            self.box.insert("1.0", "\n".join(lines))

        self.err_label = ctk.CTkLabel(self, text="", font=Theme.font_caption(),
                                      text_color=Theme.DANGER)
        self.err_label.pack(anchor="w", padx=20)
        save_btn = ctk.CTkButton(self, text="💾 保存模板", height=38,
                      font=Theme.font_bold(), fg_color=Theme.ACCENT,
                      hover_color=Theme.ACCENT_HOVER, text_color="#FFFFFF",
                      corner_radius=Theme.RADIUS_BUTTON, cursor="hand2",
                      command=self._save)
        save_btn.pack(fill="x", padx=20, pady=(0, 14))
        ux.bind(save_btn, "保存（Ctrl+S）")
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Control-s>", lambda e: self._save())

    def _save(self):
        rows = data_api.parse_routine_lines(
            self.box.get("1.0", "end").splitlines(),
            self.data_store.get("sections") or [])
        self.data_store.setdefault("settings", {})["daily_routine"] = rows
        data_api.save_data(self.data_store)
        # 存完给一句结果再关窗:静默关闭会让人不确定到底存了几条
        try:
            self.err_label.configure(
                text=(f"已保存 {len(rows)} 条每日例行任务 ✓" if rows
                      else "模板已清空（不会再自动补任务）"),
                text_color=Theme.SUCCESS)
            self.after(700, self._close_if_alive)
        except Exception:
            self.destroy()

    def _close_if_alive(self):
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass
