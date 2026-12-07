# -*- coding: utf-8 -*-
"""增强版主题：更现代的配色、毛玻璃效果、微光动画、深度阴影系统。"""
import os

try:
    from PIL import Image, ImageTk, ImageFilter, ImageEnhance
except ImportError:
    Image = ImageTk = ImageFilter = ImageEnhance = None
HAS_PIL = Image is not None

FONT = "Microsoft YaHei UI"
WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# ── 增强版深色主题配色 ──
# 背景层次（更深的对比）
BG      = "#0F0B1A"   # 主背景（更深）
BG_LIGHT = "#181325"  # 次级背景
PANEL   = "#1E1830"   # 卡片背景（提升）
PANEL2  = "#2A2140"   # 面板/按钮（更亮）
FIELD   = "#1A1428"   # 输入框
LINE    = "#453966"   # 边框
LINE_LIGHT = "#5A4C7A"  # 亮边框

# 文字系统
TEXT    = "#F5F3FA"   # 主文字（更亮）
TEXT_DIM = "#EFECF7"  # 次级文字
SUBTLE  = "#B39FD4"   # 辅助文字（提升）
DONE_C  = "#8876A4"   # 完成文字
PLACEHOLDER = "#6B5A8A"  # 占位符

# 功能色
GOOD    = "#7BD88F"   # 成功/完成
GOOD_LIGHT = "#92E5A3"  # 成功高亮
DANGER  = "#FF7B6E"   # 危险/删除
DANGER_LIGHT = "#FF9E94"  # 危险高亮
WARNING = "#FFB74D"   # 警告
INFO    = "#6FB3FF"   # 信息

# 强调色系统（更鲜艳的紫色）
ACCENT  = "#9B6EFF"   # 主强调色（提升）
ACCENT_LIGHT = "#B088FF"  # 强调高亮
ACCENT_DARK = "#7C4DFF"   # 强调暗色
ACCENT_GLOW = "#C9A8FF"   # 发光效果

# 标签系统
CHIP_BG = "#3E2F6C"   # 标签背景（更鲜明）
CHIP_FG = "#D4C0FF"   # 标签文字

# 悬停和交互
HOVER_BG   = "#2A2345"    # 任务行悬停
BTN_HOVER  = "#3A2F5C"    # 按钮悬停
ACTIVE_BG  = "#3E3560"    # 激活状态

# 特殊状态
WEEKEND_FG = "#FFB74D"    # 周末日期
TODAY_HIGHLIGHT = "#9B6EFF"  # 今日高亮
SELECTED_BG = "#7C4DFF33"  # 选中背景（半透明）

# 渐变色定义（更丰富的渐变）
HEAD_C1, HEAD_C2 = "#4A3780", "#7C5FB0"    # 卡片标题渐变（增强）
HEAD_C3 = "#9B7ECC"  # 第三色（三色渐变）
BAR_C1,  BAR_C2  = "#8B5CF6", "#C9A8FF"    # 顶栏光带（更亮）
FHEAD_C1, FHEAD_C2 = "#5A4398", "#9B6BD8"  # 悬浮窗标题渐变

# 阴影系统
SHADOW_LIGHT = "rgba(0, 0, 0, 0.15)"
SHADOW_MEDIUM = "rgba(0, 0, 0, 0.25)"
SHADOW_HEAVY = "rgba(0, 0, 0, 0.4)"
GLOW_ACCENT = "rgba(155, 110, 255, 0.3)"

# 透明度
ALPHA_MAIN, ALPHA_FLOAT = 0.92, 0.88  # 整窗不透明度（稍微提高）
ALPHA_OVERLAY = 0.85  # 遮罩层

# 主题专属(完整主题切换时会整体覆盖,见 ui/themes.py)
HEAT_COLORS = ["#2A2140", "#3E5A45", "#4F8A55", "#63B866", "#7BD88F"]  # 热力图 5 档
CARD_HEADER_BLEND = 0.0   # 卡片标题条向白混合比例(浅色主题 > 0)
HEADER_TEXT_DARK = False  # 卡片标题文字是否用深暖灰
MODE = "dark"             # "light"/"dark":CTk 外观模式,浅色主题默认字色自动变黑
DIALOG_HEAD_BG = "#4A3780"  # 功能窗口顶部标题条底色(浅色主题为燕麦浅色)

BG_RGB = tuple(int(BG[i:i + 2], 16) for i in (1, 3, 5))

