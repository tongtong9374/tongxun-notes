# -*- coding: utf-8 -*-
"""全新现代化设计系统 Design Tokens
支持动态明暗双模 (Light / Dark) 自动适配、主题 A (Claude 陶土) 与学科卡片专属轻彩调色板。
"""

def hex_to_rgb(hex_str):
    hex_str = hex_str.lstrip('#')
    if len(hex_str) == 3:
        hex_str = ''.join([c*2 for c in hex_str])
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))

def rgb_to_hex(rgb):
    return '#{:02X}{:02X}{:02X}'.format(max(0, min(255, int(rgb[0]))),
                                        max(0, min(255, int(rgb[1]))),
                                        max(0, min(255, int(rgb[2]))))

def blend_color(c1, c2, factor):
    """将 c2 按 factor 比例混合入 c1 中"""
    try:
        r1, g1, b1 = hex_to_rgb(c1)
        r2, g2, b2 = hex_to_rgb(c2)
        return rgb_to_hex((r1 * (1 - factor) + r2 * factor,
                           g1 * (1 - factor) + g2 * factor,
                           b1 * (1 - factor) + b2 * factor))
    except Exception:
        return c1

def palette_from_classic(name, p):
    """将经典版 themes.py 的色板字典自适应转换为 2.0 现代化设计规范元组"""
    is_dark = p.get("mode") == "dark"
    bg = p.get("bg", "#EDEDED" if not is_dark else "#0F0B1A")
    bg_light = p.get("bg_light", "#E1E1E1" if not is_dark else "#181325")
    panel = p.get("panel", "#FFFFFF" if not is_dark else "#1E1830")
    panel2 = p.get("panel2", "#DFDFDF" if not is_dark else "#2A2140")
    field = p.get("field", "#FFFFFF" if not is_dark else "#1A1428")
    line = p.get("line", "#CCCCCC" if not is_dark else "#453966")
    line_light = p.get("line_light", line)
    text = p.get("text", "#212529" if not is_dark else "#F5F3FA")
    text_dim = p.get("text_dim", "#495057" if not is_dark else "#EFECF7")
    subtle = p.get("subtle", "#6C757D" if not is_dark else "#B39FD4")
    done_c = p.get("done_c", "#A0A8AF" if not is_dark else "#8876A4")
    accent = p.get("accent", "#EA580C" if not is_dark else "#9B6EFF")
    accent_light = p.get("accent_light", accent)
    accent_dark = p.get("accent_dark", accent)
    chip_bg = p.get("chip_bg", blend_color(panel, accent, 0.15))
    good = p.get("good", "#3F855A" if not is_dark else "#7BD88F")
    warning = p.get("warning", "#DE7A22" if not is_dark else "#FFB74D")
    danger = p.get("danger", "#D03E3E" if not is_dark else "#FF7B6E")
    info = p.get("info", "#457B9D" if not is_dark else "#6FB3FF")

    if is_dark:
        bg_root = (blend_color("#FFFFFF", bg, 0.9), bg)
        bg_sb = (blend_color("#FFFFFF", bg_light, 0.9), bg_light)
        bg_card = (blend_color("#FFFFFF", panel, 0.95), panel)
        bg_card_h = (blend_color("#FFFFFF", p.get("hover_bg", panel), 0.95), p.get("hover_bg", panel))
        bg_in = (blend_color("#FFFFFF", field, 0.95), field)
        bg_pl = (blend_color("#FFFFFF", panel2, 0.9), panel2)
        border = (blend_color("#000000", line, 0.3), line)
        border_l = (blend_color("#000000", line_light, 0.3), line_light)
        text_p = ("#0F172A", text)
        text_s = ("#475569", text_dim)
        text_m = ("#94A3B8", subtle)
        text_d = ("#CBD5E1", done_c)
        acc = (accent, accent_light)
        acc_h = (accent_dark, accent)
        acc_bg = (chip_bg, blend_color("#000000", accent, 0.3))
    else:
        bg_root = (bg, blend_color("#000000", bg, 0.85))
        bg_sb = (bg_light, blend_color("#000000", bg_light, 0.88))
        bg_card = (panel, blend_color("#000000", panel, 0.82))
        bg_card_h = (p.get("hover_bg", "#F5F5F5"), blend_color("#000000", p.get("hover_bg", panel), 0.78))
        bg_in = (field, blend_color("#000000", field, 0.88))
        bg_pl = (panel2, blend_color("#000000", panel2, 0.75))
        border = (line, blend_color("#FFFFFF", line, 0.3))
        border_l = (line_light, blend_color("#FFFFFF", line_light, 0.2))
        text_p = (text, "#F8FAFC")
        text_s = (text_dim, "#94A3B8")
        text_m = (subtle, "#64748B")
        text_d = (done_c, "#475569")
        acc = (accent, accent_light)
        acc_h = (accent_dark, accent)
        acc_bg = (chip_bg, blend_color("#000000", accent, 0.3))

    return {
        "name": name,
        "mode": p.get("mode", "light"),
        "BG_ROOT": bg_root,
        "BG_SIDEBAR": bg_sb,
        "BG_CARD": bg_card,
        "BG_CARD_HOVER": bg_card_h,
        "BG_INPUT": bg_in,
        "BG_PILL": bg_pl,
        "BORDER": border,
        "BORDER_LIGHT": border_l,
        "BORDER_ACCENT": (accent, accent_light),
        "TEXT_PRIMARY": text_p,
        "TEXT_SECONDARY": text_s,
        "TEXT_MUTED": text_m,
        "TEXT_DONE": text_d,
        "ACCENT": acc,
        "ACCENT_HOVER": acc_h,
        "ACCENT_BG": acc_bg,
        "SUCCESS": (good, good),
        "SUCCESS_BG": (blend_color(panel, good, 0.15), blend_color(panel, good, 0.25)),
        "WARNING": (warning, warning),
        "WARNING_BG": (blend_color(panel, warning, 0.15), blend_color(panel, warning, 0.25)),
        "DANGER": (danger, danger),
        "DANGER_BG": (blend_color(panel, danger, 0.15), blend_color(panel, danger, 0.25)),
        "INFO": (info, info),
        "INFO_BG": (blend_color(panel, info, 0.15), blend_color(panel, info, 0.25)),
    }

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

    # 交互圆角与间距
    RADIUS_CARD = 14
    RADIUS_BUTTON = 8
    RADIUS_PILL = 20
    RADIUS_INPUT = 8

    # 当前主题名
    current_theme = "水泥工业"

    # 预设主题配置库
    THEMES_PALETTES = {
        "水泥工业": {
            # 经典原版选定主题：极简灰水泥 + 铁锈橙撞色
            "name": "水泥工业 (极简灰 / 铁锈橙)",
            "mode": "light",
            "BG_ROOT": ("#EDEDED", "#18181B"),
            "BG_SIDEBAR": ("#E1E1E1", "#121214"),
            "BG_CARD": ("#FFFFFF", "#27272A"),
            "BG_CARD_HOVER": ("#F9F9F9", "#323236"),
            "BG_INPUT": ("#FFFFFF", "#1E1E22"),
            "BG_PILL": ("#DFDFDF", "#3F3F46"),
            "BORDER": ("#CCCCCC", "#3F3F46"),
            "BORDER_LIGHT": ("#DFDFDF", "#27272A"),
            "BORDER_ACCENT": ("#EA580C", "#F97316"),
            "TEXT_PRIMARY": ("#212529", "#F4F4F5"),
            "TEXT_SECONDARY": ("#495057", "#A1A1AA"),
            "TEXT_MUTED": ("#6C757D", "#71717A"),
            "TEXT_DONE": ("#A0A8AF", "#52525B"),
            "ACCENT": ("#EA580C", "#F97316"),
            "ACCENT_HOVER": ("#C2410C", "#EA580C"),
            "ACCENT_BG": ("#F5EBE6", "#431407"),
            "SUCCESS": ("#3F855A", "#4ADE80"),
            "SUCCESS_BG": ("#EDF7ED", "#052E16"),
            "WARNING": ("#DE7A22", "#FBBF24"),
            "WARNING_BG": ("#FFF7ED", "#451A03"),
            "DANGER": ("#D03E3E", "#F87171"),
            "DANGER_BG": ("#FEF2F2", "#450A0A"),
            "INFO": ("#457B9D", "#38BDF8"),
            "INFO_BG": ("#F0F7FA", "#082F49"),
        },
        "深紫魅影": {
            # 经典原版默认暗紫夜色
            "name": "深紫魅影 (暗夜紫 / 极光紫)",
            "mode": "dark",
            "BG_ROOT": ("#1E1830", "#0F0B1A"),
            "BG_SIDEBAR": ("#2A2140", "#181325"),
            "BG_CARD": ("#2A2140", "#1E1830"),
            "BG_CARD_HOVER": ("#3A2F5C", "#2A2345"),
            "BG_INPUT": ("#181325", "#1A1428"),
            "BG_PILL": ("#3A2F5C", "#2A2140"),
            "BORDER": ("#5A4C7A", "#453966"),
            "BORDER_LIGHT": ("#453966", "#3A2F5C"),
            "BORDER_ACCENT": ("#9B6EFF", "#B088FF"),
            "TEXT_PRIMARY": ("#F5F3FA", "#F5F3FA"),
            "TEXT_SECONDARY": ("#D4C0FF", "#EFECF7"),
            "TEXT_MUTED": ("#B39FD4", "#B39FD4"),
            "TEXT_DONE": ("#8876A4", "#8876A4"),
            "ACCENT": ("#9B6EFF", "#B088FF"),
            "ACCENT_HOVER": ("#7C4DFF", "#9B6EFF"),
            "ACCENT_BG": ("#3E2F6C", "#3E2F6C"),
            "SUCCESS": ("#7BD88F", "#7BD88F"),
            "SUCCESS_BG": ("#1B3825", "#1B3825"),
            "WARNING": ("#FFB74D", "#FFB74D"),
            "WARNING_BG": ("#3E2B15", "#3E2B15"),
            "DANGER": ("#FF7B6E", "#FF7B6E"),
            "DANGER_BG": ("#3E1B1B", "#3E1B1B"),
            "INFO": ("#6FB3FF", "#6FB3FF"),
            "INFO_BG": ("#1B2E4A", "#1B2E4A"),
        },
        "default": {
            "name": "现代灵动 (Slate / Indigo)",
            "mode": "light",
            "BG_ROOT": ("#F8FAFC", "#0F172A"),
            "BG_SIDEBAR": ("#F1F5F9", "#0B1120"),
            "BG_CARD": ("#FFFFFF", "#1E293B"),
            "BG_CARD_HOVER": ("#F8FAFC", "#273549"),
            "BG_INPUT": ("#F1F5F9", "#0F172A"),
            "BG_PILL": ("#E2E8F0", "#334155"),
            "BORDER": ("#E2E8F0", "#334155"),
            "BORDER_LIGHT": ("#F1F5F9", "#1E293B"),
            "BORDER_ACCENT": ("#6366F1", "#818CF8"),
            "TEXT_PRIMARY": ("#0F172A", "#F8FAFC"),
            "TEXT_SECONDARY": ("#475569", "#94A3B8"),
            "TEXT_MUTED": ("#94A3B8", "#64748B"),
            "TEXT_DONE": ("#CBD5E1", "#475569"),
            "ACCENT": ("#6366F1", "#818CF8"),
            "ACCENT_HOVER": ("#4F46E5", "#6366F1"),
            "ACCENT_BG": ("#EEF2FF", "#1E1B4B"),
            "SUCCESS": ("#10B981", "#34D399"),
            "SUCCESS_BG": ("#ECFDF5", "#064E3B"),
            "WARNING": ("#F59E0B", "#FBBF24"),
            "WARNING_BG": ("#FFFBEB", "#451A03"),
            "DANGER": ("#EF4444", "#F87171"),
            "DANGER_BG": ("#FEF2F2", "#450A0A"),
            "INFO": ("#0EA5E9", "#38BDF8"),
            "INFO_BG": ("#F0F9FF", "#082F49"),
        },
        "A": {
            # 经典原版主题 "A" (Claude 陶土暖砂风)
            "name": "主题 A (Claude 陶土)",
            "mode": "light",
            "BG_ROOT": ("#FAF9F5", "#1B1715"),
            "BG_SIDEBAR": ("#F0EEE6", "#151210"),
            "BG_CARD": ("#FFFFFF", "#231E1B"),
            "BG_CARD_HOVER": ("#F5F2EA", "#2D2623"),
            "BG_INPUT": ("#F0EEE6", "#1B1715"),
            "BG_PILL": ("#F2E8DC", "#352A26"),
            "BORDER": ("#E8E4D9", "#3D3430"),
            "BORDER_LIGHT": ("#F0EEE6", "#28211E"),
            "BORDER_ACCENT": ("#D97757", "#E08B6D"),
            "TEXT_PRIMARY": ("#3D3929", "#F7F5F0"),
            "TEXT_SECONDARY": ("#57544A", "#C2BEB4"),
            "TEXT_MUTED": ("#87867F", "#827E76"),
            "TEXT_DONE": ("#A6A394", "#5E5A54"),
            "ACCENT": ("#D97757", "#E08B6D"),
            "ACCENT_HOVER": ("#B85C3E", "#D97757"),
            "ACCENT_BG": ("#F2E8DC", "#3D241C"),
            "SUCCESS": ("#6E9F6E", "#8AB48A"),
            "SUCCESS_BG": ("#F0F7F0", "#182C18"),
            "WARNING": ("#D9A050", "#E8B56C"),
            "WARNING_BG": ("#FEF9F0", "#33220A"),
            "DANGER": ("#C96442", "#E08A64"),
            "DANGER_BG": ("#FCF0EB", "#35150C"),
            "INFO": ("#7A9BC6", "#96B2D6"),
            "INFO_BG": ("#F0F5FA", "#122538"),
        }
    }

    # 初始默认映射（默认采用用户原本的水泥工业主题）
    BG_ROOT = THEMES_PALETTES["水泥工业"]["BG_ROOT"]
    BG_SIDEBAR = THEMES_PALETTES["水泥工业"]["BG_SIDEBAR"]
    BG_CARD = THEMES_PALETTES["水泥工业"]["BG_CARD"]
    BG_CARD_HOVER = THEMES_PALETTES["水泥工业"]["BG_CARD_HOVER"]
    BG_INPUT = THEMES_PALETTES["水泥工业"]["BG_INPUT"]
    BG_PILL = THEMES_PALETTES["水泥工业"]["BG_PILL"]

    BORDER = THEMES_PALETTES["水泥工业"]["BORDER"]
    BORDER_LIGHT = THEMES_PALETTES["水泥工业"]["BORDER_LIGHT"]
    BORDER_ACCENT = THEMES_PALETTES["水泥工业"]["BORDER_ACCENT"]

    TEXT_PRIMARY = THEMES_PALETTES["水泥工业"]["TEXT_PRIMARY"]
    TEXT_SECONDARY = THEMES_PALETTES["水泥工业"]["TEXT_SECONDARY"]
    TEXT_MUTED = THEMES_PALETTES["水泥工业"]["TEXT_MUTED"]
    TEXT_DONE = THEMES_PALETTES["水泥工业"]["TEXT_DONE"]

    ACCENT = THEMES_PALETTES["水泥工业"]["ACCENT"]
    ACCENT_HOVER = THEMES_PALETTES["水泥工业"]["ACCENT_HOVER"]
    ACCENT_BG = THEMES_PALETTES["水泥工业"]["ACCENT_BG"]

    SUCCESS = THEMES_PALETTES["水泥工业"]["SUCCESS"]
    SUCCESS_BG = THEMES_PALETTES["水泥工业"]["SUCCESS_BG"]

    WARNING = THEMES_PALETTES["水泥工业"]["WARNING"]
    WARNING_BG = THEMES_PALETTES["水泥工业"]["WARNING_BG"]

    DANGER = THEMES_PALETTES["水泥工业"]["DANGER"]
    DANGER_BG = THEMES_PALETTES["水泥工业"]["DANGER_BG"]

    INFO = THEMES_PALETTES["水泥工业"]["INFO"]
    INFO_BG = THEMES_PALETTES["水泥工业"]["INFO_BG"]

    @classmethod
    def set_theme(cls, theme_key):
        """动态切换当前主题，全面适配经典版与 2.0 调色体系"""
        if not theme_key:
            theme_key = "水泥工业"
        if theme_key not in cls.THEMES_PALETTES:
            # 尝试从经典 themes 库自适应转换
            try:
                from ui.themes import THEMES
                if theme_key in THEMES:
                    cls.THEMES_PALETTES[theme_key] = palette_from_classic(theme_key, THEMES[theme_key])
            except Exception:
                pass
        if theme_key not in cls.THEMES_PALETTES:
            for fallback in ["水泥工业", "深紫魅影", "A", "default"]:
                if fallback in cls.THEMES_PALETTES:
                    theme_key = fallback
                    break
        cls.current_theme = theme_key
        p = cls.THEMES_PALETTES.get(theme_key, cls.THEMES_PALETTES["水泥工业"])
        for k, v in p.items():
            if k not in ("name", "mode") and hasattr(cls, k):
                setattr(cls, k, v)
        if "mode" in p:
            try:
                import customtkinter as ctk
                ctk.set_appearance_mode(p["mode"])
            except Exception:
                pass
        return p.get("name", theme_key)

    @classmethod
    def get_card_palette(cls, sec_color):
        """为看板卡片生成专属的高雅轻彩调色板 (解决界面太素的问题)"""
        if not sec_color or not str(sec_color).startswith('#'):
            sec_color = "#6366F1"

        # 浅色底柔和马卡龙淡彩 (12% 浓度)，深色底深邃夜空微晕 (18% 浓度)
        light_bg = blend_color("#FFFFFF", sec_color, 0.12)
        dark_bg = blend_color("#1E293B", sec_color, 0.18)

        # 标题栏底色 (稍微加深 20% / 26%)
        light_header = blend_color("#FFFFFF", sec_color, 0.20)
        dark_header = blend_color("#1E293B", sec_color, 0.26)

        # 边框色
        light_border = blend_color("#E2E8F0", sec_color, 0.40)
        dark_border = blend_color("#334155", sec_color, 0.45)

        # 徽标底色
        light_badge = blend_color("#FFFFFF", sec_color, 0.32)
        dark_badge = blend_color("#1E293B", sec_color, 0.42)

        return {
            "strip": sec_color,
            "bg_card": (light_bg, dark_bg),
            "bg_header": (light_header, dark_header),
            "border": (light_border, dark_border),
            "badge_bg": (light_badge, dark_badge),
            "accent": sec_color,
        }
