# -*- coding: utf-8 -*-
"""大项目与长期目标体系工作台 (Major Goals View)
支持多目标拆解、指标进度条、自动转入今日待办与免弹窗行内交互。
"""
import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api

class MajorView(ctk.CTkFrame):
    def __init__(self, master, data_store, current_date, on_data_changed, on_transfer_to_board=None, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            corner_radius=0,
            **kwargs
        )
        self.data_store = data_store
        self.current_date = current_date
        self.on_data_changed = on_data_changed
        self.on_transfer_to_board = on_transfer_to_board

        self.majors = data_api.get_majors(self.data_store)
        self.selected_mid = self.majors[0]["id"] if self.majors else None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0) # 左侧列表固定宽
        self.grid_columnconfigure(1, weight=1) # 右侧详情自适应

        self._build_ui()

    def _build_ui(self):
        # ── 左侧目标列表 ──
        left_panel = ctk.CTkFrame(
            self,
            width=260,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        # 左侧顶栏
        left_header = ctk.CTkFrame(left_panel, fg_color="transparent", height=42)
        left_header.grid(row=0, column=0, sticky="ew", padx=14, pady=12)

        l_title = ctk.CTkLabel(
            left_header,
            text="🎯 长期大目标",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        l_title.pack(side="left")

        # 目标列表滚动区域
        self.major_list_scroll = ctk.CTkScrollableFrame(left_panel, fg_color="transparent")
        self.major_list_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)

        self._render_major_list()

        # 左侧底栏：新增大目标
        add_major_frame = ctk.CTkFrame(left_panel, fg_color="transparent")
        add_major_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=12)

        self.new_major_entry = ctk.CTkEntry(
            add_major_frame,
            placeholder_text="+ 新建目标 (按回车)",
            font=Theme.font_body(),
            height=32,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.new_major_entry.pack(fill="x")
        self.new_major_entry.bind("<Return>", self._handle_add_major)

        # ── 右侧详情内容区 ──
        self.right_panel = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.right_panel.grid(row=0, column=1, sticky="nsew")
        self.right_panel.grid_rowconfigure(2, weight=1)
        self.right_panel.grid_columnconfigure(0, weight=1)

        self._render_major_detail()

    def _render_major_list(self):
        for w in self.major_list_scroll.winfo_children():
            w.destroy()

        if not self.majors:
            lbl = ctk.CTkLabel(
                self.major_list_scroll,
                text="暂无目标，在下方输入创建",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            lbl.pack(pady=20)
            return

        for m in self.majors:
            mid = m.get("id")
            name = m.get("name", "未命名目标")
            items = m.get("items", [])
            done_cnt = sum(1 for it in items if it.get("done"))
            total_cnt = len(items)
            is_active = (mid == self.selected_mid)

            btn = ctk.CTkButton(
                self.major_list_scroll,
                text=f"{name} ({done_cnt}/{total_cnt})",
                font=Theme.font_bold() if is_active else Theme.font_body(),
                fg_color=Theme.ACCENT if is_active else "transparent",
                text_color="#FFFFFF" if is_active else Theme.TEXT_PRIMARY,
                hover_color=Theme.ACCENT_HOVER if is_active else Theme.BG_PILL,
                height=38,
                anchor="w",
                corner_radius=Theme.RADIUS_BUTTON,
                command=lambda id_=mid: self._select_major(id_)
            )
            btn.pack(fill="x", pady=2)

    def _select_major(self, mid):
        self.selected_mid = mid
        self._render_major_list()
        self._render_major_detail()

    def _render_major_detail(self):
        for w in self.right_panel.winfo_children():
            w.destroy()

        curr = data_api.find_major(self.data_store, self.selected_mid) if self.selected_mid else None
        if not curr:
            empty = ctk.CTkLabel(
                self.right_panel,
                text="👈 请从左侧选择或新建一个长期目标",
                font=Theme.font_headline(),
                text_color=Theme.TEXT_MUTED
            )
            empty.pack(expand=True)
            return

        # 1. 顶部 Header
        header = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        name_lbl = ctk.CTkLabel(
            title_box,
            text=curr.get("name", ""),
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        name_lbl.pack(anchor="w")

                # 转入分类:勾掉小项后自动转入主页哪个分类(与 classic 同源字段)
        target_row = ctk.CTkFrame(header, fg_color="transparent")
        target_row.pack(side="right")
        ctk.CTkLabel(target_row, text="转入分类:", font=Theme.font_caption(),
                     text_color=Theme.TEXT_SECONDARY).pack(side="left",
                                                           padx=(0, 6))
        self.target_menu = ctk.CTkOptionMenu(
            target_row,
            values=[s.get("name", "") for s in self.data_store.get("sections", [])]
            or ["(暂无分类)"],
            width=130,
            height=30,
            font=Theme.font_caption(),
            fg_color=Theme.BG_INPUT,
            button_color=Theme.ACCENT,
            button_hover_color=Theme.ACCENT_HOVER,
            text_color=Theme.TEXT_PRIMARY,
            command=self._handle_set_target
        )
        self.target_menu.pack(side="left")

        # 删除大目标按钮
        del_m_btn = ctk.CTkButton(
            header,
            text="🗑️ 删除此目标",
            font=Theme.font_caption(),
            fg_color="transparent",
            text_color=Theme.DANGER,
            hover_color=Theme.DANGER_BG,
            height=28,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_delete_major
        )
        del_m_btn.pack(side="right")

        # 2. 目标达成进度与设定 (轻彩马卡龙进度卡片)
        metric_bar = ctk.CTkFrame(
            self.right_panel,
            fg_color=Theme.ACCENT_BG,
            corner_radius=Theme.RADIUS_BUTTON,
            border_width=1,
            border_color=Theme.BORDER_ACCENT
        )
        metric_bar.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 12))

        items = curr.get("items", [])
        done_cnt = sum(1 for it in items if it.get("done"))
        goal = curr.get("goal") or len(items) or 1
        pct = min(1.0, max(0.0, done_cnt / goal)) if goal > 0 else 0.0

        metric_info = ctk.CTkFrame(metric_bar, fg_color="transparent")
        metric_info.pack(fill="x", padx=14, pady=(10, 4))

        progress_text = f"🎯 目标达成进度: {done_cnt} / {goal} 项  ({int(pct * 100)}%)"
        prog_lbl = ctk.CTkLabel(
            metric_info,
            text=progress_text,
            font=Theme.font_bold(),
            text_color=Theme.ACCENT
        )
        prog_lbl.pack(side="left")

        # 进度条
        progress_bar = ctk.CTkProgressBar(
            metric_bar,
            progress_color=Theme.ACCENT,
            fg_color=Theme.BORDER,
            height=8,
            corner_radius=4
        )
        progress_bar.pack(fill="x", padx=14, pady=(0, 10))
        progress_bar.set(pct)

        # 3. 子项目滚动列表
        self.sub_items_scroll = ctk.CTkScrollableFrame(self.right_panel, fg_color="transparent")
        self.sub_items_scroll.grid(row=2, column=0, sticky="nsew", padx=16, pady=4)

        if not items:
            lbl = ctk.CTkLabel(
                self.sub_items_scroll,
                text="目标下暂无子任务里程碑，请在下方添加 ✨",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            lbl.pack(pady=30)
        else:
            for idx, it in enumerate(items):
                self._build_item_row(idx, it)

        # 4. 底部即时录入子任务
        bottom_box = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        bottom_box.grid(row=3, column=0, sticky="ew", padx=20, pady=(4, 16))

        self.sub_entry = ctk.CTkEntry(
            bottom_box,
            placeholder_text="+ 添加子任务 / 里程碑阶段 (按回车添加)",
            font=Theme.font_body(),
            height=36,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.sub_entry.pack(fill="x")
        self.sub_entry.bind("<Return>", self._handle_add_sub_item)

    def _build_item_row(self, idx, it):
        row = ctk.CTkFrame(self.sub_items_scroll, fg_color="transparent", height=36)
        row.pack(fill="x", pady=2)

        is_done = it.get("done", False)

        chk = ctk.CTkCheckBox(
            row,
            text="",
            width=20,
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
            border_width=2,
            border_color=Theme.ACCENT if not is_done else Theme.SUCCESS,
            fg_color=Theme.SUCCESS,
            command=lambda i=idx: self._handle_toggle_sub_item(i)
        )
        chk.pack(side="left", padx=(4, 8))
        if is_done:
            chk.select()
        else:
            chk.deselect()

        text_color = Theme.TEXT_DONE if is_done else Theme.TEXT_PRIMARY
        lbl = ctk.CTkLabel(
            row,
            text=it.get("text", ""),
            font=Theme.font_body(),
            text_color=text_color,
            anchor="w"
        )
        lbl.pack(side="left", fill="x", expand=True)

        done_at = it.get("done_at")
        if is_done and done_at:
            t_badge = ctk.CTkLabel(
                row,
                text=f"✓ {done_at}",
                font=Theme.font_caption(),
                text_color=Theme.SUCCESS,
                fg_color=Theme.SUCCESS_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            t_badge.pack(side="left", padx=4)

        del_btn = ctk.CTkButton(
            row,
            text="×",
            width=20,
            height=20,
            font=("Arial", 12, "bold"),
            fg_color="transparent",
            text_color=Theme.TEXT_MUTED,
            hover_color=Theme.DANGER_BG,
            corner_radius=4,
            command=lambda i=idx: self._handle_delete_sub_item(i)
        )
        del_btn.pack(side="right", padx=2)

    def _handle_add_major(self, event=None):
        name = self.new_major_entry.get().strip()
        if name:
            m = data_api.add_major(self.data_store, name)
            self.selected_mid = m["id"]
            self.new_major_entry.delete(0, "end")
            self._save_and_refresh()

    def _handle_delete_major(self):
        if self.selected_mid:
            data_api.delete_major(self.data_store, self.selected_mid)
            self.majors = data_api.get_majors(self.data_store)
            self.selected_mid = self.majors[0]["id"] if self.majors else None
            self._save_and_refresh()

    def _handle_add_sub_item(self, event=None):
        text = self.sub_entry.get().strip()
        if text and self.selected_mid:
            data_api.add_major_item(self.data_store, self.selected_mid, text)
            self.sub_entry.delete(0, "end")
            self._save_and_refresh()

    def _handle_toggle_sub_item(self, idx):
        if self.selected_mid:
            res = data_api.toggle_major_item(self.data_store, self.selected_mid, idx)
            # 如果勾掉，且注册了转入主页的回调，可联动转入今日待办
            if res and res.get("done") and self.on_transfer_to_board:
                curr = data_api.find_major(self.data_store, self.selected_mid)
                target_key = (curr or {}).get("target_key") or None
                self.on_transfer_to_board(res.get("text", ""), target_key)
            self._save_and_refresh()

    def _handle_delete_sub_item(self, idx):
        if self.selected_mid:
            data_api.delete_major_item(self.data_store, self.selected_mid, idx)
            self._save_and_refresh()


    def _handle_set_target(self, sec_name):
        """转入分类下拉回调:落盘 target_key(无效名忽略)。"""
        if not self.selected_mid:
            return
        sec = next((s for s in self.data_store.get("sections", [])
                    if s.get("name") == sec_name), None)
        if sec:
            data_api.set_major_target(self.data_store, self.selected_mid,
                                      sec["key"])
            data_api.save_data(self.data_store)

    def _save_and_refresh(self):
        data_api.save_data(self.data_store)
        self.majors = data_api.get_majors(self.data_store)
        self._render_major_list()
        self._render_major_detail()
        if self.on_data_changed:
            self.on_data_changed()
