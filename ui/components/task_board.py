# -*- coding: utf-8 -*-
"""按日任务看板：紧凑工具区、状态筛选与可滚动的响应式学科卡片。"""
import customtkinter as ctk
from ui.theme_facade import Theme
from ui.components import ux
from ui.components.task_card import TaskCard
from ui.components.day_plan import DayPlan


class TaskBoard(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, on_add_task, on_toggle_task, on_delete_task,
                 on_postpone_task=None, on_pin_task=None, on_copy_day_text=None,
                 on_change_color=None, on_open_color_settings=None, filter_keyword="", on_due_task=None,
                 on_carry_yesterday=None, on_import_table=None, on_export_excel=None, on_section_menu=None, on_item_menu=None, on_edit_task=None, on_recurring_task=None, **kwargs):
        super().__init__(master, fg_color="transparent", corner_radius=0, **kwargs)
        self.data_store = data_store
        self.current_date = current_date
        self.on_section_menu = on_section_menu
        self.on_item_menu = on_item_menu
        self.on_edit_task = on_edit_task
        self.on_recurring_task=on_recurring_task
        self.on_add_task = on_add_task
        self.on_toggle_task = on_toggle_task
        self.on_delete_task = on_delete_task
        self.on_postpone_task = on_postpone_task
        self.on_pin_task = on_pin_task
        self.on_due_task = on_due_task
        self.on_carry_yesterday = on_carry_yesterday
        self.on_copy_day_text = on_copy_day_text
        self.on_change_color = on_change_color
        self.on_open_color_settings = on_open_color_settings
        self.on_import_table = on_import_table
        self.on_export_excel = on_export_excel
        self.filter_keyword = filter_keyword
        self.status_filter = getattr(master, "_task_board_status", "全部")
        if self.status_filter not in ("全部", "待办", "完成"):
            self.status_filter = "全部"
        self.cards = {}
        self._columns = None
        self._copy_job = None
        self._toolbar_columns = None
        self._toolbar_buttons = []
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build_toolbar()
        self.day_plan = DayPlan(self, self.data_store, self.current_date)
        self.day_plan.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 12))
        self._build_grid()

    def _build_toolbar(self):
        toolbar = ctk.CTkFrame(self, fg_color="transparent")
        toolbar.grid(row=0, column=0, sticky="ew", padx=8, pady=(0, 8))
        toolbar.grid_columnconfigure(0, weight=1)
        title_box = ctk.CTkFrame(toolbar, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ctk.CTkLabel(title_box, text="每日任务", font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(side="left")
        self.status_switch = ctk.CTkSegmentedButton(
            title_box, values=["全部", "待办", "完成"], width=186, height=30,
            font=Theme.font_caption(), fg_color=Theme.BG_PILL,
            selected_color=Theme.ACCENT, selected_hover_color=Theme.ACCENT_HOVER,
            unselected_color=Theme.BG_PILL, unselected_hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY, text_color_disabled=Theme.TEXT_MUTED,
            command=self._set_status)
        self.status_switch.set(self.status_filter)
        self.status_switch.pack(side="right")
        ux.bind(self.status_switch, "只筛选当前日期的任务；完成和删除操作后仍保留筛选条件")

        actions = ctk.CTkFrame(toolbar, fg_color="transparent")
        self.toolbar_actions = actions
        actions.grid(row=1, column=0, sticky="ew")
        self.copy_btn = self._tool_button(actions, "复制本日清单", self._handle_copy_checklist,
            "把所选日期的全部任务、完成状态与学习时长复制成纯文本")
        if self.on_open_color_settings:
            self._tool_button(actions, "卡片配色", self.on_open_color_settings,
                "统一设置各学科卡片颜色，也可点卡片标题左侧彩点")
        if self.on_import_table:
            self._tool_button(actions, "导入任务表", self.on_import_table,
                "从 xlsx / csv 批量导入任务，自动识别日期、时间与分类列")
        if self.on_export_excel:
            self._tool_button(actions, "导出 Excel", self.on_export_excel,
                "导出长期日程清单与每日完成记录")
        hint = ctk.CTkLabel(actions, text="输入帮助 ⓘ", font=Theme.font_caption(),
                            text_color=Theme.TEXT_MUTED)
        self.input_hint = hint
        hint.grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ux.bind(hint, "添加任务：~45 预估分钟 · @分类 · #21:30 截止时间\n"
                      "末尾加空格和 * 置顶；回车添加，双击任务文字编辑内容；任务菜单可改备注和完成时间")
        actions.bind("<Configure>", self._layout_toolbar, add="+")

    def _tool_button(self, parent, text, command, tip):
        btn = ctk.CTkButton(parent, text=text, command=command, width=92, height=30,
            font=Theme.font_caption(), fg_color=Theme.BG_CARD, text_color=Theme.TEXT_SECONDARY,
            hover_color=Theme.BG_PILL, border_width=1, border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON, cursor="hand2")
        index = len(self._toolbar_buttons)
        self._toolbar_buttons.append(btn)
        btn.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0, 6), pady=3)
        ux.bind(btn, tip)
        return btn

    def _layout_toolbar(self, event):
        if event.widget not in (self.toolbar_actions, self.toolbar_actions._canvas):
            return
        columns = 4 if self.toolbar_actions.winfo_width() >= self._apply_widget_scaling(610) else 2
        if columns == self._toolbar_columns:
            return
        self._toolbar_columns = columns
        for column in range(4):
            self.toolbar_actions.grid_columnconfigure(column, weight=1 if column < columns else 0)
        for index, button in enumerate(self._toolbar_buttons):
            button.grid(row=index // columns, column=index % columns, sticky="ew", padx=(0, 6), pady=3)
        self.input_hint.grid(row=(len(self._toolbar_buttons) + columns - 1) // columns,
                             column=0, columnspan=columns, sticky="w", pady=(4, 0))

    def _set_status(self, value):
        if value not in ("全部", "待办", "完成") or value == self.status_filter:
            return
        self.status_filter = value
        # 父容器在任务更新时保持不变，筛选无需污染用户数据库。
        self.master._task_board_status = value
        self.scroll_frame.destroy()
        self.cards = {}
        self._columns = None
        self._build_grid()

    def _handle_copy_checklist(self):
        if not self.on_copy_day_text:
            return
        self.on_copy_day_text()
        if self._copy_job is not None:
            self.after_cancel(self._copy_job)
        self.copy_btn.configure(text="已复制 ✓", fg_color=Theme.SUCCESS_BG,
                                text_color=Theme.SUCCESS)
        self._copy_job = self.after(2000, self._reset_copy_button)

    def _reset_copy_button(self):
        self._copy_job = None
        if self.winfo_exists() and self.copy_btn.winfo_exists():
            self.copy_btn.configure(text="复制本日清单", fg_color=Theme.BG_CARD,
                                    text_color=Theme.TEXT_SECONDARY)

    def _empty_state(self, title, detail):
        box = ctk.CTkFrame(self.scroll_frame, fg_color=Theme.BG_CARD,
                           corner_radius=Theme.RADIUS_CARD, border_width=1,
                           border_color=Theme.BORDER)
        box.grid(row=0, column=0, sticky="ew", padx=8, pady=16)
        ctk.CTkLabel(box, text=title, font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(padx=24, pady=(24, 4))
        ctk.CTkLabel(box, text=detail, font=Theme.font_body(),
                     text_color=Theme.TEXT_SECONDARY, wraplength=430,
                     justify="center").pack(padx=24, pady=(0, 24))

    def _build_grid(self):
        from core import data as data_api
        self.scroll_frame = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll_frame.grid(row=2, column=0, sticky="nsew")
        self.scroll_frame.grid_columnconfigure(0, weight=1)
        sections = self.data_store.get("sections", [])
        if not sections:
            self._empty_state("从一个学科开始", "点左侧「新建学科分类」建立分类，就可以添加任务、记录专注时间。")
            return
        kw = self.filter_keyword.lower().strip() if self.filter_keyword else ""
        for sec in sections:
            sec_key = sec.get("key", "")
            tasks = data_api.get_items(self.data_store, self.current_date, sec_key)
            local_kw = getattr(self.winfo_toplevel(), "_filter", {}).get(sec_key, "")
            if local_kw:
                tasks = [t for t in tasks if local_kw in str(t.get("text", "")).lower()]
            if kw:
                tasks = [t for t in tasks if any(kw in str(t.get(k, "")).lower()
                                                for k in ("text", "tag", "note"))]
            if self.status_filter != "全部":
                want_done = self.status_filter == "完成"
                tasks = [t for t in tasks if bool(t.get("done")) == want_done]
            if (kw or self.status_filter != "全部") and not tasks:
                continue
            card = TaskCard(
                self.scroll_frame, section=sec, tasks=tasks,
                on_add_task=self.on_add_task, on_toggle_task=self.on_toggle_task,
                on_delete_task=self.on_delete_task, on_postpone_task=self.on_postpone_task,
                on_pin_task=self.on_pin_task, on_due_task=self.on_due_task,
                on_carry_yesterday=self.on_carry_yesterday, on_change_color=self.on_change_color,
                on_section_menu=self.on_section_menu, on_item_menu=self.on_item_menu, on_edit_task=self.on_edit_task,
                on_recurring_task=self.on_recurring_task,
                collapsed=sec_key in getattr(self.winfo_toplevel(), "_collapsed", set()),
                width=300, height=235)
            self.cards[sec_key] = card
            card.update_study_seconds(data_api.study_view_seconds(self.data_store, self.current_date, key=sec_key))
        if not self.cards:
            title = "没有匹配的任务" if kw else ("本日待办已清空" if self.status_filter == "待办" else "还没有完成记录")
            self._empty_state(title, "清空搜索或切换为「全部」，即可重新查看本日任务。")
            return
        self.scroll_frame.bind("<Configure>", self._reflow_cards, add="+")
        self._reflow_cards()

    def _reflow_cards(self, event=None):
        if not self.cards:
            return
        width = self.scroll_frame.winfo_width()
        # 控件测量是物理像素，阈值随系统缩放变化。
        cols = 2 if width >= self._apply_widget_scaling(700) else 1
        if cols == self._columns:
            return
        self._columns = cols
        self.scroll_frame.grid_columnconfigure(0, weight=1, uniform="cards")
        self.scroll_frame.grid_columnconfigure(1, weight=1 if cols == 2 else 0,
                                               minsize=0, uniform="cards" if cols == 2 else "")
        for idx, card in enumerate(self.cards.values()):
            card.grid(row=idx // cols, column=idx % cols, padx=8, pady=(0, 12), sticky="nsew")

    def refresh_study_times(self):
        from core import data as data_api
        for key, card in self.cards.items():
            if card.winfo_exists():
                card.update_study_seconds(data_api.study_view_seconds(self.data_store, self.current_date, key=key))

    def destroy(self):
        if self._copy_job is not None:
            try:
                self.after_cancel(self._copy_job)
            except Exception:
                pass
        super().destroy()
