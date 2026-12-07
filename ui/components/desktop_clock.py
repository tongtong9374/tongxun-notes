# -*- coding: utf-8 -*-
"""🕒 桌面北京时间透明悬浮挂件 (Desktop Clock Widget)
依附于潼讯便签：置于桌面最底层 (HWND_BOTTOM)、完全透明悬浮、显示精准北京时间 (UTC+8)。
支持拖动记忆位置、右键菜单、颜色主题切换、双击唤回便签主窗。
"""
import ctypes
from ctypes import wintypes
import datetime as dt
import os
import sys
import tkinter as tk

# 绑死 UTC+8 北京时间
TZ_UTC8 = dt.timezone(dt.timedelta(hours=8))
WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

# Win32 API 定义
user32 = ctypes.windll.user32
HWND_BOTTOM = 1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000

COLOR_PRESETS = [
    {"name": "极光冷白", "time": "#FFFFFF", "sub": "#94A3B8", "shadow": "#000000"},
    {"name": "樱花粉紫", "time": "#FB7185", "sub": "#C084FC", "shadow": "#1E1020"},
    {"name": "晨曦曜金", "time": "#FBBF24", "sub": "#FCD34D", "shadow": "#2A1F05"},
    {"name": "冰川莹蓝", "time": "#38BDF8", "sub": "#7DD3FC", "shadow": "#082F49"},
    {"name": "护眼翠绿", "time": "#4ADE80", "sub": "#86EFAC", "shadow": "#052E16"},
]


