# -*- coding: utf-8 -*-
"""经典版独立 AI 考研助教弹窗 (AIAssistantDialog)
支持在经典版便签中随时唤起，多模型切换、知识点问答、大纲任务智能拆解与复盘润色。
"""
import customtkinter as ctk
from ui.components.ai_assistant_view import AIAssistantView
from ui.ai_settings_dialog import AISettingsDialog
from ui.theme_classic import Theme

class AIAssistantDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store):
        super().__init__(master)
        self.data_store = data_store
        self.title("潼讯 AI 考研助教")
        self.geometry("880x640")
        self.minsize(780, 520)
        self.configure(fg_color=Theme.BG_ROOT)

        self.after(10, self._center_on_master)

        self.view = AIAssistantView(
            self,
            data_store=self.data_store,
            on_open_settings=self._open_settings
        )
        self.view.pack(fill="both", expand=True)

    def _center_on_master(self):
        try:
            self.transient(self.master)
            x = self.master.winfo_rootx() + (self.master.winfo_width() - 880) // 2
            y = self.master.winfo_rooty() + (self.master.winfo_height() - 640) // 2
            self.geometry(f"+{max(10, x)}+{max(10, y)}")
        except Exception:
            pass

    def _open_settings(self):
        def _on_save(p):
            if hasattr(self.view, "_load_available_models"):
                self.view._load_available_models()
        AISettingsDialog(self, self.data_store, on_save_callback=_on_save)
