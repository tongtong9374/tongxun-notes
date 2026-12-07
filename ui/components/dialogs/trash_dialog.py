# -*- coding: utf-8 -*-
"""任务回收站弹窗 (Trash Dialog)
安全保存已删除的任务，支持一键还原与彻底清空。
"""
import customtkinter as ctk
from ui.theme import Theme
from ui.components import ux
from core import data as data_api

class TrashDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, on_restored, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.on_restored = on_restored

        self.title("🗑️ 任务回收站")
        self.geometry("450x420")
        self.minsize(360, 320)
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)
        # 落在主窗正中(而不是屏幕中央或一堆叠在左上角的窗口里),并补 Esc 出口
        ux.center_on_parent(self, 450, 420)
        ux.enable_close(self)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        # 1. 顶部 Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 8))

        title_lbl = ctk.CTkLabel(
            header,
            text="🗑️ 已删除任务列表 (最多保留 50 项)",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_lbl.pack(side="left")
        self.title_lbl = title_lbl

        clear_btn = ctk.CTkButton(
            header,
            text="清空回收站",
            font=Theme.font_caption(),
            fg_color="transparent",
            text_color=Theme.DANGER,
            hover_color=Theme.DANGER_BG,
            height=28,
            cursor="hand2",
            command=self._clear_trash
        )
        clear_btn.pack(side="right")
        ux.bind(clear_btn, "彻底删除全部回收项（不可恢复，会先确认）")

        # 2. 回收项列表
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=14, pady=4)
        self._render_items()

    def _render_items(self):
        for w in self.scroll.winfo_children():
            w.destroy()

        trash_list = data_api.get_trash(self.data_store)
        try:
            self.title_lbl.configure(
                text=f"🗑️ 回收站 · {len(trash_list)} 项 (最多保留 50 项)"
                if trash_list else "🗑️ 回收站 (最多保留 50 项)")
        except Exception:
            pass
        if not trash_list:
            empty = ctk.CTkLabel(
                self.scroll,
                text="回收站空空如也 🌿",
                font=Theme.font_body(),
                text_color=Theme.TEXT_MUTED
            )
            empty.pack(pady=50)
            return

        for rec in reversed(trash_list):
            rid = rec.get("id")
            item = rec.get("item", {})
            text = item.get("text", "")
            d = rec.get("date", "")

            row = ctk.CTkFrame(self.scroll, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON, height=38)
            row.pack(fill="x", pady=3)

            info_box = ctk.CTkFrame(row, fg_color="transparent")
            info_box.pack(side="left", fill="x", expand=True, padx=10)

            t_lbl = ctk.CTkLabel(info_box, text=text, font=Theme.font_body(),
                                 text_color=Theme.TEXT_PRIMARY, anchor="w",
                                 justify="left", wraplength=280)
            t_lbl.pack(fill="x")

            d_lbl = ctk.CTkLabel(info_box, text=f"原日期: {d}", font=Theme.font_caption(), text_color=Theme.TEXT_MUTED, anchor="w")
            d_lbl.pack(fill="x")

            res_btn = ctk.CTkButton(
                row,
                text="还原",
                font=Theme.font_caption(),
                width=50,
                height=26,
                fg_color=Theme.ACCENT_BG,
                text_color=Theme.ACCENT,
                hover_color=Theme.BG_PILL,
                cursor="hand2",
                # 按唯一 id 还原:列表被裁剪/另一窗口删除后,快照下标会错位
                command=(lambda rid=rid: self._handle_restore(rid)) if rid
                        else (lambda i=trash_list.index(rec): self._handle_restore_legacy(i))
            )
            res_btn.pack(side="right", padx=8)
            ux.bind(res_btn, f"放回 {d} 这一天")

    def _handle_restore(self, rec_id):
        data_api.restore_trash_by_id(self.data_store, rec_id)
        data_api.save_data(self.data_store)
        self._render_items()
        if self.on_restored:
            self.on_restored()

    def _handle_restore_legacy(self, idx):
        # 兜底:极端老的记录缺 id(_adopt 加载时会补,正常到不了这里)
        data_api.restore_trash(self.data_store, idx)
        data_api.save_data(self.data_store)
        self._render_items()
        if self.on_restored:
            self.on_restored()

    def _clear_trash(self):
        trash = data_api.get_trash(self.data_store)
        if not trash:
            return
        # 不可逆操作必须二次确认:一键清掉 50 条历史太伤了
        if not ux.confirm_destructive(
                self, "清空回收站",
                f"回收站里 {len(trash)} 项将被彻底删除，无法再恢复。\n\n确定清空吗？"):
            return
        trash.clear()
        data_api.save_data(self.data_store)
        self._render_items()