class DesktopClockWidget(tk.Toplevel):
    """置于系统最底层、纯透明悬浮的北京时间桌面时钟。"""

    TRANS_COLOR = "#010203"  # Windows 穿透透明关键色

    def __init__(self, app=None, data_store=None):
        if app is not None:
            super().__init__(app)
            self.app = app
        else:
            self.app_root = tk.Tk()
            self.app_root.withdraw()
            super().__init__(self.app_root)
            self.app = None

        self.data_store = data_store or (getattr(app, "data_store", None) if app else None) or (getattr(app, "data", None) if app else None)

        # 基础窗口属性：无边框、无任务栏图标、穿透透明
        self.overrideredirect(True)
        self.configure(bg=self.TRANS_COLOR)
        try:
            self.attributes("-transparentcolor", self.TRANS_COLOR)
        except Exception:
            pass

        # 尺寸与记忆位置
        settings = (self.data_store.get("settings") if self.data_store else {}) or {}
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        default_x = settings.get("desktop_clock_x", screen_w - 360 - 40)
        default_y = settings.get("desktop_clock_y", screen_h - 130 - 60)
        self.geometry(f"360x130+{default_x}+{default_y}")

        # 配色方案
        self.color_index = settings.get("desktop_clock_color", 0) % len(COLOR_PRESETS)
        self.current_theme = COLOR_PRESETS[self.color_index]

        # 布局容器
        self.frame = tk.Frame(self, bg=self.TRANS_COLOR)
        self.frame.pack(expand=True, fill="both", padx=8, pady=4)

        # 时间标签 (大号等宽字体)
        self.time_lbl = tk.Label(
            self.frame,
            text="",
            font=("Consolas", 42, "bold"),
            fg=self.current_theme["time"],
            bg=self.TRANS_COLOR,
            cursor="hand2"
        )
        self.time_lbl.pack(anchor="e")

        # 日期/状态副标题
        self.date_lbl = tk.Label(
            self.frame,
            text="",
            font=("Microsoft YaHei UI", 12),
            fg=self.current_theme["sub"],
            bg=self.TRANS_COLOR,
            cursor="hand2"
        )
        self.date_lbl.pack(anchor="e", pady=(2, 0))

        # 拖动事件绑定
        self._drag_data = {"x": 0, "y": 0}
        for wgt in (self, self.frame, self.time_lbl, self.date_lbl):
            wgt.bind("<Button-1>", self._on_start_drag)
            wgt.bind("<B1-Motion>", self._on_drag)
            wgt.bind("<ButtonRelease-1>", self._on_end_drag)
            wgt.bind("<Button-3>", self._on_show_menu)
            if self.app:
                wgt.bind("<Double-Button-1>", self._on_double_click)

        self.update_idletasks()
        self._setup_win32_styles()
        self._update_clock()

    def _get_top_hwnd(self):
        """获取真实顶层窗口句柄。"""
        hwnd = self.winfo_id()
        parent = user32.GetParent(hwnd)
        return parent if parent else hwnd

    def _setup_win32_styles(self):
        """配置 Win32 样式: 不出现在任务栏、不抢焦点、沉入最底层。"""
        hwnd = self._get_top_hwnd()
        try:
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd,
                GWL_EXSTYLE,
                ex_style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            )
        except Exception:
            pass
        self.send_to_bottom()

    def send_to_bottom(self):
        """将窗口沉入桌面最底层 (HWND_BOTTOM)。"""
        hwnd = self._get_top_hwnd()
        try:
            user32.SetWindowPos(
                hwnd,
                HWND_BOTTOM,
                0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            )
        except Exception:
            pass

    def _update_clock(self):
        """定时刷新北京时间。"""
        try:
            if not self.winfo_exists():
                return
            now = dt.datetime.now(TZ_UTC8)
            time_str = now.strftime("%H:%M:%S")
            weekday_str = WEEKDAYS[now.weekday()]

            # 尝试结合便签今日学习状态 (如有)
            sub_text = f"{now.strftime('%Y-%m-%d')} {weekday_str} · 北京时间"
            if self.data_store:
                try:
                    today_iso = now.strftime("%Y-%m-%d")
                    study_sec = (self.data_store.get("study_time") or {}).get(today_iso) or 0
                    study_min = int(study_sec) // 60
                    if study_min > 0:
                        sub_text += f" (今日已学 {study_min}′)"
                except Exception:
                    pass

            self.time_lbl.config(text=time_str)
            self.date_lbl.config(text=sub_text)

            # 每 5 秒强制复位到底层，保证即使桌面重绘也不浮出
            if now.second % 5 == 0:
                self.send_to_bottom()

            self.after(500, self._update_clock)
        except Exception:
            pass

    # ── 拖动交互与位置记忆 ──

    def _on_start_drag(self, event):
        self._drag_data["x"] = event.x_root - self.winfo_x()
        self._drag_data["y"] = event.y_root - self.winfo_y()

    def _on_drag(self, event):
        new_x = event.x_root - self._drag_data["x"]
        new_y = event.y_root - self._drag_data["y"]
        self.geometry(f"+{new_x}+{new_y}")

    def _on_end_drag(self, event):
        self.send_to_bottom()
        # 保存位置到 settings
        if self.data_store is not None:
            try:
                from core import data as data_api
                st = self.data_store.setdefault("settings", {})
                st["desktop_clock_x"] = self.winfo_x()
                st["desktop_clock_y"] = self.winfo_y()
                data_api.save_data(self.data_store)
            except Exception:
                pass

    def _on_double_click(self, event):
        """双击快速唤出或收起便签主窗口。"""
        if self.app and hasattr(self.app, "deiconify"):
            try:
                self.app.deiconify()
                self.app.lift()
                self.app.focus_set()
            except Exception:
                pass

    # ── 右键菜单 ──

    def _on_show_menu(self, event):
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="📌 确认置于最底层", command=self.send_to_bottom)
        menu.add_command(label="🎨 切换颜色主题", command=self._next_color_theme)

        if self.app:
            menu.add_separator()
            menu.add_command(label="📖 唤出潼讯便签主窗口", command=lambda: self.app.deiconify())
            menu.add_command(label="❌ 关闭此桌面时钟", command=self._close_from_app)
        else:
            menu.add_separator()
            menu.add_command(label="❌ 退出时钟", command=self.destroy)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _next_color_theme(self):
        self.color_index = (self.color_index + 1) % len(COLOR_PRESETS)
        self.current_theme = COLOR_PRESETS[self.color_index]
        self.time_lbl.config(fg=self.current_theme["time"])
        self.date_lbl.config(fg=self.current_theme["sub"])
        if self.data_store:
            try:
                from core import data as data_api
                st = self.data_store.setdefault("settings", {})
                st["desktop_clock_color"] = self.color_index
                data_api.save_data(self.data_store)
            except Exception:
                pass

    def _close_from_app(self):
        if self.app and hasattr(self.app, "toggle_desktop_clock"):
            self.app.toggle_desktop_clock()
        else:
            self.destroy()


# 独立运行支持
def run_standalone():
    """独立单进程运行桌面时钟。"""
    try:
        from core import data as data_api
        d = data_api.load_data()
    except Exception:
        d = None

    clock = DesktopClockWidget(app=None, data_store=d)
    clock.app_root.mainloop()


if __name__ == "__main__":
    run_standalone()
