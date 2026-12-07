# -*- coding: utf-8 -*-
"""学科与卡片色彩自定义设置弹窗 (Color Settings Dialog)
允许用户完全自由自定义每门学科卡片的主色调，提供 16 种高级设计师调色板与系统万能调色盘。
"""
from tkinter import colorchooser
import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api

PRESET_SWATCHES = [
    ("#6FB3FF", "冰川蓝"),
    ("#7BDC9E", "薄荷绿"),
    ("#FF9E7D", "暖桃红"),
    ("#B79CFF", "薰衣草"),
    ("#FFD166", "蜜糖金"),
    ("#F87171", "珊瑚红"),
    ("#38BDF8", "晴空蓝"),
    ("#34D399", "翡翠绿"),
    ("#F472B6", "樱花粉"),
    ("#A78BFA", "梦幻紫"),
    ("#FB923C", "鲜橙金"),
    ("#2DD4BF", "海岛青"),
    ("#D97757", "陶土红"),
    ("#6366F1", "灵动靛"),
    ("#84CC16", "青柠绿"),
    ("#EC4899", "蔷薇粉")
]

class ColorSettingsDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, on_colors_changed=None, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.on_colors_changed = on_colors_changed

        self.title("🎨 自定义学科与卡片色彩")
        self.geometry("640x560")
        self.minsize(560, 480)
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        # 1. 顶部 Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))

        title_lbl = ctk.CTkLabel(
            header,
            text="🎨 自定义每门学科卡片的主题色",
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_lbl.pack(anchor="w")

        desc_lbl = ctk.CTkLabel(
            header,
            text="点击预设马卡龙色板或「调色盘」自由挑选任何颜色，卡片底色与高亮光带将即时联动适配！",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        desc_lbl.pack(anchor="w", pady=(2, 0))

        # 2. 学科列表滚动容器
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=16, pady=4)
        self._render_sections()

        # 3. 底部操作栏
        bottom_bar = ctk.CTkFrame(self, fg_color="transparent")
        bottom_bar.grid(row=2, column=0, sticky="ew", padx=20, pady=(10, 16))

        reset_btn = ctk.CTkButton(
            bottom_bar,
            text="↺ 恢复默认色彩",
            font=Theme.font_body(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_SECONDARY,
            hover_color=Theme.BORDER,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_reset_defaults
        )
        reset_btn.pack(side="left")

        save_btn = ctk.CTkButton(
            bottom_bar,
            text="✓ 完成保存并应用",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER,
            height=36,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_save_and_close
        )
        save_btn.pack(side="right")

    def _render_sections(self):
        for w in self.scroll.winfo_children():
            w.destroy()

        sections = self.data_store.get("sections", [])

        for sec in sections:
            sec_key = sec.get("key")
            name = sec.get("name", "未命名")
            curr_color = sec.get("color", "#6366F1")

            # 单学科色块卡片
            sec_card = ctk.CTkFrame(
                self.scroll,
                fg_color=Theme.BG_INPUT,
                corner_radius=Theme.RADIUS_CARD,
                border_width=1,
                border_color=Theme.BORDER
            )
            sec_card.pack(fill="x", pady=6, padx=4)

            # 行内顶栏：名称与当前色块
            top_row = ctk.CTkFrame(sec_card, fg_color="transparent")
            top_row.pack(fill="x", padx=14, pady=(10, 6))

            # 当前色块预览
            color_badge = ctk.CTkFrame(
                top_row,
                width=24,
                height=24,
                fg_color=curr_color,
                corner_radius=6
            )
            color_badge.pack(side="left", padx=(0, 10))

            n_lbl = ctk.CTkLabel(
                top_row,
                text=name,
                font=Theme.font_headline(),
                text_color=Theme.TEXT_PRIMARY
            )
            n_lbl.pack(side="left")

            hex_lbl = ctk.CTkLabel(
                top_row,
                text=f"({curr_color})",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED
            )
            hex_lbl.pack(side="left", padx=8)

            # 系统调色盘自选按钮
            picker_btn = ctk.CTkButton(
                top_row,
                text="🎨 万能调色盘",
                font=Theme.font_caption(),
                width=90,
                height=26,
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_PRIMARY,
                hover_color=Theme.BG_PILL,
                border_width=1,
                border_color=Theme.BORDER,
                command=lambda k=sec_key, c=curr_color: self._open_system_picker(k, c)
            )
            picker_btn.pack(side="right")

            # 预设推荐快选色条
            swatch_box = ctk.CTkFrame(sec_card, fg_color="transparent")
            swatch_box.pack(fill="x", padx=14, pady=(0, 10))

            for s_hex, s_name in PRESET_SWATCHES[:12]: # 显示前 12 个经典色
                s_btn = ctk.CTkButton(
                    swatch_box,
                    text="",
                    width=26,
                    height=26,
                    fg_color=s_hex,
                    hover_color=s_hex,
                    corner_radius=5,
                    border_width=2 if s_hex.lower() == curr_color.lower() else 0,
                    border_color="#FFFFFF" if s_hex.lower() == curr_color.lower() else "transparent",
                    command=lambda k=sec_key, c=s_hex: self._set_sec_color(k, c)
                )
                s_btn.pack(side="left", padx=3)

    def _set_sec_color(self, sec_key, new_hex):
        sections = self.data_store.get("sections", [])
        for s in sections:
            if s.get("key") == sec_key:
                s["color"] = new_hex
                break
        self._render_sections()
        if self.on_colors_changed:
            self.on_colors_changed()

    def _open_system_picker(self, sec_key, curr_color):
        # 传 parent:本对话框 topmost,不挂 parent 时取色器可能被压在下面
        color_tuple = colorchooser.askcolor(color=curr_color, title="选择卡片专属色彩",
                                            parent=self)
        if color_tuple and color_tuple[1]:
            self._set_sec_color(sec_key, color_tuple[1].upper())

    def _handle_reset_defaults(self):
        defaults = {
            "course": "#FFD166",
            "math": "#6FB3FF",
            "english": "#7BDC9E",
            "politics": "#FF9E7D",
            "major": "#B79CFF",
        }
        sections = self.data_store.get("sections", [])
        for s in sections:
            k = s.get("key")
            if k in defaults:
                s["color"] = defaults[k]
        self._render_sections()
        if self.on_colors_changed:
            self.on_colors_changed()

    def _handle_save_and_close(self):
        data_api.save_data(self.data_store)
        if self.on_colors_changed:
            self.on_colors_changed()
        self.destroy()
