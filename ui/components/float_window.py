# -*- coding: utf-8 -*-
"""极简桌面置顶悬浮便签挂件 (Float Window)
置顶桌面、半透明毛玻璃质感、拖动自如、显示今日核心待办与考研倒计时。
与经典版 FloatWindow 对齐图标、标题与快捷操作按键。
"""
import os
import sys
import datetime as dt
import customtkinter as ctk
from ui.theme import Theme
from ui.components import ux
from core import data as data_api

def _get_icon_path():
    """获取应用主图标路径(与主窗保持 100% 一致)"""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(os.path.join(sys._MEIPASS, "icon.ico"))
    cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "打包工具", "icon.ico"))
    cands.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icon.ico"))
    for p in cands:
        try:
            if os.path.exists(p):
                return p
        except OSError:
            continue
    return None

class FloatStickyWindow(ctk.CTkToplevel):
    def refresh(self):
        self.refresh_tasks()

    def __init__(self, master, data_store, current_date, on_toggle_task, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.current_date = current_date
        self.on_toggle_task = on_toggle_task

        self.title("今日任务")
        icon_path = _get_icon_path()
        if icon_path:
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        self.geometry("290x380+100+100")
        self.minsize(220, 260)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.94)

        self.configure(fg_color=Theme.BG_CARD)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._offset_x = 0
        self._offset_y = 0

        self._build_ui()

    def _build_ui(self):
        # 1. 拖动手柄顶栏
        drag_bar = ctk.CTkFrame(self, fg_color=Theme.BG_INPUT, height=38, corner_radius=0)
        drag_bar.grid(row=0, column=0, sticky="ew")

        drag_bar.bind("<Button-1>", self._start_drag)
        drag_bar.bind("<B1-Motion>", self._do_drag)

        # 左侧应用图标与标题
        left_box = ctk.CTkFrame(drag_bar, fg_color="transparent")
        left_box.pack(side="left", padx=8)
        left_box.bind("<Button-1>", self._start_drag)
        left_box.bind("<B1-Motion>", self._do_drag)

        icon_path = _get_icon_path()
        if icon_path and os.path.exists(icon_path):
            try:
                from PIL import Image
                ico_img = ctk.CTkImage(light_image=Image.open(icon_path), size=(16, 16))
                ico_lbl = ctk.CTkLabel(left_box, image=ico_img, text="")
                ico_lbl.pack(side="left", padx=(0, 4))
                ico_lbl.bind("<Button-1>", self._start_drag)
                ico_lbl.bind("<B1-Motion>", self._do_drag)
            except Exception:
                pass

        title_lbl = ctk.CTkLabel(
            left_box,
            text="📋 今日任务",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_lbl.pack(side="left")
        title_lbl.bind("<Button-1>", self._start_drag)
        title_lbl.bind("<B1-Motion>", self._do_drag)

        # 右侧操作按钮组：🏠 (唤回主窗) ⏻ (退出) ✕ (关闭悬浮窗)
        btn_box = ctk.CTkFrame(drag_bar, fg_color="transparent")
        btn_box.pack(side="right", padx=6)

        home_btn = ctk.CTkButton(
            btn_box,
            text="🏠",
            width=24,
            height=24,
            font=("Segoe UI Emoji", 11),
            fg_color="transparent",
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BG_PILL,
            cursor="hand2",
            command=self._handle_home
        )
        home_btn.pack(side="left", padx=1)
        ux.bind(home_btn, "唤回主窗口")

        quit_btn = ctk.CTkButton(
            btn_box,
            text="⏻",
            width=24,
            height=24,
            font=("Segoe UI Emoji", 11),
            fg_color="transparent",
            text_color=Theme.DANGER,
            hover_color=Theme.DANGER_BG,
            cursor="hand2",
            command=self._handle_quit
        )
        quit_btn.pack(side="left", padx=1)
        ux.bind(quit_btn, "退出整个应用（会先确认）")

        close_btn = ctk.CTkButton(
            btn_box,
            text="✕",
            width=24,
            height=24,
            font=("Arial", 12, "bold"),
            fg_color="transparent",
            text_color=Theme.TEXT_MUTED,
            hover_color=Theme.DANGER_BG,
            cursor="hand2",
            command=self.destroy
        )
        close_btn.pack(side="left", padx=1)
        ux.bind(close_btn, "关闭这个悬浮窗（不影响主程序）")
        # Esc 关窗,和别的浮层一致
        self.bind("<Escape>", lambda _e: self.destroy())

        # 2. 任务列表容器
        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=1, column=0, sticky="nsew", padx=10, pady=8)
        content.grid_rowconfigure(2, weight=1)
        content.grid_columnconfigure(0, weight=1)

        # 考研倒计时小胶囊(取 settings.exam_date,与桌面挂件/经典版同源;
        # 此前写死 2026-12-19,用户改了考试日期这里也不跟着变)
        self.badge = ctk.CTkLabel(
            content,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.ACCENT,
            fg_color=Theme.ACCENT_BG,
            corner_radius=Theme.RADIUS_PILL,
            height=26
        )
        self.badge.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self._paint_countdown()
        ux.bind(self.badge, "考研倒计时跟随「桌面倒计时挂件」里设置的考试日期")

        # 今日学习时长行(与经典版悬浮窗同口径:study_time 自然日累计)
        self.study_lbl = ctk.CTkLabel(
            content,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.SUCCESS
        )
        self.study_lbl.grid(row=1, column=0, sticky="w", padx=(2, 0),
                            pady=(0, 4))
        self._paint_study()

        # 滚动任务列表
        self.scroll_tasks = ctk.CTkScrollableFrame(content, fg_color="transparent")
        self.scroll_tasks.grid(row=2, column=0, sticky="nsew")
        self.refresh_tasks()

    def _paint_countdown(self):
        """倒计时文案:未设置日期时给可操作的提示,而不是显示一个写死的日期。"""
        try:
            res = data_api.countdown_text(self.data_store.get("settings"))
            if res is None:
                self.badge.configure(text="🎯 未设置考研日期 · 点桌面挂件设置",
                                     text_color=Theme.TEXT_MUTED,
                                     fg_color=Theme.BG_PILL)
                return
            text, level = res
            is_light = ctk.get_appearance_mode().lower() == "light"
            color = data_api.COUNTDOWN_LEVEL_COLORS[level][
                0 if is_light else 1]
            self.badge.configure(text="🎯 " + text, text_color=color,
                                 fg_color=Theme.ACCENT_BG)
        except Exception:
            self.badge.configure(text="")

    def _paint_study(self):
        """今日学习时长行:0 秒不显示(与经典版悬浮窗同口径);
        有连续学习天数时并上「🔥N」(core study_streak 同口径)。"""
        try:
            total = data_api.get_study_seconds(
                self.data_store, dt.date.today().isoformat())
            if total > 0:
                streak = data_api.study_streak(self.data_store)
                mark = ""
                if streak >= 30:
                    mark = " 👑"
                elif streak >= 14:
                    mark = " 🌟"
                elif streak >= 7:
                    mark = " 💪"
                extra = f" · 🔥{streak} 天{mark}" if streak >= 1 else ""
                self.study_lbl.configure(
                    text=f"📖 今日学习 {data_api.format_hms(total)}{extra}")
            else:
                self.study_lbl.configure(text="")
        except Exception:
            pass

    def refresh_tasks(self):
        # 悬浮窗永远按真实今天显示/勾选(classic 版同语义):开窗时传入的
        # current_date 是快照,跨零点后继续用会把"今日待办"错挂在昨天
        self.current_date = dt.date.today().isoformat()
        self._paint_study()
        for w in self.scroll_tasks.winfo_children():
            w.destroy()

        sections = self.data_store.get("sections", [])
        has_task = False

        for sec in sections:
            sec_key = sec.get("key", "")
            items = data_api.get_items(self.data_store, self.current_date, sec_key)
            for item in items:
                if not item.get("done"):
                    has_task = True
                    row = ctk.CTkFrame(self.scroll_tasks, fg_color="transparent", height=28)
                    row.pack(fill="x", pady=2)

                    chk = ctk.CTkCheckBox(
                        row,
                        text="",
                        width=18,
                        checkbox_width=16,
                        checkbox_height=16,
                        corner_radius=4,
                        border_color=Theme.ACCENT,
                        fg_color=Theme.SUCCESS,
                        command=lambda k=sec_key, it=item: self._handle_toggle(k, it)
                    )
                    chk.pack(side="left", padx=(2, 6))

                    is_sch = item.get("kind") == "schedule"
                    txt = item.get("text", "")
                    disp_txt = f"🔁 {txt}" if is_sch and not txt.startswith("🔁") else txt
                    due = item.get("due", "")
                    if due and not is_sch:
                        disp_txt = f"⏰{due} {disp_txt}"

                    lbl = ctk.CTkLabel(
                        row,
                        text=disp_txt,
                        font=Theme.font_caption(),
                        text_color=Theme.TEXT_PRIMARY,
                        anchor="w"
                    )
                    lbl.pack(side="left", fill="x", expand=True)
                    # 悬浮窗只有 290px 宽,长标题必须省略号收尾并给出全文提示
                    full = disp_txt
                    try:
                        # 未 map 时 winfo_width 是 1,别拿它当窗口宽度用
                        w = self.winfo_width()
                        if w <= 40:
                            w = 290
                        shown = ux.fit_text(lbl, full, max(60, w - 70))
                        if shown != full:
                            ux.bind(lbl, full)
                    except Exception:
                        pass

        if not has_task:
            empty = ctk.CTkLabel(
                self.scroll_tasks,
                text="🎉 今日待办全部清空！",
                font=Theme.font_caption(),
                text_color=Theme.SUCCESS
            )
            empty.pack(pady=30)

    def _handle_toggle(self, sec_key, item):
        # date 显式跟随悬浮窗日期:主窗可能正翻看别的日期,不能借用它的 current_date
        if self.on_toggle_task:
            self.on_toggle_task(sec_key, item, True, date=self.current_date)
        self.after(200, self.refresh_tasks)

    def _handle_home(self):
        try:
            self.master.deiconify()
            self.master.lift()
        except Exception:
            pass

    def _handle_quit(self):
        import tkinter.messagebox as mb
        if mb.askyesno("退出", "确定退出潼讯便签吗?", parent=self):
            self.master.destroy()

    def _start_drag(self, event):
        # 记录"指针相对窗口左上角"的偏移。原来存的是相对被点子控件的偏移,
        # 从标题文字上按下时窗口会瞬间跳一截(event.x 是子控件内坐标)。
        try:
            self._offset_x = event.x_root - self.winfo_x()
            self._offset_y = event.y_root - self.winfo_y()
        except Exception:
            self._offset_x = event.x
            self._offset_y = event.y

    def _do_drag(self, event):
        x = event.x_root - self._offset_x
        y = event.y_root - self._offset_y
        self.geometry(f"+{x}+{y}")
