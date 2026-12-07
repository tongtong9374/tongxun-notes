# -*- coding: utf-8 -*-
"""全新现代化设计系统 Design Tokens
支持动态明暗双模 (Light / Dark) 自动适配与预设主题。
"""

class Theme:
    # 字体规范
    FONT_FAMILY = "Microsoft YaHei UI"
    FONT_FAMILY_MONO = "Consolas"

    @classmethod
    def font_title(cls):
        return (cls.FONT_FAMILY, 20, "bold")

    @classmethod
    def font_headline(cls):
        return (cls.FONT_FAMILY, 15, "bold")

    @classmethod
    def font_body(cls):
        return (cls.FONT_FAMILY, 13)

    @classmethod
    def font_bold(cls):
        return (cls.FONT_FAMILY, 13, "bold")

    @classmethod
    def font_caption(cls):
        return (cls.FONT_FAMILY, 11)

    @classmethod
    def font_timer(cls):
        return (cls.FONT_FAMILY_MONO, 28, "bold")

    @classmethod
    def font_timer_small(cls):
        return (cls.FONT_FAMILY_MONO, 14, "bold")

    # 动态色元组 (Light 模式色, Dark 模式色)
    # 背景与表面
    BG_ROOT = ("#F8FAFC", "#0F172A")        # 最底层大背景 (Slate 50 / Slate 900)
    BG_SIDEBAR = ("#F1F5F9", "#0B1120")     # 侧边栏底色
    BG_CARD = ("#FFFFFF", "#1E293B")        # 卡片/看板板面 (纯白 / Slate 800)
    BG_CARD_HOVER = ("#F8FAFC", "#273549")  # 悬浮态
    BG_INPUT = ("#F1F5F9", "#0F172A")       # 输入框/搜索槽
    BG_PILL = ("#E2E8F0", "#334155")        # 胶囊微底色

    # 边框与分割
    BORDER = ("#E2E8F0", "#334155")         # 细边框
    BORDER_LIGHT = ("#F1F5F9", "#1E293B")   # 极细/内嵌分割
    BORDER_ACCENT = ("#6366F1", "#818CF8")  # 聚焦描边

    # 文本层次
    TEXT_PRIMARY = ("#0F172A", "#F8FAFC")   # 主标题/主要文字
    TEXT_SECONDARY = ("#475569", "#94A3B8") # 次要文字/副标题
    TEXT_MUTED = ("#94A3B8", "#64748B")     # 占位/辅助提示
    TEXT_DONE = ("#CBD5E1", "#475569")      # 已完成划线字色

    # 品牌与功能色
    ACCENT = ("#6366F1", "#818CF8")         # 灵动靛蓝 (Indigo 500/400)
    ACCENT_HOVER = ("#4F46E5", "#6366F1")
    ACCENT_BG = ("#EEF2FF", "#1E1B4B")      # 强调色淡底 (Tag/Badge)

    SUCCESS = ("#10B981", "#34D399")        # 翠绿成功
    SUCCESS_BG = ("#ECFDF5", "#064E3B")

    WARNING = ("#F59E0B", "#FBBF24")        # 琥珀警告/专注
    WARNING_BG = ("#FFFBEB", "#451A03")

    DANGER = ("#EF4444", "#F87171")         # 烈焰红/删除
    DANGER_BG = ("#FEF2F2", "#450A0A")

    INFO = ("#0EA5E9", "#38BDF8")           # 晴天青蓝
    INFO_BG = ("#F0F9FF", "#082F49")

    # 交互圆角与间距
    RADIUS_CARD = 14
    RADIUS_BUTTON = 8
    RADIUS_PILL = 20
    RADIUS_INPUT = 8

    # ---- 卡片专属调色板(2026-09-25 组件树合一:与 ui.theme.Theme 同签名,
    #      合并后的 stats_view 学科分布区在 jimi 下也需要它)----
    @staticmethod
    def _blend(c1, c2, factor):
        """将 c2 按 factor 比例混合入 c1(两色均为 #RRGGBB)。"""
        try:
            r1, g1, b1 = (int(c1[i:i + 2], 16) for i in (1, 3, 5))
            r2, g2, b2 = (int(c2[i:i + 2], 16) for i in (1, 3, 5))
            mix = lambda a, b: int(round(a * (1 - factor) + b * factor))
            return f"#{mix(r1, r2):02X}{mix(g1, g2):02X}{mix(b1, b2):02X}"
        except Exception:
            return c1

    # ---- 用户主题跟随(夜班2遗留项落地 2026-09-26) ----
    # 浅色主题按 themes.py 调色板运行时注入本类属性(单色注入为 (v, v) 双值);
    # 深色主题与未知名回退内置浅色调色板(themes_audit.md 的低风险方案)。
    _DEFAULTS = {}

    @classmethod
    def _snapshot(cls):
        if not cls._DEFAULTS:
            cls._DEFAULTS = {
                k: v for k, v in vars(cls).items()
                if k.isupper() and not k.startswith("RADIUS")
                and isinstance(v, tuple)}
        return cls._DEFAULTS

    _PALETTE_MAP = {
        "bg": "BG_ROOT", "bg_light": "BG_SIDEBAR",
        "panel": "BG_CARD", "panel2": "BG_CARD_HOVER",
        "field": "BG_INPUT", "chip_bg": "BG_PILL",
        "line": "BORDER", "line_light": "BORDER_LIGHT",
        "accent": "BORDER_ACCENT",
        "text": "TEXT_PRIMARY", "text_dim": "TEXT_SECONDARY",
        "subtle": "TEXT_MUTED", "done_c": "TEXT_DONE",
        "accent2": "ACCENT", "accent_dark": "ACCENT_HOVER",
        "accent_light": "ACCENT_BG",
        "good": "SUCCESS", "good_light": "SUCCESS_BG",
        "danger": "DANGER", "danger_light": "DANGER_BG",
        "warning": "WARNING", "info": "INFO",
    }

    @classmethod
    def apply_theme(cls, palette):
        """把 themes.py 的浅色调色板注入本类(同名单色 (v, v))。"""
        cls._snapshot()
        for src, dst in cls._PALETTE_MAP.items():
            v = palette.get(src)
            if isinstance(v, str) and v.startswith("#"):
                setattr(cls, dst, (v, v))

    @classmethod
    def reset_theme(cls):
        """恢复内置浅色调色板。"""
        for k, v in cls._snapshot().items():
            setattr(cls, k, v)

    @classmethod
    def get_card_palette(cls, sec_color):
        """为看板卡片生成专属轻彩调色板(浅色底 12% 晕染,与 ui.theme 同算法)。"""
        if not sec_color or not str(sec_color).startswith('#'):
            sec_color = "#6366F1"
        return {
            "strip": sec_color,
            "bg_card": (cls._blend("#FFFFFF", sec_color, 0.12),
                        cls._blend("#1E293B", sec_color, 0.18)),
            "bg_header": (cls._blend("#FFFFFF", sec_color, 0.20),
                          cls._blend("#1E293B", sec_color, 0.26)),
            "border": (cls._blend("#E2E8F0", sec_color, 0.40),
                       cls._blend("#334155", sec_color, 0.45)),
            "badge_bg": (cls._blend("#FFFFFF", sec_color, 0.32),
                         cls._blend("#1E293B", sec_color, 0.42)),
            "accent": sec_color,
        }
