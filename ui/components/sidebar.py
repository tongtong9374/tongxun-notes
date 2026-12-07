# -*- coding: utf-8 -*-
"""现代化侧边导航栏组件 (Sidebar)
集成 9 大考研工作台导航、主题切换 (含主题 A 陶土)、外观双模、桌面挂件与数据管理。
"""
import customtkinter as ctk
from ui.theme import Theme
from ui.components import ux


class Sidebar(ctk.CTkFrame):
    def __init__(self, master, on_navigate, on_toggle_mode, on_change_theme=None,
                 on_open_float=None, on_open_trash=None, on_open_cloud=None,
                 on_open_color_settings=None, on_switch_classic=None,
                 on_open_reminders=None, on_open_routine=None, on_open_tools=None, on_add_section=None, workspace_mode="modern2", **kwargs):
        self.on_switch_classic = on_switch_classic
        self.on_open_tools = on_open_tools
        self.on_add_section = on_add_section
        self.workspace_mode = workspace_mode
        super().__init__(
            master,
            fg_color=Theme.BG_SIDEBAR,
            width=210,
            corner_radius=0,
            border_width=1,
            border_color=Theme.BORDER,
            **kwargs
        )
        self.on_navigate = on_navigate
        self.on_toggle_mode = on_toggle_mode
        self.on_change_theme = on_change_theme
        self.on_open_float = on_open_float
        self.on_open_trash = on_open_trash
        self.on_open_cloud = on_open_cloud
        self.on_open_color_settings = on_open_color_settings
        self.on_open_reminders = on_open_reminders
        self.on_open_routine = on_open_routine

        self.current_tab = "board"
        self._buttons = {}

        self.grid_rowconfigure(2, weight=1) # 菜单列表自适应
        self.grid_columnconfigure(0, weight=1)

        self._build_ui()

    def _build_ui(self):
        # 1. 顶部品牌区
        brand_frame = ctk.CTkFrame(self, fg_color="transparent")
        brand_frame.grid(row=0, column=0, padx=16, pady=(16, 10), sticky="ew")

        title_label = ctk.CTkLabel(
            brand_frame,
            text="潼讯便签",
            font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY
        )
        title_label.pack(anchor="w")

        sub_badge = ctk.CTkLabel(
            brand_frame,
            text="基米 · 完整工作区" if self.workspace_mode == "jimi" else "任务 · 专注 · 每日成长",
            font=Theme.font_caption(),
            text_color=Theme.ACCENT,
            fg_color=Theme.ACCENT_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        sub_badge.pack(anchor="w", pady=(4, 0))
        if self.on_open_tools:
            ctk.CTkButton(brand_frame, text="完整工具箱  →",height=30,
                font=Theme.font_bold(),command=self.on_open_tools,
                fg_color=Theme.BG_CARD,text_color=Theme.TEXT_PRIMARY,
                border_width=1,border_color=Theme.BORDER,
                hover_color=Theme.BG_PILL).pack(fill='x',pady=(10,0))

        # 分割线
        sep = ctk.CTkFrame(self, height=1, fg_color=Theme.BORDER)
        sep.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))

        # 2. 9 大工作台导航菜单 (滚动容器保证小屏幕自适应)
        self.nav_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.nav_scroll.grid(row=2, column=0, sticky="nsew", padx=4, pady=0)

        nav_items = [
            ("board", "📋  今日看板", "各学科任务卡片，勾选完成 / 快捷顺延 / 置顶"),
            ("major", "🎯  大项目目标", "长期目标与里程碑，可一键把达成项搬到今天"),
            ("calendar", "📅  全景月历", "按月查看每天完成情况，点日期切换"),
            ("schedule", "🔄  日程流水", "每日 / 每周 / 每月循环日程"),
            ("focus", "⏱️  沉浸专注", "按学科计时，结束后自动归入学习时长"),
            ("diary", "📝  每日复盘", "每天一句话复盘，记录坚持"),
            ("sleep", "🛏️  起居作息", "早起与入睡打卡"),
            ("stats", "📊  深度统计", "打卡热力图、成就徽章、数据体检与导出"),
            ("ai", "🤖  AI 助教", "让 AI 帮你拆任务、总结今天"),
        ]

        for key, label, tip in nav_items:
            btn = ctk.CTkButton(
                self.nav_scroll,
                text=label,
                font=Theme.font_bold(),
                fg_color="transparent",
                text_color=Theme.TEXT_SECONDARY,
                hover_color=Theme.BG_PILL,
                height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                anchor="w",
                cursor="hand2",
                command=lambda k=key: self._on_tab_click(k)
            )
            btn.pack(fill="x", padx=8, pady=2)
            ux.bind(btn, tip)
            self._buttons[key] = btn

        self._highlight_active_tab()
        if self.on_add_section:
            ctk.CTkButton(self.nav_scroll, text="＋ 新建学科分类", height=30,
                font=Theme.font_caption(), command=self.on_add_section,
                fg_color=Theme.ACCENT_BG, text_color=Theme.ACCENT,
                hover_color=Theme.BG_PILL).pack(fill="x", padx=8, pady=(12, 4))

        # 3. 底部快捷工具与设置区
        bottom_frame = ctk.CTkFrame(self, fg_color="transparent")
        bottom_frame.grid(row=3, column=0, padx=12, pady=(8, 14), sticky="ew")

        # 主题切换下拉框 (包含主题 A Claude 陶土)
        theme_box = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        theme_box.pack(fill="x", pady=(0, 6))

        theme_lbl = ctk.CTkLabel(
            theme_box,
            text="🎨 色彩主题:",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        theme_lbl.pack(anchor="w", padx=2, pady=(0, 3))

        current_theme_disp = Theme.THEMES_PALETTES.get(Theme.current_theme, {}).get("name", Theme.current_theme)
        # 下拉列全所有可用主题:2.0 预设 + 经典主题库(共 30 套)。此前只硬编码
        # 4 项,主题库扩充后 26 套在 2.0 界面里根本选不到。
        self._theme_opts = self._collect_themes()
        if current_theme_disp not in [n for n, _ in self._theme_opts]:
            self._theme_opts.insert(0, (current_theme_disp, Theme.current_theme))
        self.theme_dropdown = ctk.CTkOptionMenu(
            theme_box,
            values=[n for n, _ in self._theme_opts],
            font=Theme.font_caption(),
            height=26,
            fg_color=Theme.BG_CARD,
            button_color=Theme.ACCENT,
            button_hover_color=Theme.ACCENT_HOVER,
            text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._handle_theme_select
        )
        self.theme_dropdown.set(current_theme_disp)
        self.theme_dropdown.pack(fill="x")
        ux.bind(self.theme_dropdown,
                f"共 {len(self._theme_opts)} 套配色（含经典版全部主题），点击切换")

        # 文字与图标共同表达用途；两列保证窄侧栏每个入口仍可点到。
        tool_row = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        tool_row.pack(fill="x", pady=(2, 6))
        tool_row.grid_columnconfigure((0, 1), weight=1, uniform="tools")
        tools = [
            ("📌 桌面挂件", self.on_open_float, "桌面置顶悬浮便签，可直接勾选完成"),
            ("☁ 备份恢复", self.on_open_cloud, "查看 OneDrive / Google Drive 快照与恢复记录"),
            ("🎨 卡片配色", self.on_open_color_settings, "批量设置各学科卡片颜色"),
            ("🗑 回收站", self.on_open_trash, "删掉的任务可以在这里还原"),
            ("↔ 经典界面", self.on_switch_classic, "切回经典界面；共用同一份数据，应用自动重启一次"),
        ]
        for index, (label, command, tip) in enumerate(item for item in tools if item[1]):
            btn = ctk.CTkButton(
                tool_row, text=label, command=command, width=84, height=30,
                font=Theme.font_caption(), fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_SECONDARY, hover_color=Theme.BG_PILL,
                corner_radius=Theme.RADIUS_BUTTON, cursor="hand2")
            btn.grid(row=index // 2, column=index % 2, sticky="ew", padx=2, pady=2)
            ux.bind(btn, tip)

        # ⏰ 定时提醒设置(独立整行,避免 tool_row 横向拥挤;夜班2 dev31)
        if self.on_open_reminders:
            rem_btn = ctk.CTkButton(
                bottom_frame,
                text="⏰ 定时提醒",
                font=Theme.font_caption(),
                height=28,
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_PRIMARY,
                hover_color=Theme.BG_PILL,
                corner_radius=Theme.RADIUS_BUTTON,
                cursor="hand2",
                command=self.on_open_reminders
            )
            rem_btn.pack(fill="x", pady=(0, 6))
            ux.bind(rem_btn, "按钟点提醒某个学科（到点弹提示，可稍后 10 分钟）")

        # ⚙ 每日例行模板(夜班2 dev33)
        if getattr(self, "on_open_routine", None):
            routine_btn = ctk.CTkButton(
                bottom_frame,
                text="⚙ 每日例行",
                font=Theme.font_caption() if self.on_open_reminders else Theme.font_body(),
                height=28 if self.on_open_reminders else 34,
                fg_color=Theme.BG_CARD,
                text_color=Theme.TEXT_PRIMARY,
                hover_color=Theme.BG_PILL,
                corner_radius=Theme.RADIUS_BUTTON,
                cursor="hand2",
                command=self.on_open_routine
            )
            routine_btn.pack(fill="x", pady=(0, 6))
            ux.bind(routine_btn, "每天自动补进的固定任务清单（每行一条）")

        # 明暗模式切换按钮
        self.mode_btn = ctk.CTkButton(
            bottom_frame,
            text="🌓 浅色 / 深色外观",
            font=Theme.font_caption(),
            fg_color=Theme.BG_CARD,
            text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BG_PILL,
            border_width=1,
            border_color=Theme.BORDER,
            corner_radius=Theme.RADIUS_BUTTON,
            height=28,
            cursor="hand2",
            command=self.on_toggle_mode
        )
        self.mode_btn.pack(fill="x", pady=(0, 6))
        ux.bind(self.mode_btn, "浅色 / 深色外观互换（与色彩主题是两回事）")

        # 云同步状态徽标:措辞与颜色保持"说明"性质,不代表刚刚同步过成功
        isolated_lbl = ctk.CTkLabel(
            bottom_frame,
            text="本地记录 · 支持双通道备份",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED
        )
        isolated_lbl.pack(anchor="w", padx=2)
        ux.bind(isolated_lbl, "备份是否可用取决于本机设置与网络；\n"
                              "点「备份恢复」查看当前状态与恢复快照")

    def _on_tab_click(self, tab_key):
        self.current_tab = tab_key
        self._highlight_active_tab()
        if self.on_navigate:
            self.on_navigate(tab_key)

    def _highlight_active_tab(self):
        for key, btn in self._buttons.items():
            if key == self.current_tab:
                # hover_color 必须一起换:否则悬停在"当前页"按钮上会被刷成
                # 浅灰底,选中态一闪一闪像坏了
                btn.configure(
                    fg_color=Theme.ACCENT,
                    hover_color=Theme.ACCENT_HOVER,
                    text_color="#FFFFFF"
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    hover_color=Theme.BG_PILL,
                    text_color=Theme.TEXT_SECONDARY
                )

    def _collect_themes(self):
        """汇总全部可选主题 → [(显示名, key)]。

        2.0 预设调色板(带括号副标题的显示名)+ 经典版主题库(未进过 2.0 的
        按原名列出,首次选择时由 Theme.set_theme 自适应转换)。
        """
        opts, seen = [], set()
        for key, pal in Theme.THEMES_PALETTES.items():
            name = pal.get("name", key) if isinstance(pal, dict) else key
            if name in seen:
                continue
            seen.add(name)
            opts.append((name, key))
        try:
            from ui.themes import THEMES
            for key in THEMES:
                if key in seen:
                    continue
                seen.add(key)
                opts.append((key, key))
        except Exception:
            pass
        return opts

    def _handle_theme_select(self, val):
        for name, key in getattr(self, "_theme_opts", []):
            if name == val:
                if self.on_change_theme:
                    self.on_change_theme(key)
                return
        # 兜底:外部直接塞进来的旧显示名
        for token, key in (("水泥工业", "水泥工业"), ("深紫魅影", "深紫魅影"),
                           ("主题 A", "A"), ("陶土", "A"), ("现代灵动", "default")):
            if token in str(val):
                if self.on_change_theme:
                    self.on_change_theme(key)
                return
        if self.on_change_theme:
            self.on_change_theme(val)