# 分类圆点配色（更现代的色彩）
COLOR_PRESETS = [
    "#FFD166", "#6FB3FF", "#7BDC9E", "#FF9E7D",
    "#B79CFF", "#FF8FB8", "#6FD8D3", "#FFA87A",
    "#A8E6CF", "#FFD6A5", "#FDCAE1", "#C4A6FF"
]

# 预设主题（增强版）
THEME_PRESETS = {
    "深紫魅影": ("#4A3780", "#7C5FB0", "#8B5CF6", "#C9A8FF", "#5A4398", "#9B6BD8"),
    "午夜蓝调": ("#1F3A78", "#3E6FB0", "#4A8BF6", "#93C5FD", "#2A548C", "#4E7BD6"),
    "翡翠森林": ("#1D5A40", "#2E8D6F", "#34D399", "#86EFAC", "#256553", "#3B9E88"),
    "樱花浪漫": ("#6C2B5A", "#AC4E88", "#F472B6", "#F9A8D4", "#7E3567", "#C25EA3"),
    "日落橙光": ("#6C3A1E", "#AC6633", "#F59E0B", "#FCD34D", "#7E4626", "#C2843F"),
    "极光青绿": ("#0E5A62", "#14909C", "#14B8D4", "#67E8F9", "#0F7683", "#19B7C8"),
    "暗夜石墨": ("#2B2B3D", "#4A4A67", "#6B7290", "#B0B6D0", "#33333C", "#565674"),
    "玫瑰金": ("#6A2843", "#A84873", "#E91E63", "#F48FB1", "#7A3553", "#C25E93"),
    # 2026-09-14 功能轮新增:渐变快捷预设(只覆盖 6 个渐变键,完整主题见 ui/themes.py)
    "薄荷奶绿": ("#2E7D6B", "#5FAF97", "#D8EDE3", "#EFF8F2", "#2E7D6B", "#5FAF97"),
    "雾霭青灰": ("#4A5A6A", "#7C8FA3", "#D9E2EA", "#EEF3F7", "#4A5A6A", "#7C8FA3"),
    "暖阳杏色": ("#B0722A", "#D9A05B", "#F3E3CE", "#FBF4E8", "#B0722A", "#D9A05B"),
    "莓果紫红": ("#8A3B5D", "#BC6B8F", "#F0D9E3", "#F9EFF4", "#8A3B5D", "#BC6B8F"),
}
THEME_DEFAULTS = THEME_PRESETS["深紫魅影"]
THEME_KEYS = ("head_c1", "head_c2", "bar_c1", "bar_c2", "fhead_c1", "fhead_c2")

DEFAULT_BG_NAME = "bg_default.jpg"


def apply_font(settings):
    """应用界面字体(settings.font_family)。修改字体后重启全窗口生效。
    Windows 的 @ 前缀字体(@宋体等)是竖排变体,一律剥掉。"""
    global FONT
    family = (settings.get("font_family") or "Microsoft YaHei UI").lstrip("@")
    FONT = family or "Microsoft YaHei UI"
    return FONT


def apply_theme(settings):
    """启动/切换主题时载入完整色板。

    settings.theme_name 选择 ui/themes.py 里的主题(缺省"深紫魅影",
    与旧版观感一致);settings 里手动改过的 6 个渐变键仍优先生效。
    切换主题后新构建的控件立即用新色,顶栏等启动区域重启后完全生效。"""
    from . import themes
    g = globals()
    pal = themes.load(settings.get("theme_name"))
    for key, val in pal.items():
        if key == "heat_colors":
            g["HEAT_COLORS"] = list(val)
        elif key == "card_header_blend":
            g["CARD_HEADER_BLEND"] = float(val)
        elif key == "header_text_dark":
            g["HEADER_TEXT_DARK"] = bool(val)
        elif key == "mode":
            g["MODE"] = "light" if val == "light" else "dark"
        else:
            # SUBTLE 是旧常量名(日历等处仍引用),与 SUB 同步更新
            name = {"SUBTLE": "SUB"}.get(key.upper(), key.upper())
            g[name] = val
            if name == "SUB":
                g["SUBTLE"] = val
    g["BG_RGB"] = tuple(int(BG[i:i + 2], 16) for i in (1, 3, 5))
    for name, default in zip(("HEAD_C1", "HEAD_C2", "BAR_C1", "BAR_C2",
                              "FHEAD_C1", "FHEAD_C2"), THEME_DEFAULTS):
        g[name] = settings.get(name.lower(), default)
    apply_font(settings)


def lerp_hex(c1, c2, f):
    """两个十六进制颜色按比例插值。"""
    a = (int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16))
    b = (int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16))
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
