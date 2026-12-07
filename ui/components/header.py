# -*- coding: utf-8 -*-
"""现代化顶部状态栏与操作控制组件
"""
import datetime as dt
import customtkinter as ctk
from ui.theme_facade import Theme  # 门面:按 ui_mode 注入 modern2/jimi 主题
from ui.theme import blend_color   # 纯 hex 混色工具,与门面选哪套调色板无关
from ui.components import ux

_WARN_HOVER_CACHE = {}


def _warn_hover():
    """计时中胶囊的悬停色:跟随当前主题的 WARNING 色加深,而不是写死一个橙。"""
    light, dark = Theme.WARNING
    key = (light, dark)
    if key not in _WARN_HOVER_CACHE:
        _WARN_HOVER_CACHE[key] = (blend_color(light, "#000000", 0.18),
                                  blend_color(dark, "#FFFFFF", 0.18))
    return _WARN_HOVER_CACHE[key]


class Header(ctk.CTkFrame):
    def __init__(self, master, current_date, on_date_change, on_toggle_timer, on_filter_change, on_study_key=None, on_activity=None, **kwargs):
        super().__init__(
            master,
            fg_color=Theme.BG_CARD,
            height=106,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            **kwargs
        )
        self.current_date = current_date
        self.on_date_change = on_date_change
        self.on_toggle_timer = on_toggle_timer
        self.on_study_key=on_study_key
        self.on_activity=on_activity
        self.on_filter_change = on_filter_change
        self._shortcut_bindings = []

        self._build_ui()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        # 1. 左侧日期导航
        date_box = ctk.CTkFrame(self, fg_color="transparent")
        date_box.grid(row=0, column=0, sticky="w", padx=(16, 8), pady=(12, 4))

        self.prev_btn = ctk.CTkButton(
            date_box,
            text="◀",
            width=32,
            height=32,
            font=Theme.font_bold(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2",
            command=self._prev_day
        )
        self.prev_btn.pack(side="left", padx=(0, 6))
        ux.bind(self.prev_btn, "前一天")

        self.date_label = ctk.CTkButton(
            date_box,
            text=self._format_date_text(self.current_date),
            font=Theme.font_bold(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2",
            command=self._goto_today
        )
        self.date_label.pack(side="left", padx=(0, 6))
        ux.bind(self.date_label, "点一下回到今天 · 滚轮切换前后天")
        self.date_label.bind("<MouseWheel>", self._on_wheel)

        self.next_btn = ctk.CTkButton(
            date_box,
            text="▶",
            width=32,
            height=32,
            font=Theme.font_bold(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2",
            command=self._next_day
        )
        self.next_btn.pack(side="left")
        ux.bind(self.next_btn, "后一天")
        # 键盘翻日:Alt+←/→ 在输入框里也不冲突
        try:
            top = self.winfo_toplevel()
            for sequence, command in (("<Alt-Left>", lambda _e: self._prev_day()),
                                      ("<Alt-Right>", lambda _e: self._next_day())):
                binding = top.bind(sequence, command, add="+")
                self._shortcut_bindings.append((top, sequence, binding))
        except Exception:
            pass

        # 2. 中间：进度指示条
        progress_box = ctk.CTkFrame(self, fg_color="transparent")
        progress_box.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))

        prog_info = ctk.CTkFrame(progress_box, fg_color="transparent")
        prog_info.pack(fill="x", pady=(0, 4))

        self.prog_title = ctk.CTkLabel(
            prog_info,
            text="当日任务进度",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_SECONDARY
        )
        self.prog_title.pack(side="left")

        self.prog_stats = ctk.CTkLabel(
            prog_info,
            text="0 / 0 (0%)",
            font=Theme.font_bold(),
            text_color=Theme.ACCENT
        )
        self.prog_stats.pack(side="right")

        self.progress_bar = ctk.CTkProgressBar(
            progress_box,
            height=8,
            corner_radius=4,
            progress_color=Theme.SUCCESS,
            fg_color=Theme.BG_PILL
        )
        self.progress_bar.pack(fill="x")
        self.progress_bar.set(0)

        # 3. 右侧：搜索输入框 & 计时胶囊
        right_box = ctk.CTkFrame(self, fg_color="transparent")
        right_box.grid(row=0, column=1, sticky="e", padx=(8, 16), pady=(12, 4))

        # 搜索过滤框
        self._filter_job = None
        self._filter_sent = ""
        self.search_entry = ctk.CTkEntry(
            self,
            placeholder_text="搜索本日任务 · Ctrl+F",
            width=230,
            height=34,
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON
        )
        self.search_entry.grid(row=1, column=1, sticky="ew", padx=(16, 16), pady=(0, 12))
        self.search_entry.bind("<KeyRelease>", self._on_search_key)
        self.search_entry.bind("<Escape>", self._clear_search)
        ux.bind(self.search_entry,
                "按任务文字 / 标签过滤所选日期的看板\nCtrl+F 快速聚焦，Esc 清空")

        # 顶栏计时胶囊按钮
        self.timer_btn = ctk.CTkButton(
            right_box,
            text="▶ 开始学习",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER,
            text_color="#FFFFFF",
            height=34,
            width=168,
            corner_radius=Theme.RADIUS_PILL,
            cursor="hand2",
            command=self.on_toggle_timer
        )
        self.timer_btn.pack(side="left")
        for label,cmd,tip in (('归属',self.on_study_key,'选择全局计时归属的学科'),('活动',self.on_activity,'写下正在做什么，结束后生成完成任务')):
            if cmd:
                btn=ctk.CTkButton(right_box,text=label,width=44,height=30,font=Theme.font_caption(),
                    fg_color=Theme.BG_PILL,text_color=Theme.TEXT_PRIMARY,hover_color=Theme.BORDER,command=cmd)
                btn.pack(side='left',padx=(5,0))
                ux.bind(btn,tip)
        ux.bind(self.timer_btn, "开始 / 暂停今日学习计时（跨 0 点自动按自然日归账）")
        try:
            binding = top.bind("<Control-f>", self._focus_search, add="+")
            self._shortcut_bindings.append((top, "<Control-f>", binding))
        except Exception:
            pass

    def _focus_search(self, _event=None):
        try:
            self.search_entry.focus_set()
            self.search_entry.icursor("end")
        except Exception:
            pass
        return "break"

    def _format_date_text(self, date_str):
        try:
            d = dt.date.fromisoformat(date_str)
            weekday_str = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][d.weekday()]
            today_str = dt.date.today().isoformat()
            prefix = "📌 今天 · " if date_str == today_str else ""
            return f"{prefix}{d.strftime('%Y-%m-%d')} ({weekday_str})"
        except Exception:
            return date_str

    def _prev_day(self):
        d = dt.date.fromisoformat(self.current_date) - dt.timedelta(days=1)
        self.set_date(d.isoformat())

    def _next_day(self):
        d = dt.date.fromisoformat(self.current_date) + dt.timedelta(days=1)
        self.set_date(d.isoformat())

    def _on_wheel(self, event):
        """日期胶囊上滚轮切天:上滚前一天,下滚后一天。"""
        if event.delta > 0:
            self._prev_day()
        elif event.delta < 0:
            self._next_day()

    def _goto_today(self):
        self.set_date(dt.date.today().isoformat())

    def set_date(self, date_str):
        self.current_date = date_str
        self.date_label.configure(text=self._format_date_text(date_str))
        if self.on_date_change:
            self.on_date_change(date_str)

    def update_progress(self, done_count, total_count):
        if total_count == 0:
            ratio = 0.0
            # "0 / 0 (0%)" 看起来像坏了;直接说明今天还没安排
            stats_text = "本日暂无安排"
        else:
            ratio = min(1.0, done_count / total_count)
            stats_text = f"{done_count} / {total_count} ({int(ratio * 100)}%)"
        self.progress_bar.set(ratio)
        self.prog_stats.configure(text=stats_text)

    def update_timer_display(self, is_running, elapsed_seconds, key_name=None):
        m, s = divmod(int(elapsed_seconds), 60)
        h, m = divmod(m, 60)
        time_str = f"{h:02d}:{m:02d}:{s:02d}"
        target = f"[{key_name}] " if key_name else ""
        if is_running:
            self.timer_btn.configure(
                text=f"⏸ {target}{time_str}",
                fg_color=Theme.WARNING,
                hover_color=_warn_hover()
            )
        else:
            if elapsed_seconds > 0:
                self.timer_btn.configure(
                    text=f"▶ {target}{time_str}",
                    fg_color=Theme.ACCENT,
                    hover_color=Theme.ACCENT_HOVER
                )
            else:
                self.timer_btn.configure(
                    text="▶ 00:00:00",
                    fg_color=Theme.ACCENT,
                    hover_color=Theme.ACCENT_HOVER
                )

    def _on_search_key(self, event=None):
        """输入停 180ms 后才真正重建看板:每敲一个字符就整页重排,又闪又卡。"""
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except Exception:
                pass
        try:
            self._filter_job = self.after(180, self._emit_filter)
        except Exception:
            self._emit_filter()

    def _emit_filter(self):
        self._filter_job = None
        try:
            val = self.search_entry.get().strip().lower()
        except Exception:
            return
        if val == self._filter_sent:
            return
        self._filter_sent = val
        if self.on_filter_change:
            self.on_filter_change(val)

    def _clear_search(self, event=None):
        try:
            if self.search_entry.get():
                self.search_entry.delete(0, "end")
                self._emit_filter()
        except Exception:
            pass

    def destroy(self):
        for top, sequence, binding in self._shortcut_bindings:
            try:
                top.unbind(sequence, binding)
            except Exception:
                pass
        self._shortcut_bindings.clear()
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except Exception:
                pass
            self._filter_job = None
        super().destroy()
