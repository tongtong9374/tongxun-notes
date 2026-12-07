# -*- coding: utf-8 -*-
"""单学科任务卡片组件 (Bento Grid 单元)
采用专属轻彩马卡龙调色板 (拒绝单调太素)，支持 ~45 预估时长语法、一键顺延明日、置顶、完成戳与全状态响应。
"""
import re
import datetime as dt
import customtkinter as ctk
# 主题走门面:同一份卡片实现要在 modern2 与 jimi 下各按自己的调色板渲染
# (此前直连 ui.theme,导致 jimi 即使做了"跟随用户主题",卡片仍是 2.0 调色)
from ui.theme_facade import Theme
from ui.components import ux
from core import data as data_api

class TaskItemRow(ctk.CTkFrame):
    """单条任务行 (采用微卡片独立白底，增强视觉层次)"""
    def __init__(self, master, task, index, on_toggle, on_delete, on_postpone=None, on_pin=None, on_due=None, on_item_menu=None, on_edit_task=None, **kwargs):
        is_done = task.get("done", False)
        # 未完成采用干净独立的卡片底色，已完成略微半透明弱化
        row_bg = Theme.BG_CARD if not is_done else "transparent"

        super().__init__(
            master,
            fg_color=row_bg,
            corner_radius=8,
            height=40,
            **kwargs
        )
        self.task = task
        self.index = index
        self.on_toggle = on_toggle
        self.on_delete = on_delete
        self.on_postpone = on_postpone
        self.on_pin = on_pin
        self.on_due = on_due
        self.on_item_menu = on_item_menu
        self.on_edit_task = on_edit_task

        self._build_ui()

    def _build_ui(self):
        is_done = self.task.get("done", False)
        is_pinned = self.task.get("pinned", False)

        # 1. 勾选复选框
        self.chk = ctk.CTkCheckBox(
            self,
            text="",
            width=20,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
            border_width=2,
            border_color=Theme.ACCENT if not is_done else Theme.SUCCESS,
            fg_color=Theme.SUCCESS,
            hover_color=Theme.SUCCESS_BG,
            command=self._on_check
        )
        self.chk.pack(side="left", padx=(8, 6))
        if is_done:
            self.chk.select()
        else:
            self.chk.deselect()

        # 置顶标识
        if is_pinned and not is_done:
            pin_lbl = ctk.CTkLabel(
                self,
                text="📌",
                font=("Segoe UI Emoji", 11),
                text_color=Theme.WARNING
            )
            pin_lbl.pack(side="left", padx=(0, 4))

        # 2. 任务文字
        text = self.task.get("text", "")
        is_schedule = self.task.get("kind") == "schedule"
        display_text = f"🔁 {text}" if is_schedule and not text.startswith("🔁") else text
        text_color = Theme.TEXT_DONE if is_done else Theme.TEXT_PRIMARY

        self.text_label = ctk.CTkLabel(
            self,
            text=display_text,
            font=Theme.font_body(),
            text_color=text_color,
            anchor="w"
        )
        self.text_label.pack(side="left", fill="x", expand=True)
        # 长标题防护:整行按 pack 顺序分配宽度,标题过长会把右侧的顺延/置顶/删除
        # 按钮整个推出可视区(实测 20+ 字必现,用户只能删不掉)。这里按行实际
        # 宽度做省略号截断,并在截断时挂上全文悬停提示。
        self._full_text = display_text
        self._tip = None
        self._fitted_w = -1
        self._reserve = None
        # 双击任务文字改截止时间(三代对齐;仅普通任务)
        if self.on_due and not is_schedule:
            self.text_label.configure(cursor="hand2")
            self.text_label.bind(
                "<Double-Button-1>",
                lambda _e: self.on_due(self.task))
            ux.bind(self.text_label, "双击编辑内容；任务菜单可设置截止时间" if self.on_edit_task else "双击设置 / 清除截止时间")

        # 2.5 截止时间 Badge(未完成且有 due 时显示,三代对齐;
        #     逾期红显+“已逾期”字样,未逾期中性色——classic 同语义,夜班2 dev23)
        due = self.task.get("due", "")
        if due and not is_done:
            overdue = data_api.is_overdue(self.task)
            due_badge = ctk.CTkLabel(
                self,
                text=f"⏰ {due} 已逾期" if overdue else f"⏰ {due}",
                font=Theme.font_caption(),
                text_color=Theme.DANGER if overdue else Theme.TEXT_SECONDARY,
                fg_color=Theme.DANGER_BG if overdue else Theme.BG_PILL,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            due_badge.pack(side="left", padx=3)

        # 3. 预估时长 Badge (~est)
        est = self.task.get("est")
        self._b_est = self._b_tag = self._b_time = None
        if est:
            est_badge = ctk.CTkLabel(
                self,
                text=f"⏱️ ~{est}m",
                font=Theme.font_caption(),
                text_color=Theme.INFO,
                fg_color=Theme.INFO_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            est_badge.pack(side="left", padx=3)
            self._b_est = est_badge

        # 4. 标签 Chip
        tag = self.task.get("tag", "")
        if not tag and is_schedule:
            freq = self.task.get("freq", "")
            if freq == "daily":
                tag = "每日"
            elif freq == "weekly":
                tag = "每周"
            elif freq == "monthly":
                tag = "每月"
            else:
                tag = "例行"
        if tag:
            tag_badge = ctk.CTkLabel(
                self,
                text=tag,
                font=Theme.font_caption(),
                text_color=Theme.ACCENT,
                fg_color=Theme.ACCENT_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            tag_badge.pack(side="left", padx=3)
            self._b_tag = tag_badge

        # 5. 完成时间 Badge
        done_at = self.task.get("done_at", "")
        start_at = self.task.get("start_at", "")
        if is_done and done_at:
            rng = f"{start_at}-{done_at}" if start_at else done_at
            time_badge = ctk.CTkLabel(
                self,
                text=f"✓ {rng}",
                font=Theme.font_caption(),
                text_color=Theme.SUCCESS,
                fg_color=Theme.SUCCESS_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            time_badge.pack(side="left", padx=3)
            self._b_time = time_badge

        # 行宽紧张时可让位的徽标(按让位先后排:标签 → 完成时间 → 预估)。
        detail=[]
        if self.task.get('note'):
            detail.append('备注：'+self.task['note'])
        if is_done and start_at and done_at and est:
            begin=data_api._hm_minutes(start_at)
            end=data_api._hm_minutes(done_at)
            if begin is not None and end is not None:
                actual=(end-begin)%(24*60)
                detail.append(f'预估 {est} 分钟 · 实际 {actual} 分钟'+(' · 超过预估' if actual>est else ''))
        if detail:
            note=ctk.CTkLabel(self,text='📝',width=20,font=Theme.font_caption(),text_color=Theme.TEXT_SECONDARY)
            note.pack(side='left',padx=2)
            ux.bind(note,'\n'.join(detail))
        # 徽标全开时占位 550px 左右,卡片只有 ~470px,不让位标题就会被压成
        # 一个孤零零的"…"——那比不截断还读不出是什么任务。
        # 复位必须用字面 pack 参数:pack_forget 后裸调 pack() 会丢 padx,
        # 而 pack_info() 回读的是 Tk 取整后的值(3 会变成 4),照它复位会让
        # 占位测量每轮漂移 1px,边界宽度上来回跳。
        self._droppables = [b for b in (self._b_tag, self._b_time, self._b_est)
                            if b is not None]
        for b in self._droppables:
            b._ux_pack = {"side": "left", "padx": 3}

        # 6. 右侧快捷动作区
        action_box = ctk.CTkFrame(self, fg_color="transparent")
        action_box.pack(side="right", padx=(2, 6))

        if not is_done and not is_schedule:
            # 顺延明天快捷按钮
            if self.on_postpone:
                postpone_btn = ctk.CTkButton(
                    action_box,
                    text="➡️",
                    width=26,
                    height=26,
                    font=("Segoe UI Emoji", 10),
                    fg_color="transparent",
                    text_color=Theme.TEXT_SECONDARY,
                    hover_color=Theme.BG_PILL,
                    corner_radius=4,
                    cursor="hand2",
                    command=lambda: self.on_postpone(self.task)
                )
                postpone_btn.pack(side="left", padx=1)
                ux.bind(postpone_btn, "顺延到明天")

            # 置顶切换按钮
            if self.on_pin:
                pin_btn = ctk.CTkButton(
                    action_box,
                    text="📌" if not is_pinned else "📍",
                    width=26,
                    height=26,
                    font=("Segoe UI Emoji", 10),
                    fg_color="transparent",
                    text_color=Theme.TEXT_SECONDARY,
                    hover_color=Theme.BG_PILL,
                    corner_radius=4,
                    cursor="hand2",
                    command=lambda: self.on_pin(self.task)
                )
                pin_btn.pack(side="left", padx=1)
                ux.bind(pin_btn, "取消置顶" if is_pinned else "置顶(排在最前)")

        if self.on_item_menu:
            menu_btn = ctk.CTkButton(action_box, text="⋯", width=26, height=26,
                fg_color="transparent", text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                command=lambda: self.on_item_menu(self.task, self))
            menu_btn.pack(side="left", padx=1)
            ux.bind(menu_btn, "编辑内容、备注、完成时间或日程")
        if self.on_edit_task and self.task.get("kind") != "schedule":
            self.text_label.bind("<Double-Button-1>", lambda e: self.on_edit_task(self.task))

        # 删除小按钮
        del_btn = ctk.CTkButton(
            action_box,
            text="×",
            width=26,
            height=26,
            font=("Arial", 13, "bold"),
            fg_color="transparent",
            text_color=Theme.TEXT_MUTED,
            hover_color=Theme.DANGER_BG,
            corner_radius=4,
            cursor="hand2",
            command=lambda: self.on_delete(self.task)
        )
        del_btn.pack(side="left", padx=1)
        ux.bind(del_btn, "删除(进回收站，可随时还原)")

        self.bind("<Configure>", self._refit)

    # ── 长标题自适应 ──

    # 标题至少保住的阅读宽度(约 6 个汉字),低于此值先让徽标让位
    MIN_TITLE_PX = 100

    def _reserve_px(self):
        """整行里除标题外**当前在位**控件占用的像素宽(含各自 pack 间距)。"""
        if self._reserve is None:
            total = 0
            for w in self.winfo_children():
                if w is self.text_label:
                    continue
                try:
                    if w.winfo_manager() != 'pack':  # 忽略 CTk 的底层画布与已隐藏徽标。
                        continue
                    padx = w.pack_info().get("padx", 0)
                    padx = sum(padx) if isinstance(padx, (list, tuple)) else int(padx or 0)
                    total += w.winfo_reqwidth() + padx
                except Exception:
                    continue
            self._reserve = total + 12
        return self._reserve

    def _avail_px(self, row_w):
        """按当前徽标布局算标题可用宽度;宽度没变时不做任何重排。"""
        return row_w - self._reserve_px()

    def _layout_badges(self, row_w):
        """先复位再按序让位,保证结果只由行宽决定(来回拖窗口不会抖)。"""
        pool = [b for b in getattr(self, "_droppables", ())
                if b is not None and b.winfo_exists()]
        for b in pool:
            if not b.winfo_manager():
                b.pack(**getattr(b, "_ux_pack", {"side": "left"}))
                self._reserve = None
        for b in pool:
            self._reserve = None
            if self._avail_px(row_w) >= self.MIN_TITLE_PX:
                break
            b.pack_forget()
        self._reserve = None
        return self._avail_px(row_w)

    def _refit(self, _event=None):
        """把标题裁到当前行宽里(宽度没变就不动手,避免拖动窗口时反复重排)。"""
        try:
            if not self.winfo_exists() or not self._full_text:
                return
            w = self.winfo_width()
            if w <= 1 or abs(w - self._fitted_w) < 4:
                return
            self._fitted_w = w
            shown = ux.fit_text(self.text_label, self._full_text,
                                self._layout_badges(w))
            if shown != self._full_text and self._tip is None:
                self._tip = ux.bind(self.text_label, self._full_text)
        except Exception:
            pass

    def _on_check(self):
        new_val = bool(self.chk.get())
        if self.on_toggle:
            self.on_toggle(self.task, new_val)


from tkinter import colorchooser

class TaskCard(ctk.CTkFrame):
    """学科任务卡片 (带彩色顶部亮条与专属马卡龙轻彩底色，拒绝单调)"""
    def __init__(self, master, section, tasks, on_add_task, on_toggle_task, on_delete_task,
                 on_postpone_task=None, on_pin_task=None, on_change_color=None, on_due_task=None,
                 on_carry_yesterday=None, on_section_menu=None, on_item_menu=None, on_edit_task=None, on_recurring_task=None, collapsed=False, **kwargs):
        self.section = section
        self.sec_color = section.get("color", "#6366F1")
        self.palette = Theme.get_card_palette(self.sec_color)

        super().__init__(
            master,
            fg_color=self.palette["bg_card"],
            corner_radius=Theme.RADIUS_CARD,
            border_width=1.5,
            border_color=self.palette["border"],
            **kwargs
        )
        self.tasks = tasks or []
        self.on_add_task = on_add_task
        self.on_toggle_task = on_toggle_task
        self.on_delete_task = on_delete_task
        self.on_postpone_task = on_postpone_task
        self.on_pin_task = on_pin_task
        self.on_due_task = on_due_task
        self.on_carry_yesterday = on_carry_yesterday
        self.on_section_menu = on_section_menu
        self.on_item_menu = on_item_menu
        self.on_edit_task = on_edit_task
        self.collapsed = collapsed
        self.on_recurring_task=on_recurring_task
        self.on_change_color = on_change_color

        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        sec_name = self.section.get("name", "未命名项目")
        sec_key = self.section.get("key", "")

        # 1. 顶部纯色光带 (Top Color Banner Strip)
        top_strip = ctk.CTkFrame(
            self,
            fg_color=self.palette["strip"],
            height=5,
            corner_radius=3
        )
        top_strip.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 0))

        # 2. 顶部 Header (带轻量加深底色与圆角)
        header = ctk.CTkFrame(
            self,
            fg_color=self.palette["bg_header"],
            height=40,
            corner_radius=Theme.RADIUS_BUTTON
        )
        header.grid(row=1, column=0, sticky="ew", padx=10, pady=(6, 4))

        if self.on_section_menu:
            ctk.CTkButton(header, text="⋮", width=26, height=26,
                fg_color="transparent", text_color=Theme.TEXT_PRIMARY,
                hover_color=Theme.BG_PILL,
                command=lambda: self.on_section_menu(self.section, header)).pack(side="right", padx=4)

        # 左侧彩点 (点击可快速自选颜色)
        color_dot = ctk.CTkButton(
            header,
            text="",
            width=14,
            height=14,
            fg_color=self.palette["strip"],
            hover_color=self.palette["strip"],
            corner_radius=7,
            cursor="hand2",
            command=self._handle_pick_color
        )
        color_dot.pack(side="left", padx=(10, 8))
        ux.bind(color_dot, "点击为【" + sec_name + "】挑选卡片色彩")

        # 标题
        self.title_lbl = ctk.CTkLabel(
            header,
            text=sec_name,
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        self.title_lbl.pack(side="left")
        self._full_title = sec_name
        self._title_tip = None
        self._title_fitted_w = -1
        header.bind("<Configure>", self._refit_title)

        # 计数胶囊 (高饱和强调色)
        done_cnt = sum(1 for t in self.tasks if t.get("done", False))
        total_cnt = len(self.tasks)
        badge_text = f"{done_cnt} / {total_cnt}" if total_cnt > 0 else "待安排"

        cnt_badge = ctk.CTkLabel(
            header,
            text=badge_text,
            font=Theme.font_caption(),
            text_color="#FFFFFF",
            fg_color=self.palette["strip"],
            corner_radius=Theme.RADIUS_PILL,
            padx=9,
            pady=2
        )
        cnt_badge.pack(side="right", padx=10)
        ux.bind(cnt_badge, f"已完成 {done_cnt} / 共 {total_cnt} 项")

        # 调色盘快速小图标
        if self.on_change_color:
            palette_btn = ctk.CTkButton(
                header,
                text="🎨",
                width=22,
                height=22,
                font=("Segoe UI Emoji", 10),
                fg_color="transparent",
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                corner_radius=4,
                cursor="hand2",
                command=self._handle_pick_color
            )
            palette_btn.pack(side="right", padx=(0, 2))
            ux.bind(palette_btn, "自选本卡片颜色")

        # 搬运昨日未完成(三代对齐 classic 卡片菜单)
        if self.on_carry_yesterday:
            carry_btn = ctk.CTkButton(
                header,
                text="⤵昨",
                width=30,
                height=22,
                font=("Segoe UI Emoji", 10),
                fg_color="transparent",
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                corner_radius=4,
                cursor="hand2",
                command=lambda: self.on_carry_yesterday(sec_key)
            )
            carry_btn.pack(side="right", padx=(0, 2))
            ux.bind(carry_btn, "把昨天没完成的【" + sec_name + "】任务复制到今天")

        self.study_lbl = ctk.CTkLabel(
            self, text="📖 00:00:00", font=Theme.font_caption(),
            text_color=Theme.TEXT_SECONDARY, anchor="e")
        self.study_lbl.grid(row=2, column=0, sticky="ew", padx=16)
        ux.bind(self.study_lbl, "当前所选日期的本学科学习时长；未来日期显示为零")

        # 3. 任务列表容器 (滚动区域，设置默认高度保证卡片舒展不收缩)
        self.scroll_frame = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            corner_radius=0,
            height=min(180, max(88, len(self.tasks)*42))
        )
        # 滚动条默认请求 200px 高度，会撑开整张短列表卡片。
        self.scroll_frame._scrollbar.configure(height=min(180, max(88, len(self.tasks)*42)))
        self.scroll_frame.grid(row=3, column=0, sticky="nsew", padx=8, pady=2)

        if not self.tasks:
            empty_lbl = ctk.CTkLabel(
                self.scroll_frame,
                text="留一点空间，安排下一步\n在下方写下一个小任务，回车即可添加",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_SECONDARY,
                justify="center"
            )
            empty_lbl.pack(pady=(12,4))
            from core import data as api
            host=self.winfo_toplevel()
            store=getattr(host,'data_store',None)
            date=getattr(host,'current_date',None)
            if store is not None and date:
                quote=ctk.CTkLabel(self.scroll_frame,text=api.get_quote_for(store,date),
                    font=Theme.font_caption(),text_color=Theme.TEXT_MUTED,wraplength=260,justify='center')
                quote.pack(padx=10,pady=4)
                def shuffle():
                    quote.configure(text=api.shuffle_quote(store,date))
                    api.save_data(store)
                ctk.CTkButton(self.scroll_frame,text='换一句',width=60,height=22,
                    font=Theme.font_caption(),fg_color='transparent',text_color=Theme.TEXT_SECONDARY,
                    hover_color=Theme.BG_PILL,command=shuffle).pack(pady=(0,8))
        else:
            # 排序：未完成置顶优先 -> 普通未完成 -> 已完成
            indexed_tasks = list(enumerate(self.tasks))
            indexed_tasks.sort(
                key=lambda x: (
                    1 if x[1].get("done") else 0,
                    0 if x[1].get("pinned") else 1
                )
            )

            for original_idx, task in indexed_tasks:
                row = TaskItemRow(
                    self.scroll_frame,
                    task=task,
                    index=original_idx,
                    on_toggle=lambda t=task, v=False: self.on_toggle_task(sec_key, t, v),
                    on_delete=lambda t=task: self.on_delete_task(sec_key, t),
                    on_postpone=(lambda t=task: self.on_postpone_task(sec_key, t)) if self.on_postpone_task else None,
                    on_pin=(lambda t=task: self.on_pin_task(sec_key, t)) if self.on_pin_task else None,
                    on_due=(lambda t=task: self.on_due_task(sec_key, t)) if self.on_due_task else None,
                    on_item_menu=(lambda t,w: self.on_item_menu(sec_key,t,w)) if self.on_item_menu else None,
                    on_edit_task=(lambda t: self.on_edit_task(sec_key,t)) if self.on_edit_task else None
                )
                row.pack(fill="x", pady=2)

        # 4. 底部快速即时添加输入框 (免弹窗，支持 ~45 预估语法)
        add_box = ctk.CTkFrame(self, fg_color="transparent")
        add_box.grid(row=4, column=0, sticky="ew", padx=10, pady=(4, 10))
        add_box.grid_columnconfigure(0, weight=1)

        self.entry = ctk.CTkEntry(
            add_box,
            # 占位符只留必要信息(窄卡片下长占位符会被裁半截),语法细节交给悬停提示
            placeholder_text="写下一个任务，回车添加",
            font=Theme.font_body(),
            height=34,
            fg_color=Theme.BG_CARD,
            border_color=self.palette["border"],
            border_width=1,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.freq_menu=None
        if self.on_recurring_task:
            self.freq_menu=ctk.CTkOptionMenu(add_box,values=['仅今天','每天','每周','每月'],width=80,height=34,
                font=Theme.font_caption(),fg_color=Theme.BG_PILL,text_color=Theme.TEXT_PRIMARY,
                button_color=Theme.ACCENT,button_hover_color=Theme.ACCENT_HOVER)
            self.freq_menu.set('仅今天')
            self.freq_menu.grid(row=0,column=1,padx=(0,6))
        self.add_btn = ctk.CTkButton(
            add_box, text="＋", width=34, height=34, font=Theme.font_bold(),
            fg_color=Theme.ACCENT, hover_color=Theme.ACCENT_HOVER,
            text_color="#FFFFFF", corner_radius=Theme.RADIUS_BUTTON,
            cursor="hand2", command=self._handle_submit)
        self.add_btn.grid(row=0, column=2 if self.freq_menu else 1)
        ux.bind(self.add_btn, "添加任务，也可以直接按回车")
        if self.collapsed:
            self.scroll_frame.grid_remove()
            add_box.grid_remove()
            self.grid_rowconfigure(3, weight=0)
            self.configure(height=80)
        self.entry.bind("<Return>", self._handle_submit)
        # Esc 清空当前输入(打了半句想撤掉的场景)
        self.entry.bind("<Escape>", lambda _e: self.entry.delete(0, "end"))
        self._entry_tip = ux.bind(
            self.entry,
            "支持语法:文本 ~45 (预估 45 分钟) · @分类名 · #21:30 (截止时间)\n"
            "末尾加空格和 * = 置顶；回车即添加")

    def update_study_seconds(self, seconds):
        self.study_lbl.configure(text="📖 " + data_api.format_hms(seconds))

    def _refit_title(self, _event=None):
        """学科名过长时按卡片头实际宽度截断,否则右侧计数胶囊会被挤出去。"""
        try:
            header = self.title_lbl.master
            if not header.winfo_exists() or not self._full_title:
                return
            w = header.winfo_width()
            if w <= 1 or abs(w - self._title_fitted_w) < 4:
                return
            self._title_fitted_w = w
            reserve = 0
            for kid in header.winfo_children():
                if kid is self.title_lbl:
                    continue
                try:
                    if kid.winfo_manager() != 'pack':
                        continue
                    reserve += kid.winfo_reqwidth() + 8
                except Exception:
                    continue
            shown = ux.fit_text(self.title_lbl, self._full_title,
                                w - reserve - 30)
            if shown != self._full_title and self._title_tip is None:
                self._title_tip = ux.bind(self.title_lbl, self._full_title)
        except Exception:
            pass

    def _handle_pick_color(self):
        sec_name = self.section.get("name", "未命名项目")
        # 传 parent:主窗/对话框 topmost 时不挂 parent 取色器可能被压在下面
        color_tuple = colorchooser.askcolor(color=self.sec_color, title=f"为【{sec_name}】选择专属色彩",
                                            parent=self)
        if color_tuple and color_tuple[1] and self.on_change_color:
            self.on_change_color(self.section.get("key"), color_tuple[1].upper())

    def _handle_submit(self, event=None):
        raw_text = self.entry.get().strip()
        if not raw_text:
            return
        if self.freq_menu and self.freq_menu.get() != '仅今天':
            saved=self.on_recurring_task(self.section['key'],raw_text,self.freq_menu.get())
            if saved and self.entry.winfo_exists():
                self.entry.delete(0,'end')
            return

        # 解析 ~45 预估时长语法
        est = None
        m = re.search(r"~(\d+)", raw_text)
        if m:
            est = int(m.group(1))
            clean_text = re.sub(r"\s*~\d+\s*", " ", raw_text).strip()
        else:
            clean_text = raw_text

        if clean_text:
            self.on_add_task(self.section.get("key"), clean_text, est=est)
            if self.entry.winfo_exists():
                self.entry.delete(0, "end")
