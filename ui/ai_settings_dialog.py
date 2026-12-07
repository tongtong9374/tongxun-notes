# -*- coding: utf-8 -*-
"""模型设置对话框 (Model Settings Dialog)
全面采用动态明暗双模 Design Tokens，杜绝黑底黑字/白底白字，保证全天候超高可读性。
"""
import uuid
import threading
import tkinter as tk
from tkinter import simpledialog, messagebox
import customtkinter as ctk
from core import ai_client
from core import data as data_api
from ui.theme_classic import Theme

class AISettingsDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, on_save_callback=None):
        super().__init__(master)
        self.data_store = data_store
        self.on_save_callback = on_save_callback

        self.title("模型设置")
        self.geometry("860x640")
        self.minsize(800, 560)
        self.configure(fg_color=Theme.BG_ROOT)

        self.after(10, self._center_on_master)

        self.ai_config = ai_client.get_ai_config(self.data_store)
        self.selected_provider_id = None
        self.current_editing_models = []
        self._provider_buttons = {}
        self._status_dots = {}

        self._build_ui()
        self._select_first_or_new()

    def _center_on_master(self):
        try:
            self.transient(self.master)
            self.grab_set()
            x = self.master.winfo_rootx() + (self.master.winfo_width() - 860) // 2
            y = self.master.winfo_rooty() + (self.master.winfo_height() - 640) // 2
            self.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

    def _build_ui(self):
        # 1. 顶部 Header
        header = ctk.CTkFrame(self, fg_color="transparent", height=70)
        header.pack(fill="x", padx=24, pady=(20, 10))

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left")

        title = ctk.CTkLabel(
            title_box,
            text="模型设置",
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        title.pack(anchor="w")

        subtitle = ctk.CTkLabel(
            title_box,
            text="管理自定义模型供应商，配置后可在聊天时选择使用。",
            font=Theme.font_body(),
            text_color=Theme.TEXT_SECONDARY
        )
        subtitle.pack(anchor="w", pady=(2, 0))

        # 右侧刷新连通状态图标
        refresh_btn = ctk.CTkButton(
            header,
            text="🔄 刷新状态",
            font=Theme.font_body(),
            width=90,
            height=34,
            fg_color=Theme.BG_CARD,
            hover_color=Theme.BG_PILL,
            text_color=Theme.TEXT_PRIMARY,
            border_width=1,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._refresh_all_status
        )
        refresh_btn.pack(side="right", pady=8)

        # 2. 主体左右分栏
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=24, pady=(0, 20))
        body.grid_columnconfigure(0, weight=0, minsize=240)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # 左侧供应商列表栏
        self.left_sidebar = ctk.CTkScrollableFrame(
            body,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            width=230
        )
        self.left_sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        # 右侧编辑表单栏
        self.right_form = ctk.CTkFrame(
            body,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.right_form.grid(row=0, column=1, sticky="nsew")

        self._build_right_form()
        self._render_left_list()

    def _render_left_list(self):
        for w in self.left_sidebar.winfo_children():
            w.destroy()
        self._provider_buttons.clear()
        self._status_dots.clear()

        providers = self.ai_config.get("providers", [])

        groups = {}
        for p in providers:
            cat = p.get("category", "自定义供应商")
            groups.setdefault(cat, []).append(p)

        for cat, plist in groups.items():
            cat_lbl = ctk.CTkLabel(
                self.left_sidebar,
                text=cat,
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED,
                anchor="w"
            )
            cat_lbl.pack(fill="x", padx=12, pady=(12, 4))

            for p in plist:
                pid = p.get("id")
                pname = p.get("name", "未命名")
                is_selected = (pid == self.selected_provider_id)

                item_btn = ctk.CTkFrame(
                    self.left_sidebar,
                    fg_color=Theme.BG_PILL if is_selected else "transparent",
                    corner_radius=Theme.RADIUS_BUTTON,
                    height=38,
                    cursor="hand2"
                )
                item_btn.pack(fill="x", padx=6, pady=2)
                item_btn.bind("<Button-1>", lambda e, x=pid: self._select_provider(x))

                icon_text = "✨ " if cat == "智谱" else "🎲 "
                name_lbl = ctk.CTkLabel(
                    item_btn,
                    text=f"{icon_text}{pname}",
                    font=Theme.font_bold() if is_selected else Theme.font_body(),
                    text_color=Theme.TEXT_PRIMARY,
                    anchor="w"
                )
                name_lbl.pack(side="left", padx=10, fill="x", expand=True)
                name_lbl.bind("<Button-1>", lambda e, x=pid: self._select_provider(x))

                # 状态小绿点
                status_color = Theme.SUCCESS if p.get("status") == "online" else Theme.BORDER
                dot = ctk.CTkFrame(item_btn, width=9, height=9, fg_color=status_color, corner_radius=5)
                dot.pack(side="right", padx=10)
                dot.bind("<Button-1>", lambda e, x=pid: self._select_provider(x))

                self._provider_buttons[pid] = item_btn
                self._status_dots[pid] = dot

        # 底部 "+ 添加供应商" 按钮
        add_btn = ctk.CTkButton(
            self.left_sidebar,
            text="+ 添加供应商",
            font=Theme.font_bold(),
            fg_color=Theme.BG_PILL,
            hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            anchor="center",
            command=self._create_new_provider
        )
        add_btn.pack(fill="x", padx=8, pady=(18, 12))

    def _build_right_form(self):
        scroll = ctk.CTkScrollableFrame(self.right_form, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=20, pady=16)

        self.form_title = ctk.CTkLabel(
            scroll,
            text="添加模型供应商",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        self.form_title.pack(anchor="w", pady=(0, 2))

        self.form_desc = ctk.CTkLabel(
            scroll,
            text="配置一个完全自定义的 API 端点和初始模型。",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_SECONDARY
        )
        self.form_desc.pack(anchor="w", pady=(0, 16))

        # 1. 名称
        self._create_field_label(scroll, "名称")
        self.name_entry = ctk.CTkEntry(
            scroll,
            placeholder_text="如: 智谱 GLM",
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            height=38,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.name_entry.pack(fill="x", pady=(0, 12))

        # 2. Base URL
        self._create_field_label(scroll, "Base URL")
        self.url_entry = ctk.CTkEntry(
            scroll,
            placeholder_text="https://api.example.com/v1",
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            height=38,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.url_entry.pack(fill="x", pady=(0, 12))

        # 3. API Key
        self._create_field_label(scroll, "API Key")
        key_box = ctk.CTkFrame(scroll, fg_color="transparent")
        key_box.pack(fill="x", pady=(0, 12))

        self.key_entry = ctk.CTkEntry(
            key_box,
            placeholder_text="输入 API Key",
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            show="•",
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            height=38,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.key_entry.pack(side="left", fill="x", expand=True)

        self.show_key_btn = ctk.CTkButton(
            key_box,
            text="👁",
            width=38,
            height=38,
            fg_color=Theme.BG_PILL,
            hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_INPUT,
            command=self._toggle_show_key
        )
        self.show_key_btn.pack(side="left", padx=(6, 0))

        # 4. API 格式
        self._create_field_label(scroll, "API 格式")
        self.format_menu = ctk.CTkOptionMenu(
            scroll,
            values=["OpenAI 格式 (/v1/chat/completions)", "Anthropic Messages (/v1/messages)"],
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            button_color=Theme.BG_PILL,
            button_hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            dropdown_text_color=Theme.TEXT_PRIMARY,
            dropdown_fg_color=Theme.BG_CARD,
            dropdown_hover_color=Theme.BG_PILL,
            height=38,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.format_menu.pack(fill="x", pady=(0, 14))

        # 4.5 自签代理开关(SSL 收紧后按供应商显式跳过证书校验)
        self.ssl_box_var = ctk.BooleanVar(value=False)
        self.ssl_chk = ctk.CTkCheckBox(
            scroll,
            text="使用自签证书代理(跳过 HTTPS 证书校验,仅自建反代需要勾选)",
            variable=self.ssl_box_var,
            font=Theme.font_caption(),
            text_color=Theme.TEXT_SECONDARY,
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER
        )
        self.ssl_chk.pack(anchor="w", pady=(0, 14))

        # 5. 模型列表
        self._create_field_label(scroll, "模型列表")
        self.model_box = ctk.CTkFrame(
            scroll,
            fg_color=Theme.BG_INPUT,
            border_width=1,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.model_box.pack(fill="x", pady=(0, 10))

        self.model_chips_container = ctk.CTkFrame(self.model_box, fg_color="transparent")
        self.model_chips_container.pack(fill="x", padx=10, pady=10)

        # "+ 添加模型" 按钮
        add_m_btn = ctk.CTkButton(
            scroll,
            text="+ 添加模型",
            font=Theme.font_caption(),
            fg_color=Theme.BG_PILL,
            hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            width=100,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._prompt_add_model
        )
        add_m_btn.pack(anchor="w", pady=(0, 14))

        # 底部提示与操作区
        bottom_bar = ctk.CTkFrame(self.right_form, fg_color=Theme.BG_CARD, height=54)
        bottom_bar.pack(fill="x", side="bottom", padx=16, pady=12)

        self.tip_lbl = ctk.CTkLabel(
            bottom_bar,
            text="ⓘ 添加供应商前，请至少添加一个模型。",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        self.tip_lbl.pack(side="left", padx=8)

        # 按钮群
        self.save_btn = ctk.CTkButton(
            bottom_bar,
            text="保存供应商",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER,
            text_color="#FFFFFF",
            width=100,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_save
        )
        self.save_btn.pack(side="right", padx=4)

        self.test_btn = ctk.CTkButton(
            bottom_bar,
            text="测试连接",
            font=Theme.font_body(),
            fg_color=Theme.BG_PILL,
            hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            width=90,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_test_connection
        )
        self.test_btn.pack(side="right", padx=4)

        self.del_btn = ctk.CTkButton(
            bottom_bar,
            text="删除",
            font=Theme.font_body(),
            fg_color="transparent",
            hover_color=Theme.DANGER_BG,
            text_color=Theme.DANGER,
            width=60,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_delete
        )
        self.del_btn.pack(side="right", padx=4)

    def _create_field_label(self, parent, text):
        lbl = ctk.CTkLabel(
            parent,
            text=text,
            font=Theme.font_bold(),
            text_color=Theme.TEXT_PRIMARY
        )
        lbl.pack(anchor="w", pady=(0, 4))

    def _select_first_or_new(self):
        providers = self.ai_config.get("providers", [])
        if providers:
            self._select_provider(providers[0].get("id"))
        else:
            self._create_new_provider()

    def _select_provider(self, provider_id):
        self.selected_provider_id = provider_id
        self._render_left_list()

        provider = None
        for p in self.ai_config.get("providers", []):
            if p.get("id") == provider_id:
                provider = p
                break

        if not provider:
            return

        self.form_title.configure(text=f"配置 {provider.get('name', '供应商')}")
        self.form_desc.configure(text="自定义 API 端点与模型列表。")
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, provider.get("name", ""))
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, provider.get("base_url", ""))
        self.key_entry.delete(0, "end")
        self.key_entry.insert(0, provider.get("api_key", ""))

        fmt = provider.get("api_format", "openai")
        if fmt == "anthropic":
            self.format_menu.set("Anthropic Messages (/v1/messages)")
        else:
            self.format_menu.set("OpenAI 格式 (/v1/chat/completions)")
        self.ssl_box_var.set(bool(provider.get("ssl_no_verify")))

        self.current_editing_models = list(provider.get("models", []))
        self._render_model_chips()
        self.del_btn.pack(side="right", padx=4)
        self.save_btn.configure(text="保存修改")

    def _create_new_provider(self):
        self.selected_provider_id = None
        self._render_left_list()

        self.form_title.configure(text="添加模型供应商")
        self.form_desc.configure(text="配置一个完全自定义的 API 端点和初始模型。")
        self.name_entry.delete(0, "end")
        self.url_entry.delete(0, "end")
        self.key_entry.delete(0, "end")
        self.format_menu.set("OpenAI 格式 (/v1/chat/completions)")
        self.ssl_box_var.set(False)
        self.current_editing_models = []
        self._render_model_chips()
        self.del_btn.pack_forget()
        self.save_btn.configure(text="添加供应商")

    def _render_model_chips(self):
        for w in self.model_chips_container.winfo_children():
            w.destroy()

        if not self.current_editing_models:
            empty = ctk.CTkLabel(
                self.model_chips_container,
                text="ⓘ 当前没有配置模型，添加模型后可在聊天中使用。",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            empty.pack(pady=8)
            return

        flow_box = ctk.CTkFrame(self.model_chips_container, fg_color="transparent")
        flow_box.pack(fill="x")

        for idx, m in enumerate(self.current_editing_models):
            chip = ctk.CTkFrame(flow_box, fg_color=Theme.BG_PILL, corner_radius=Theme.RADIUS_BUTTON, height=30)
            chip.pack(side="left", padx=4, pady=4)

            m_lbl = ctk.CTkLabel(chip, text=m, font=("Consolas", 12), text_color=Theme.TEXT_PRIMARY)
            m_lbl.pack(side="left", padx=(8, 4))

            x_btn = ctk.CTkButton(
                chip,
                text="×",
                width=18,
                height=18,
                font=("Arial", 12, "bold"),
                fg_color="transparent",
                hover_color=Theme.BORDER,
                text_color=Theme.TEXT_MUTED,
                corner_radius=4,
                command=lambda i=idx: self._remove_model(i)
            )
            x_btn.pack(side="left", padx=(0, 4))

    def _prompt_add_model(self):
        val = simpledialog.askstring("添加模型", "请输入模型名称 (例如: glm-4-flash / deepseek-chat):", parent=self)
        if val and val.strip():
            m_clean = val.strip()
            if m_clean not in self.current_editing_models:
                self.current_editing_models.append(m_clean)
                self._render_model_chips()

    def _remove_model(self, index):
        if 0 <= index < len(self.current_editing_models):
            self.current_editing_models.pop(index)
            self._render_model_chips()

    def _toggle_show_key(self):
        current_show = self.key_entry.cget("show")
        if current_show == "•":
            self.key_entry.configure(show="")
            self.show_key_btn.configure(text="🔒")
        else:
            self.key_entry.configure(show="•")
            self.show_key_btn.configure(text="👁")

    def _get_current_provider_payload(self):
        name = self.name_entry.get().strip()
        url = self.url_entry.get().strip()
        key = self.key_entry.get().strip()
        fmt_val = "anthropic" if "Anthropic" in self.format_menu.get() else "openai"
        pid = self.selected_provider_id or f"custom_{uuid.uuid4().hex[:8]}"

        return {
            "id": pid,
            "category": "自定义供应商" if not self.selected_provider_id or "zhipu" not in self.selected_provider_id else "智谱",
            "name": name,
            "base_url": url,
            "api_key": key,
            "api_format": fmt_val,
            "ssl_no_verify": bool(self.ssl_box_var.get()),
            "models": list(self.current_editing_models),
            "status": "idle"
        }

    def _handle_test_connection(self):
        p = self._get_current_provider_payload()
        if not p.get("base_url"):
            messagebox.showwarning("提示", "请先填写 Base URL", parent=self)
            return
        if not p.get("models"):
            messagebox.showwarning("提示", "请至少添加一个测试模型", parent=self)
            return

        self.test_btn.configure(text="测试中...", state="disabled")
        self.tip_lbl.configure(text="⏳ 正在发送握手探测包...", text_color=Theme.WARNING)

        def _test_task():
            ok, msg, lat = ai_client.test_connection(p)
            def _ui_update():
                self.test_btn.configure(text="测试连接", state="normal")
                if ok:
                    self.tip_lbl.configure(text=f"✅ {msg}", text_color=Theme.SUCCESS)
                    p["status"] = "online"
                    ai_client.save_provider(self.data_store, p)
                    self._render_left_list()
                else:
                    self.tip_lbl.configure(text=f"❌ {msg}", text_color=Theme.DANGER)
                    p["status"] = "offline"
                    ai_client.save_provider(self.data_store, p)
                    self._render_left_list()
            self.after(0, _ui_update)

        threading.Thread(target=_test_task, daemon=True).start()

    def _handle_save(self):
        p = self._get_current_provider_payload()
        if not p["name"]:
            messagebox.showwarning("提示", "请填写供应商名称", parent=self)
            return
        if not p["base_url"]:
            messagebox.showwarning("提示", "请填写 Base URL", parent=self)
            return
        if not p["models"]:
            messagebox.showwarning("提示", "添加供应商前，请至少添加一个模型", parent=self)
            return

        ai_client.save_provider(self.data_store, p)
        data_api.save_data(self.data_store)

        self.selected_provider_id = p["id"]
        self._render_left_list()
        self.tip_lbl.configure(text="✅ 供应商配置保存成功！", text_color=Theme.SUCCESS)
        if self.on_save_callback:
            self.on_save_callback(p)

    def _handle_delete(self):
        if not self.selected_provider_id:
            return
        if messagebox.askyesno("确认删除", "确定删除该模型供应商配置吗？", parent=self):
            ai_client.delete_provider(self.data_store, self.selected_provider_id)
            data_api.save_data(self.data_store)
            self._select_first_or_new()

    def _refresh_all_status(self):
        providers = self.ai_config.get("providers", [])
        if not providers:
            return
        self.tip_lbl.configure(text="正在并发探测所有模型供应商连通状态...", text_color=Theme.INFO)

        def _check_all():
            for p in providers:
                if p.get("api_key") and p.get("models"):
                    ok, msg, _ = ai_client.test_connection(p, timeout=5)
                    p["status"] = "online" if ok else "offline"
                else:
                    p["status"] = "idle"
            def _update():
                data_api.save_data(self.data_store)
                self._render_left_list()
                self.tip_lbl.configure(text="已完成全部供应商状态检测！", text_color=Theme.SUCCESS)
            self.after(0, _update)

        threading.Thread(target=_check_all, daemon=True).start()
