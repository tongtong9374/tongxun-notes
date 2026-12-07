"""看板内的每日行动建议：剩余工作量、时间预算与清单复制。"""
import datetime as dt
import tkinter as tk
import customtkinter as ctk

from core.planner import build_day_plan, action_plan_text
from ui.theme_facade import Theme
from ui.components import ux


class DayPlan(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, **kwargs):
        super().__init__(master, fg_color=Theme.BG_CARD, corner_radius=Theme.RADIUS_CARD,
                         border_width=1, border_color=Theme.BORDER, **kwargs)
        self.data_store = data_store
        self.current_date = current_date
        self._copy_job = None
        self._compact = None
        self.grid_columnconfigure(0, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 5))
        head.grid_columnconfigure(0, weight=1)
        self.head = head
        title = "今日行动" if current_date == dt.date.today().isoformat() else "本日计划"
        self.title_lbl = ctk.CTkLabel(head, text=title, font=Theme.font_headline(), text_color=Theme.TEXT_PRIMARY)
        self.title_lbl.grid(row=0, column=0, sticky="w")
        self.actions = ctk.CTkFrame(head, fg_color="transparent")
        self.actions.grid(row=0, column=1, sticky="e")
        self.budget_menu = ctk.CTkOptionMenu(
            self.actions, values=["时间不限", "我有 15 分钟", "我有 30 分钟", "我有 60 分钟"],
            width=122, height=28, font=Theme.font_caption(),
            fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
            button_color=Theme.BG_PILL, button_hover_color=Theme.BORDER,
            command=self._change_budget)
        self.budget_menu.grid(row=0, column=0, padx=(0, 8))
        remembered = getattr(self.winfo_toplevel(), "_plan_budget", "时间不限")
        self.budget_menu.set(remembered if remembered in self.budget_menu.cget("values") else "时间不限")
        self.copy_btn = ctk.CTkButton(
            self.actions, text="复制行动清单", width=108, height=28,
            font=Theme.font_caption(), fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER, command=self._copy_plan)
        self.copy_btn.grid(row=0, column=1, padx=(0, 8))
        self.focus_btn = ctk.CTkButton(self.actions, text="去专注", width=72, height=28,
            font=Theme.font_caption(), fg_color=Theme.ACCENT_BG, text_color=Theme.ACCENT,
            hover_color=Theme.BG_PILL, command=self._prepare_focus)
        self.focus_btn.grid(row=0, column=2)
        ux.bind(self.focus_btn, "带入下一项任务和学科到专注工作台，点击开始后才计时。\n仅今天可用；不会自动勾选原任务。")
        ux.bind(self.budget_menu, "只筛选下一项建议，不隐藏其他任务。先看置顶，再看截止时间；未填预估会明确提示。")
        self.summary_lbl = ctk.CTkLabel(self, anchor="w", text="", font=Theme.font_caption(),
                                         text_color=Theme.TEXT_SECONDARY)
        self.summary_lbl.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 4))
        self.next_lbl = ctk.CTkLabel(self, text="", anchor="w", justify="left",
                                   font=Theme.font_bold(), text_color=Theme.ACCENT, wraplength=650)
        self.next_lbl.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 3))
        ux.bind(self.next_lbl, lambda: (self.plan.get('candidate') or {}).get('text', ''))
        self.reason_lbl = ctk.CTkLabel(self, text="", anchor="w", justify="left",
                                     font=Theme.font_caption(), text_color=Theme.TEXT_MUTED,
                                     wraplength=650)
        self.reason_lbl.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 10))
        self.timebox_lbl = ctk.CTkLabel(self, text="", anchor="w", justify="left",
            font=Theme.font_caption(), text_color=Theme.TEXT_SECONDARY, wraplength=650)
        self.timebox_lbl.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.progress = ctk.CTkProgressBar(self, height=4, progress_color=Theme.ACCENT,
                                          fg_color=Theme.BG_PILL)
        self.progress.grid(row=5, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.bind("<Configure>", self._resize, add="+")
        self.refresh()

    def _resize(self, event):
        if event.widget not in (self, self._canvas):
            return
        logical = self._reverse_widget_scaling(self.winfo_width())
        width = max(160, logical - 32)
        self.next_lbl.configure(wraplength=width)
        self.reason_lbl.configure(wraplength=width)
        self.summary_lbl.configure(wraplength=width)
        self.timebox_lbl.configure(wraplength=width)
        compact = logical < 620
        if compact != self._compact:
            self._compact = compact
            self.actions.grid(row=1 if compact else 0, column=0 if compact else 1,
                              columnspan=2 if compact else 1, sticky="w" if compact else "e",
                              pady=(6, 0) if compact else 0)

    def _change_budget(self, value):
        self.winfo_toplevel()._plan_budget = value
        self.refresh()

    def refresh(self):
        self.title_lbl.configure(text="今日行动" if self.current_date == dt.date.today().isoformat() else "本日计划")
        budget_text = self.budget_menu.get()
        budget = None if budget_text == "时间不限" else int(budget_text.split()[1])
        self.plan = build_day_plan(self.data_store, self.current_date, budget)
        p = self.plan
        self.progress.set(p['completed'] / p['total'] if p['total'] else 0)
        self.focus_btn.configure(state="normal" if p['candidate'] and self.current_date == dt.date.today().isoformat() else "disabled")
        if budget is not None:
            if p['timebox']:
                tasks = ' → '.join(f"{self._short_title(item['text'], 42)}（{item['estimated_minutes']}分钟）" for item in p['timebox'])
                text = f"这段空档可安排：{tasks}\n共约 {p['timebox_minutes']} 分钟 · 留余 {p['remaining_minutes']} 分钟 · 最多推荐 3 项"
            else:
                text = "这段空档暂无已知用时合适的组合；可先补预估或拆成小任务。"
            self.timebox_lbl.configure(text=text)
            self.timebox_lbl.grid()
        else:
            self.timebox_lbl.grid_remove()
        summary = f"已完成 {p['completed']}/{p['total']}   ·   待办 {len(p['pending'])} 项   ·   预估 {p['estimated_minutes']} 分钟"
        if p["unknown_estimates"]:
            summary += f"（另 {p['unknown_estimates']} 项未填预估）"
        self.summary_lbl.configure(text=summary)
        candidate = p["candidate"]
        if candidate:
            self.next_lbl.configure(text=f"下一步  ·  {candidate['section']} / {self._short_title(candidate['text'], 80)}")
            reasons = []
            if candidate.get("pinned"):
                reasons.append("你置顶的任务")
            if candidate["due_minutes"] is not None:
                reasons.append(("已过截止 " if candidate["overdue"] else "截止 ") + candidate["due"])
            est = candidate["estimated_minutes"]
            reasons.append(f"预估 {est} 分钟" if est is not None else "未填预估，开始前请自行判断用时")
            if budget is not None and est is not None:
                reasons.append(f"适合当前 {budget} 分钟空档")
            self.reason_lbl.configure(text=" · ".join(reasons))
        elif p["pending"]:
            self.next_lbl.configure(text="这段空档较短，先拆分任务或选择「时间不限」")
            self.reason_lbl.configure(text="现有待办的预估用时都超过当前空档；全天任务仍保留在下方。")
        else:
            self.next_lbl.configure(text="这天的任务都完成了，留一点时间复盘。" if p["total"] else "从一件小事开始，写下这天的第一个任务。")
            self.reason_lbl.configure(text="添加任务时写 ~25 可记录预估分钟；建议只做参考，你可以按自己的节奏安排。")

    def _copy_plan(self):
        self.refresh()
        try:
            self.clipboard_clear()
            self.clipboard_append(action_plan_text(self.plan))
            self.copy_btn.configure(text="已复制")
        except tk.TclError:
            self.copy_btn.configure(text="复制失败，请重试")
        if self._copy_job:
            self.after_cancel(self._copy_job)
        self._copy_job = self.after(1800, self._restore_copy)

    def _prepare_focus(self):
        self.refresh()
        from ui.plan_actions import prepare_focus
        result = prepare_focus(self.winfo_toplevel(), self.plan['candidate'], self.current_date)
        if not result[0] and self.winfo_exists():
            self.reason_lbl.configure(text=result[1])
        return result

    @staticmethod
    def _short_title(value, limit):
        value = ' '.join(str(value).split())
        return value if len(value) <= limit else value[:limit - 1] + '…'

    def _restore_copy(self):
        self._copy_job = None
        self.copy_btn.configure(text="复制行动清单")

    def destroy(self):
        if self._copy_job:
            self.after_cancel(self._copy_job)
            self._copy_job = None
        super().destroy()
