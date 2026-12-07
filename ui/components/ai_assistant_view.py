# -*- coding: utf-8 -*-
"""AI 考研助教与智能对话界面组件
支持：多模型自由切换、知识点问答、任务智能拆解并推送到看板、复盘生成
"""
import threading
import customtkinter as ctk
from ui.theme_facade import Theme  # 门面:按 ui_mode 注入 modern2/jimi 主题
from core import ai_client
from core import data as data_api

class AIAssistantView(ctk.CTkFrame):
    def __init__(self, master, data_store, on_open_settings, on_task_created=None, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            **kwargs
        )
        self.data_store = data_store
        self.on_open_settings = on_open_settings
        self.on_task_created = on_task_created

        self.ai_config = ai_client.get_ai_config(self.data_store)
        self.messages = []
        self.is_generating = False

        self._build_ui()
        self._load_available_models()

    def _build_ui(self):
        # 1. 顶部模型选择与工具栏
        top_bar = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            height=54,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        top_bar.pack(fill="x", padx=16, pady=(10, 10))

        title_lbl = ctk.CTkLabel(
            top_bar,
            text="🤖 潼讯 AI 考研助教",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_lbl.pack(side="left", padx=16)

        # 模型选择器
        self.model_selector = ctk.CTkOptionMenu(
            top_bar,
            values=["暂无模型 (请先配置)"],
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            button_color=Theme.BG_PILL,
            button_hover_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            dropdown_text_color=Theme.TEXT_PRIMARY,
            dropdown_fg_color=Theme.BG_CARD,
            dropdown_hover_color=Theme.BG_PILL,
            corner_radius=Theme.RADIUS_BUTTON,
            width=220
        )
        self.model_selector.pack(side="left", padx=8)

        # 齿轮设置按钮
        settings_btn = ctk.CTkButton(
            top_bar,
            text="⚙️ 模型设置",
            font=Theme.font_body(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER,
            width=90,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self.on_open_settings
        )
        settings_btn.pack(side="right", padx=12)

        # 清屏按钮
        clear_btn = ctk.CTkButton(
            top_bar,
            text="🗑 清空记录",
            font=Theme.font_body(),
            fg_color="transparent",
            text_color=Theme.TEXT_MUTED,
            hover_color=Theme.DANGER_BG,
            width=80,
            height=32,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._clear_history
        )
        clear_btn.pack(side="right", padx=4)

        # 2. 快捷指令 Chips
        quick_frame = ctk.CTkFrame(self, fg_color="transparent", height=36)
        quick_frame.pack(fill="x", padx=16, pady=(0, 8))

        prompts = [
            ("💡 高数格林公式精讲", "请用通俗生动的语言，帮我深入解析高数中格林公式的核心概念、应用条件及经典解题技巧。"),
            ("🎯 拆解今日复习任务", "请帮我把【复习专业课化工原理吸收章节】合理拆解为 3 个具体可执行的 45 分钟小任务，按格式列出。"),
            ("📝 总结考研政治常考点", "请为我提炼考研政治马原部分唯物辩证法三大规律的高频考点速记口诀。"),
        ]

        for label, prompt in prompts:
            btn = ctk.CTkButton(
                quick_frame,
                text=label,
                font=Theme.font_caption(),
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                border_width=1,
                border_color=Theme.BORDER,
                height=28,
                corner_radius=Theme.RADIUS_PILL,
                command=lambda p=prompt: self._fill_and_send(p)
            )
            btn.pack(side="left", padx=4)

        # 3. 聊天消息展示区域 (滚动框)
        self.chat_scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        self.chat_scroll.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        # 初始欢迎语
        self._add_assistant_bubble(
            "同学你好！我是你的专属考研 AI 助手 📚\n"
            "你可以随时问我高等数学、专业课、考研英语或政治的任何疑难知识点，或者让我帮你一键拆解今天的复习任务！"
        )

        # 4. 底部输入与发送区域
        input_bar = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER,
            height=60
        )
        input_bar.pack(fill="x", padx=16, pady=(0, 16))

        self.input_entry = ctk.CTkEntry(
            input_bar,
            placeholder_text="输入问题或复习需求... (按回车直接发送)",
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            height=42,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.input_entry.pack(side="left", fill="x", expand=True, padx=12, pady=8)
        self.input_entry.bind("<Return>", lambda e: self._send_message())

        self.send_btn = ctk.CTkButton(
            input_bar,
            text="发 送 🚀",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER,
            width=90,
            height=40,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._send_message
        )
        self.send_btn.pack(side="right", padx=(0, 12), pady=8)

    def _load_available_models(self):
        providers = self.ai_config.get("providers", [])
        options = []
        self._provider_model_map = {}
        for p in providers:
            pname = p.get("name", "未命名")
            for m in p.get("models", []):
                opt = f"{pname} · {m}"
                options.append(opt)
                self._provider_model_map[opt] = (p, m)

        if options:
            self.model_selector.configure(values=options)
            self.model_selector.set(options[0])
        else:
            self.model_selector.configure(values=["请先点击【模型设置】添加模型"])
            self.model_selector.set("请先点击【模型设置】添加模型")

    def _fill_and_send(self, prompt_text):
        if self.is_generating:
            return
        self.input_entry.delete(0, "end")
        self.input_entry.insert(0, prompt_text)
        self._send_message()

    def _send_message(self):
        if self.is_generating:
            return

        text = self.input_entry.get().strip()
        if not text:
            return

        chosen_opt = self.model_selector.get()
        if not hasattr(self, "_provider_model_map") or chosen_opt not in self._provider_model_map:
            self._add_assistant_bubble("⚠️ 尚未配置有效模型，请点击右上角【⚙️ 模型设置】添加并配置你的 API 端点。")
            return

        provider, model_name = self._provider_model_map[chosen_opt]
        if not provider.get("api_key"):
            self._add_assistant_bubble(f"⚠️ 供应商 [{provider.get('name')}] 尚未填入 API Key，请点击【模型设置】补充。")
            return

        # 1. 展现用户气泡
        self._add_user_bubble(text)
        self.input_entry.delete(0, "end")
        self.messages.append({"role": "user", "content": text})

        # 2. 占位助手气泡
        loading_bubble = self._add_assistant_bubble("⏳ 思考组织答案中...")
        self.is_generating = True
        self.send_btn.configure(text="生成中...", state="disabled")

        def _call_api():
            sys_prompt = (
                "你是一个专业、严谨且亲切的考研导师与学习助手。\n"
                "解答考研数学、专业课、英语与政治知识点时，逻辑条理清晰，公式符号规范，重点突出。"
            )
            try:
                reply = ai_client.chat_completion(
                    provider=provider,
                    model=model_name,
                    messages=self.messages,
                    system_prompt=sys_prompt
                )
                if not reply:
                    reply = "(模型返回了空回复，请检查 API 端点与 Key 状态)"
            except Exception as e:
                reply = f"❌ 调用失败: {str(e)}"

            def _update_ui():
                self.is_generating = False
                self.send_btn.configure(text="发 送 🚀", state="normal")
                loading_bubble.configure(text=reply)
                self.messages.append({"role": "assistant", "content": reply})
            self.after(0, _update_ui)

        threading.Thread(target=_call_api, daemon=True).start()

    def _add_user_bubble(self, text):
        box = ctk.CTkFrame(self.chat_scroll, fg_color="transparent")
        box.pack(fill="x", pady=6)

        bubble = ctk.CTkLabel(
            box,
            text=text,
            font=Theme.font_body(),
            text_color="#FFFFFF",
            fg_color=Theme.ACCENT,
            corner_radius=Theme.RADIUS_CARD,
            padx=14,
            pady=8,
            wraplength=540,
            justify="left"
        )
        bubble.pack(side="right", padx=10)
        return bubble

    def _add_assistant_bubble(self, text):
        box = ctk.CTkFrame(self.chat_scroll, fg_color="transparent")
        box.pack(fill="x", pady=6)

        bubble = ctk.CTkLabel(
            box,
            text=text,
            font=Theme.font_body(),
            text_color=Theme.TEXT_PRIMARY,
            fg_color=Theme.BG_INPUT,
            corner_radius=Theme.RADIUS_CARD,
            padx=14,
            pady=10,
            wraplength=600,
            justify="left"
        )
        bubble.pack(side="left", padx=10)
        return bubble

    def _clear_history(self):
        self.messages.clear()
        for w in self.chat_scroll.winfo_children():
            w.destroy()
        self._add_assistant_bubble("对话已清空。随时输入新问题开始探讨吧！")
