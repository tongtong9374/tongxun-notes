# -*- coding: utf-8 -*-
"""📅 桌面考研倒计时挂件 (Countdown Widget)

无边框置顶小窗,可拖动;右键菜单(显示主窗/关闭挂件);双击唤回主窗。
未设置考试日期时点击挂件直接设置。位置/开关存 settings(cdw_x/cdw_y/cdw_on)。
自 classic(modern_final.CountdownWidget)移植为合并版组件,夜班2 dev35;
倒计时文案/级别走 core.countdown_text(主题色经 COUNTDOWN_LEVEL_COLORS 映射)。
"""
import datetime as dt
import re
import tkinter as tk

import customtkinter as ctk
from ui.theme_facade import Theme
from core import data as data_api

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class CountdownWidget(ctk.CTkToplevel):
    REFRESH_MS = 30000

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.data_store = getattr(app, "data_store", None) or getattr(app, "data")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.92)
        self.configure(fg_color=Theme.ACCENT)
        s = self.data_store.get("settings", {})
        self.geometry(f"186x94+{s.get('cdw_x', 60)}+{s.get('cdw_y', 60)}")
        self.study_lbl = ctk.CTkLabel(self, text="", font=(Theme.FONT if
                                      hasattr(Theme, "FONT") else
                                      "Microsoft YaHei UI", 10, "bold"),
                                      text_color="#FFFFFF")
        self.study_lbl.pack(side="bottom", pady=(0, 3))
        self.lbl = ctk.CTkLabel(self, text="", font=("Microsoft YaHei UI",
                                                    16, "bold"),
                                cursor="hand2", text_color="#FFFFFF")
        self.lbl.pack(expand=True, fill="both")
        self._drag = None
        self._pos = (self.winfo_x(), self.winfo_y())
        for wgt in (self, self.lbl):
            wgt.bind("<Button-1>", self._down)
            wgt.bind("<B1-Motion>", self._move)
            wgt.bind("<ButtonRelease-1>", self._up)
        self.lbl.bind("<Double-Button-1>", lambda e: self._safe(lambda: self.app.deiconify()))
        self.lbl.bind("<Button-3>", self._menu)
        self.refresh()
        self._tick()

    # ── 内容 ──

    def refresh(self):
        """按 settings.exam_date 刷新文案;无日期时提示点击设置。"""
        res = data_api.countdown_text(self.data_store.get("settings"))
        is_light = ctk.get_appearance_mode().lower() == "light"
        ci = 0 if is_light else 1
        if res is None:
            self.lbl.configure(text="点击设置\n考研日期", text_color="#FFFFFF")
            self.lbl.bind("<Double-Button-1>",
                          lambda e: self._safe(self._ask_exam_date))
        else:
            text, level = res
            color = data_api.COUNTDOWN_LEVEL_COLORS[level][ci]
            self.lbl.configure(text=text, text_color="#FFFFFF")
            self.lbl.bind("<Double-Button-1>",
                          lambda e: self._safe(lambda: self.app.deiconify()))
        study = data_api.get_study_seconds(
            self.data_store, dt.date.today().isoformat())
        self.study_lbl.configure(
            text=f"📖 今日 {data_api.format_hms(study)}" if study else "")

    def _tick(self):
        """独立 30s 自刷新(不依赖各主窗的刷新节奏)。"""
        try:
            if not self.winfo_exists():
                return
            self.refresh()
            self.after(self.REFRESH_MS, self._tick)
        except tk.TclError:
            pass

    # ── 设置考试日期(无日期态点击) ──

    def _ask_exam_date(self):
        from tkinter import simpledialog, messagebox
        cur = (self.data_store.get("settings") or {}).get("exam_date") or ""
        v = simpledialog.askstring("考研倒计时", "考研日期(YYYY-MM-DD,留空清除):",
                                   initialvalue=cur, parent=self)
        if v is None:
            return
        v = v.strip()
        if not v:
            self.data_store.setdefault("settings", {})["exam_date"] = None
        elif _DATE_RE.match(v):
            self.data_store.setdefault("settings", {})["exam_date"] = v
        else:
            messagebox.showinfo("提示", "日期格式应为 YYYY-MM-DD", parent=self)
            return
        data_api.save_data(self.data_store)
        self.refresh()

    # ── 拖动与菜单 ──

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
        s = self.data_store.setdefault("settings", {})
        s["cdw_x"], s["cdw_y"] = self._pos
        data_api.save_data(self.data_store)

    def _menu(self, e):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="显示主窗口",
                         command=lambda: self._safe(lambda: self.app.deiconify()))
        menu.add_command(label="关闭挂件",
                         command=lambda: self._safe(self._close_self))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _close_self(self):
        self.data_store.setdefault("settings", {})["cdw_on"] = False
        data_api.save_data(self.data_store)
        self.destroy()
        # 主窗引用清理(两代窗口都挂 cdw 属性)
        if hasattr(self.app, "cdw"):
            self.app.cdw = None

    def _safe(self, fn):
        try:
            fn()
        except Exception:
            pass
