# -*- coding: utf-8 -*-
"""主题编写框架:一套全色板 = 一个完整主题。

═════════════════════════════════════════════════════════════
【怎么自己做一个主题】三步:
  1. 复制 PALETTE_TEMPLATE(键都有注释),填上你的颜色;
  2. 加进 THEMES:  THEMES["我的主题"] = { ... };
  3. 启动应用 → 🎨 → "完整主题" 里就会出现它。
     选择后记在 settings.theme_name,重启完全生效。

【色板键说明】
  一、背景层次: bg 主背景 / bg_light 次级背景 / panel 卡片 / panel2 按钮面板
      field 输入框 / line 边框 / line_light 亮边框
  二、文字: text 主文字 / text_dim 次级 / subtle 辅助 / done_c 已完成
      placeholder 占位符
  三、功能色: good 成功 / good_light 高亮 / danger 危险 / danger_light
      warning 警告 / info 信息
  四、强调色: accent 主强调 / accent_light 亮 / accent_dark 暗 / accent_glow 光晕
  五、标签与交互: chip_bg / chip_fg / hover_bg / btn_hover / active_bg
  六、特殊: weekend_fg 周末 / today_highlight 今日 / selected_bg 选中(可带alpha)
  七、渐变: head_c1/head_c2 卡片标题渐变, head_c3 三色渐变第三色,
      bar_c1/bar_c2 顶栏光带, fhead_c1/fhead_c2 悬浮窗标题渐变
  八、专属: heat_colors 热力图 5 档色(由"无"到"多"),
      card_header_blend 卡片标题条向白混合比例(0=用原色,浅色主题建议 0.62),
      header_text_dark 卡片标题文字用深色(True)还是黑白自适应(False)

【规则】
  - 颜色一律 #RRGGBB;selected_bg 可用 8 位(带 alpha)
  - 缺键自动用"深紫魅影"的值补齐,所以试验性主题只写想改的键也可以
  - 深色主题推荐 card_header_blend=0;浅色主题推荐 0.62 + header_text_dark=True
═════════════════════════════════════════════════════════════"""

DEFAULT_NAME = "深紫魅影"

# 完整色板模板:复制我,填颜色。
PALETTE_TEMPLATE = {
    # ── 背景层次 ──
    "bg":          "#",   # 主背景(整个窗口)
    "bg_light":    "#",   # 次级背景(侧栏感)
    "panel":       "#",   # 卡片背景
    "panel2":      "#",   # 面板/普通按钮
    "field":       "#",   # 输入框
    "line":        "#",   # 边框
    "line_light":  "#",   # 亮边框
    # ── 文字 ──
    "text":        "#",   # 主文字(浅色主题用近黑,深色主题用近白)
    "text_dim":    "#",   # 次级文字
    "subtle":      "#",   # 辅助文字(说明、图例)
    "done_c":      "#",   # 已完成任务的文字
    "placeholder": "#",   # 输入框占位符
    # ── 功能色 ──
    "good":         "#",  # 成功/完成(勾、进度条)
    "good_light":   "#",
    "danger":       "#",  # 删除/警告红
    "danger_light": "#",
    "warning":      "#",  # 警告黄
    "info":         "#",  # 信息蓝
    # ── 强调色 ──
    "accent":       "#",  # 主强调(今天按钮/添加按钮/下拉箭头)
    "accent_light": "#",  # 强调悬停
    "accent_dark":  "#",
    "accent_glow":  "#",
    # ── 标签与交互 ──
    "chip_bg":    "#",    # 标签背景
    "chip_fg":    "#",    # 标签文字
    "hover_bg":   "#",    # 行悬停
    "btn_hover":  "#",    # 按钮悬停
    "active_bg":  "#",    # 激活状态
    # ── 特殊 ──
    "weekend_fg":      "#",  # 周末日期
    "today_highlight": "#",  # 今日高亮
    "selected_bg":     "#",  # 选中背景(可 8 位带 alpha)
    # ── 渐变(卡片标题/顶栏光带/悬浮窗) ──
    "head_c1":  "#", "head_c2": "#", "head_c3": "#",
    "bar_c1":   "#", "bar_c2": "#",
    "fhead_c1": "#", "fhead_c2": "#",
    # 功能窗口(统计/回收站/日程等)顶部标题条:浅色主题用浅底深字
    "dialog_head_bg": "#",
    # ── 专属 ──
    "mode": "light",  # "light"/"dark":浅色主题把 CTk 外观模式切到 light,
                      # 未显式配色的控件(输入框/复选框等)字色自动变黑
    "heat_colors": ["#", "#", "#", "#", "#"],  # 热力图 5 档:无→少→中→多→很多
    "card_header_blend": 0.0,   # 卡片标题条向白混合比例;浅色主题 0.62,深色 0
    "header_text_dark": False,  # True=标题文字一律深暖灰;False=依背景亮度黑白自适应
}

COLOR_KEYS = [k for k in PALETTE_TEMPLATE if k not in
              ("heat_colors", "card_header_blend", "header_text_dark", "mode")]


# ─────────────────────────── 主题"A"(Claude 陶土,浅色) ───────────────────────────
# 完整展示版:每一键都显式写出,作为自制主题的参考实现。
THEMES = {
    "A": {
        "mode": "light",
        "bg": "#FAF9F5", "bg_light": "#F0EEE6", "panel": "#FFFFFF",
        "panel2": "#F0EEE6", "field": "#FFFFFF", "line": "#E8E4D9",
        "line_light": "#D9D4C5",
        "text": "#3D3929", "text_dim": "#57544A", "subtle": "#87867F",
        "done_c": "#A6A394", "placeholder": "#98958A",
        "good": "#6E9F6E", "good_light": "#8AB48A",
        "danger": "#C96442", "danger_light": "#E08A64",
        "warning": "#D9A050", "info": "#7A9BC6",
        "accent": "#D97757", "accent_light": "#E08B6D",
        "accent_dark": "#B85C3E", "accent_glow": "#F0B9A2",
        "chip_bg": "#F2E8DC", "chip_fg": "#A05A2C",
        "hover_bg": "#F5F2EA", "btn_hover": "#E8E0D0", "active_bg": "#F0E4D6",
        "weekend_fg": "#C08A3E", "today_highlight": "#D97757",
        "selected_bg": "#D9775722",
        "head_c1": "#C96442", "head_c2": "#E0986C", "head_c3": "#EAB894",
        "bar_c1": "#EAD9C9", "bar_c2": "#F5EDE2",
        "fhead_c1": "#C96442", "fhead_c2": "#E0986C",
        "dialog_head_bg": "#F0EEE6",
        "heat_colors": ["#ECE9DF", "#CFE0CB", "#A9CBA3", "#7BB073", "#D97757"],
        "card_header_blend": 0.62,
        "header_text_dark": True,
    },
    # 景色主题:雪后清晨,冷调浅蓝,阳光照在雪上
    "初雪清晨": {
        "mode": "light",
        "bg": "#F2F6F9", "bg_light": "#E8EEF3", "panel": "#FFFFFF",
        "panel2": "#E8EEF3", "field": "#FFFFFF", "line": "#D7E0E8",
        "line_light": "#C3D0DA",
        "text": "#2E3A45", "text_dim": "#48586A", "subtle": "#7C8B99",
        "done_c": "#9FB0BE", "placeholder": "#93A4B2",
        "good": "#5E9C76", "good_light": "#7BB48E",
        "danger": "#C05B54", "danger_light": "#D67B72",
        "warning": "#D9973B", "info": "#5B8DB8",
        "accent": "#4E8FB8", "accent_light": "#6FA8CC",
        "accent_dark": "#3A7298", "accent_glow": "#A8CCE2",
        "chip_bg": "#E2ECF2", "chip_fg": "#3A7298",
        "hover_bg": "#EDF3F7", "btn_hover": "#DDE7EE", "active_bg": "#E4EDF3",
        "weekend_fg": "#C99A4E", "today_highlight": "#4E8FB8",
        "selected_bg": "#4E8FB822",
        "head_c1": "#5B87A8", "head_c2": "#8FB4CE", "head_c3": "#BCD5E4",
        "bar_c1": "#D5E4EE", "bar_c2": "#EDF5F9",
        "fhead_c1": "#5B87A8", "fhead_c2": "#8FB4CE",
        "dialog_head_bg": "#E8EEF3",
        "heat_colors": ["#E9EFF4", "#C9DCE8", "#A3C6DB", "#78ABCC", "#4E8FB8"],
        "card_header_blend": 0.62,
        "header_text_dark": True,
    },
}


def _lerp(c1, c2, f):
    """十六进制颜色插值(c1/c2 形如 #RRGGBB)。"""
    a = (int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16))
    b = (int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16))
    return "#%02X%02X%02X" % tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def _dark_base():
    """深色基底(原"深紫魅影"全套),显式写出作为第二份参考实现。"""
    return {
        "mode": "dark",
        "bg": "#0F0B1A", "bg_light": "#181325", "panel": "#1E1830",
        "panel2": "#2A2140", "field": "#1A1428", "line": "#453966",
        "line_light": "#5A4C7A",
        "text": "#F5F3FA", "text_dim": "#EFECF7", "subtle": "#B39FD4",
        "done_c": "#8876A4", "placeholder": "#6B5A8A",
        "good": "#7BD88F", "good_light": "#92E5A3",
        "danger": "#FF7B6E", "danger_light": "#FF9E94",
        "warning": "#FFB74D", "info": "#6FB3FF",
        "accent": "#9B6EFF", "accent_light": "#B088FF",
        "accent_dark": "#7C4DFF", "accent_glow": "#C9A8FF",
        "chip_bg": "#3E2F6C", "chip_fg": "#D4C0FF",
        "hover_bg": "#2A2345", "btn_hover": "#3A2F5C", "active_bg": "#3E3560",
        "weekend_fg": "#FFB74D", "today_highlight": "#9B6EFF",
        "selected_bg": "#7C4DFF33",
        "head_c1": "#4A3780", "head_c2": "#7C5FB0", "head_c3": "#9B7ECC",
        "bar_c1": "#8B5CF6", "bar_c2": "#C9A8FF",
        "fhead_c1": "#5A4398", "fhead_c2": "#9B6BD8",
        "dialog_head_bg": "#4A3780",
        "heat_colors": ["#2A2140", "#3E5A45", "#4F8A55", "#63B866", "#7BD88F"],
        "card_header_blend": 0.0,
        "header_text_dark": False,
    }


THEMES[DEFAULT_NAME] = _dark_base()


def _variant(head_c1, head_c2, bar_c1, bar_c2, fhead_c1, fhead_c2):
    """由一组渐变色推导深色全色板:强调色系与交互色跟着渐变换相,
    其余沿用深色基底。旧"渐变预设"主题用这种方式入册。"""
    pal = _dark_base()
    pal.update({
        "accent": bar_c1, "accent_light": bar_c2,
        "accent_dark": head_c1, "accent_glow": _lerp(bar_c2, "#FFFFFF", 0.15),
        "head_c1": head_c1, "head_c2": head_c2, "head_c3": _lerp(head_c2, "#FFFFFF", 0.25),
        "bar_c1": bar_c1, "bar_c2": bar_c2,
        "fhead_c1": fhead_c1, "fhead_c2": fhead_c2,
        "dialog_head_bg": head_c1,
        "today_highlight": bar_c1,
        "chip_bg": _lerp(head_c1, "#000000", 0.25), "chip_fg": _lerp(bar_c2, "#FFFFFF", 0.2),
        "selected_bg": _lerp(bar_c1, "#000000", 0.5)[0:7] + "33",
    })
    # 热力五档随主题:从暗(chip_bg)单调渐亮到主题强调色(bar_c1)
    pal["heat_colors"] = [
        pal["chip_bg"],
        _lerp(pal["chip_bg"], bar_c1, 0.35),
        _lerp(pal["chip_bg"], bar_c1, 0.65),
        _lerp(pal["chip_bg"], bar_c1, 0.85),
        bar_c1,
    ]
    return pal


THEMES["午夜蓝调"] = _variant("#1F3A78", "#3E6FB0", "#4A8BF6", "#93C5FD", "#2A548C", "#4E7BD6")
THEMES["翡翠森林"] = _variant("#1D5A40", "#2E8D6F", "#34D399", "#86EFAC", "#256553", "#3B9E88")
THEMES["樱花浪漫"] = _variant("#6C2B5A", "#AC4E88", "#F472B6", "#F9A8D4", "#7E3567", "#C25EA3")
THEMES["日落橙光"] = _variant("#6C3A1E", "#AC6633", "#F59E0B", "#FCD34D", "#7E4626", "#C2843F")
THEMES["极光青绿"] = _variant("#0E5A62", "#14909C", "#14B8D4", "#67E8F9", "#0F7683", "#19B7C8")
THEMES["暗夜石墨"] = _variant("#2B2B3D", "#4A4A67", "#6B7290", "#B0B6D0", "#33333C", "#565674")
THEMES["玫瑰金"] = _variant("#6A2843", "#A84873", "#E91E63", "#F48FB1", "#7A3553", "#C25E93")

# 二次元·景色主题:黄昏的铁道口,天空烧成暖橙(深色暖调)
THEMES["黄昏铁道"] = {
    "mode": "dark",
    "bg": "#201410", "bg_light": "#2A1B14", "panel": "#2A1B14",
    "panel2": "#3A2519", "field": "#241610", "line": "#5A3A28",
    "line_light": "#75503A",
    "text": "#F7EFE6", "text_dim": "#F0E4D6", "subtle": "#C9A188",
    "done_c": "#9A8068", "placeholder": "#7A5F4C",
    "good": "#7BC47F", "good_light": "#96D49A",
    "danger": "#E8705F", "danger_light": "#F08E80",
    "warning": "#E8A54D", "info": "#6FA8C9",
    "accent": "#F08C4A", "accent_light": "#F7A76B",
    "accent_dark": "#C96A32", "accent_glow": "#F8C896",
    "chip_bg": "#4A2E1E", "chip_fg": "#F5C9A0",
    "hover_bg": "#312016", "btn_hover": "#4A2F1E", "active_bg": "#553522",
    "weekend_fg": "#F0B45E", "today_highlight": "#F08C4A",
    "selected_bg": "#F08C4A33",
    "head_c1": "#B85C2E", "head_c2": "#E89058", "head_c3": "#F2B880",
    "bar_c1": "#D97742", "bar_c2": "#F2AE74",
    "fhead_c1": "#A85028", "fhead_c2": "#E09055",
    "dialog_head_bg": "#B85C2E",
    "heat_colors": ["#3A2519", "#5A4030", "#8A6A48", "#BC9858", "#F2B860"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}


def register(name, palette):
    """注册自制主题:缺键自动用默认主题补齐。"""
    base = THEMES[DEFAULT_NAME]
    full = dict(base)
    full.update(palette)
    THEMES[name] = full
    return full


def load(name):
    """按名字取完整色板(拷贝);名字无效时回退默认主题。"""
    base = THEMES.get(name) or THEMES[DEFAULT_NAME]
    out = dict(THEMES[DEFAULT_NAME])
    out.update(base)
    return out


def validate(palette):
    """返回色板的问题列表(空列表 = 合法),供自制主题自检。"""
    problems = []
    for k in COLOR_KEYS:
        v = palette.get(k)
        if not v:
            problems.append(f"缺少颜色键 {k}")
        elif not str(v).startswith("#"):
            problems.append(f"{k} 不是 # 开头的颜色: {v}")
    hc = palette.get("heat_colors")
    if not hc or len(hc) != 5:
        problems.append("heat_colors 必须是 5 个颜色")
    return problems

# 二次元·景色主题:夏夜湖边露营,深藏青夜空配灯火暖黄(深色)
THEMES["星空露营"] = {
    "mode": "dark",
    "bg": "#0D1420", "bg_light": "#111B2A", "panel": "#131F30",
    "panel2": "#1B2A40", "field": "#0F1926", "line": "#2C3E58",
    "line_light": "#3D5473",
    "text": "#EDF2F9", "text_dim": "#E2EAF4", "subtle": "#8FA3C0",
    "done_c": "#6E82A3", "placeholder": "#5A6E8C",
    "good": "#5FBF8A", "good_light": "#7BD0A0",
    "danger": "#E06A5E", "danger_light": "#E9867C",
    "warning": "#E8B54D", "info": "#5E9BD6",
    "accent": "#E8B54D", "accent_light": "#F0C56E",
    "accent_dark": "#C2953A", "accent_glow": "#F6DCA0",
    "chip_bg": "#22334D", "chip_fg": "#F0C56E",
    "hover_bg": "#182638", "btn_hover": "#223450", "active_bg": "#28395A",
    "weekend_fg": "#E8C46E", "today_highlight": "#E8B54D",
    "selected_bg": "#E8B54D33",
    "head_c1": "#1C2E4E", "head_c2": "#3D5C96", "head_c3": "#6B84B8",
    "bar_c1": "#3D5C96", "bar_c2": "#7E97C4",
    "fhead_c1": "#1C2E4E", "fhead_c2": "#31538A",
    "dialog_head_bg": "#1C2E4E",
    "heat_colors": ["#1B2A40", "#2E405E", "#4A5E7E", "#8A7C4E", "#E8B54D"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 景色主题:海滨晴日,浅青沙底配海水青(浅色)
THEMES["青空海岸"] = {
    "mode": "light",
    "bg": "#F3F8F7", "bg_light": "#E8F1EF", "panel": "#FFFFFF",
    "panel2": "#E8F1EF", "field": "#FFFFFF", "line": "#D3E2DE",
    "line_light": "#BFD4CE",
    "text": "#263D3A", "text_dim": "#3E5651", "subtle": "#74908A",
    "done_c": "#9BB3AD", "placeholder": "#88A09A",
    "good": "#3E9C6E", "good_light": "#63B58A",
    "danger": "#C75B50", "danger_light": "#D97E72",
    "warning": "#D99A3B", "info": "#4E93C4",
    "accent": "#2FA3A0", "accent_light": "#55B8B5",
    "accent_dark": "#23827F", "accent_glow": "#9AD6D3",
    "chip_bg": "#EAF2EC", "chip_fg": "#23827F",
    "hover_bg": "#EEF5F3", "btn_hover": "#DFEBE8", "active_bg": "#E6F0ED",
    "weekend_fg": "#C99A4E", "today_highlight": "#2FA3A0",
    "selected_bg": "#2FA3A022",
    "head_c1": "#2FA3A0", "head_c2": "#6FC4BE", "head_c3": "#A8DCD6",
    "bar_c1": "#D7EBE7", "bar_c2": "#EFF7F4",
    "fhead_c1": "#2FA3A0", "fhead_c2": "#55B8B5",
    "dialog_head_bg": "#E8F1EF",
    "heat_colors": ["#E8F1EF", "#C4E0DC", "#93CBC4", "#5CB3AA", "#2FA3A0"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 二次元主题:夜樱满开,深紫红夜色配樱粉花瓣(深色)
THEMES["夜樱飞舞"] = {
    "mode": "dark",
    "bg": "#1D1018", "bg_light": "#241520", "panel": "#291826",
    "panel2": "#38212F", "field": "#22131C", "line": "#54304A",
    "line_light": "#6B4160",
    "text": "#FAF0F5", "text_dim": "#F5E4EE", "subtle": "#C79BB4",
    "done_c": "#94708A", "placeholder": "#7A5A70",
    "good": "#6EC48E", "good_light": "#8AD6A4",
    "danger": "#E86078", "danger_light": "#F08296",
    "warning": "#E8A54D", "info": "#8FA8E0",
    "accent": "#F27BA5", "accent_light": "#F79CBB",
    "accent_dark": "#C95580", "accent_glow": "#F9C2D6",
    "chip_bg": "#4A2538", "chip_fg": "#F9C2D6",
    "hover_bg": "#33202C", "btn_hover": "#472C3B", "active_bg": "#523445",
    "weekend_fg": "#F0A8C0", "today_highlight": "#F27BA5",
    "selected_bg": "#F27BA533",
    "head_c1": "#8A3A5E", "head_c2": "#C96A94", "head_c3": "#E39AB8",
    "bar_c1": "#B85580", "bar_c2": "#E39AB8",
    "fhead_c1": "#7A3050", "fhead_c2": "#C96A94",
    "dialog_head_bg": "#8A3A5E",
    "heat_colors": ["#38212F", "#54304A", "#7E4668", "#B0608E", "#F27BA5"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 景色主题:初秋稻田,浅暖黄绿配稻穗金(浅色)
THEMES["稻香九月"] = {
    "mode": "light",
    "bg": "#F8F7EE", "bg_light": "#EFF0E2", "panel": "#FFFFFF",
    "panel2": "#EFF0E2", "field": "#FFFFFF", "line": "#DEDFCC",
    "line_light": "#CDD0B8",
    "text": "#3A3A2C", "text_dim": "#52523E", "subtle": "#8A8A74",
    "done_c": "#A8A88F", "placeholder": "#9B9B83",
    "good": "#6B9A52", "good_light": "#8AB56E",
    "danger": "#C25B45", "danger_light": "#D67E69",
    "warning": "#D9962E", "info": "#5E93A8",
    "accent": "#8FA33C", "accent_light": "#A3B558",
    "accent_dark": "#71822E", "accent_glow": "#C9D48F",
    "chip_bg": "#F0F0DC", "chip_fg": "#6D7D26",
    "hover_bg": "#F4F4E8", "btn_hover": "#E9EAD6", "active_bg": "#F0F1DC",
    "weekend_fg": "#C08A3E", "today_highlight": "#8FA33C",
    "selected_bg": "#8FA33C22",
    "head_c1": "#8FA33C", "head_c2": "#C2C873", "head_c3": "#DEE29B",
    "bar_c1": "#E6E7C8", "bar_c2": "#F4F5E4",
    "fhead_c1": "#8FA33C", "fhead_c2": "#A3B558",
    "dialog_head_bg": "#EFF0E2",
    "heat_colors": ["#F0F0DE", "#DDE3B4", "#C0CC85", "#9BAE55", "#8FA33C"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 景色主题:晨雾竹林,浅灰绿配竹青(浅色)
THEMES["雾中竹林"] = {
    "mode": "light",
    "bg": "#F1F5F1", "bg_light": "#E6EEE6", "panel": "#FFFFFF",
    "panel2": "#E6EEE6", "field": "#FFFFFF", "line": "#D5E0D5",
    "line_light": "#C2D2C2",
    "text": "#2C3A2E", "text_dim": "#465847", "subtle": "#7C8F7D",
    "done_c": "#A3B3A4", "placeholder": "#93A595",
    "good": "#4E9C63", "good_light": "#70B57F",
    "danger": "#C05B50", "danger_light": "#D67E72",
    "warning": "#D9A03B", "info": "#5E93B0",
    "accent": "#5F8F6E", "accent_light": "#7BAB88",
    "accent_dark": "#4A7356", "accent_glow": "#B0D0B6",
    "chip_bg": "#E9F1E9", "chip_fg": "#4A7356",
    "hover_bg": "#EDF3ED", "btn_hover": "#E1EBE1", "active_bg": "#E8F0E8",
    "weekend_fg": "#C08A3E", "today_highlight": "#5F8F6E",
    "selected_bg": "#5F8F6E22",
    "head_c1": "#5F8F6E", "head_c2": "#93B697", "head_c3": "#BFD6C2",
    "bar_c1": "#DAE7DA", "bar_c2": "#F0F6F0",
    "fhead_c1": "#5F8F6E", "fhead_c2": "#7BAB88",
    "dialog_head_bg": "#E6EEE6",
    "heat_colors": ["#EBF2EB", "#D0E2D0", "#A9CCAC", "#7FB187", "#5F8F6E"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 二次元主题:夏日祭之夜,深靛夜空配灯笼红橙(深色)
THEMES["夏日祭之夜"] = {
    "mode": "dark",
    "bg": "#14121F", "bg_light": "#1B1830", "panel": "#1B1830",
    "panel2": "#252145", "field": "#171426", "line": "#3E3658",
    "line_light": "#524876",
    "text": "#F3F0F8", "text_dim": "#EAE6F2", "subtle": "#A79FC9",
    "done_c": "#7E76A0", "placeholder": "#665E86",
    "good": "#5FBF8A", "good_light": "#7BD0A0",
    "danger": "#D95555", "danger_light": "#E57676",
    "warning": "#E8B54D", "info": "#6F9BD6",
    "accent": "#E86A4A", "accent_light": "#F0855F",
    "accent_dark": "#C2533A", "accent_glow": "#F6A88C",
    "chip_bg": "#3A2A52", "chip_fg": "#F5A98C",
    "hover_bg": "#1C1930", "btn_hover": "#2C2748", "active_bg": "#332D55",
    "weekend_fg": "#F0C46E", "today_highlight": "#E86A4A",
    "selected_bg": "#E86A4A33",
    "head_c1": "#3E2A5E", "head_c2": "#7C4A72", "head_c3": "#A86888",
    "bar_c1": "#5C3E62", "bar_c2": "#8A5A78",
    "fhead_c1": "#3E2A5E", "fhead_c2": "#6E4266",
    "dialog_head_bg": "#3E2A5E",
    "heat_colors": ["#252145", "#3A3058", "#5C4468", "#A85850", "#E86A4A"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 景色主题:北疆极光夜,深墨绿黑配极光青(深色)
THEMES["极夜极光"] = {
    "mode": "dark",
    "bg": "#0A1210", "bg_light": "#0F1A16", "panel": "#0F1A16",
    "panel2": "#16241E", "field": "#0C1713", "line": "#234036",
    "line_light": "#2F5548",
    "text": "#EAF7F0", "text_dim": "#DDF0E8", "subtle": "#8FB8A8",
    "done_c": "#5F8A7C", "placeholder": "#4E7166",
    "good": "#4EC998", "good_light": "#6BD9AE",
    "danger": "#E06A5E", "danger_light": "#E9867C",
    "warning": "#E0B54D", "info": "#5EA8D6",
    "accent": "#3EE6C1", "accent_light": "#6FECD2",
    "accent_dark": "#2BB598", "accent_glow": "#A8F0DE",
    "chip_bg": "#16352C", "chip_fg": "#6FECD2",
    "hover_bg": "#122019", "btn_hover": "#1A2E26", "active_bg": "#20382E",
    "weekend_fg": "#E8C46E", "today_highlight": "#3EE6C1",
    "selected_bg": "#3EE6C122",
    "head_c1": "#14332A", "head_c2": "#2E6E5A", "head_c3": "#5A9E88",
    "bar_c1": "#2E6E5A", "bar_c2": "#55A88C",
    "fhead_c1": "#14332A", "fhead_c2": "#2E6E5A",
    "dialog_head_bg": "#14332A",
    "heat_colors": ["#16241E", "#1E3E32", "#2E5E4E", "#3E8E74", "#3EE6C1"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 景色主题:晨光柑橘园,浅暖橙黄(浅色)
THEMES["柑橘清晨"] = {
    "mode": "light",
    "bg": "#FFF8EC", "bg_light": "#F7EEDC", "panel": "#FFFFFF",
    "panel2": "#F7EEDC", "field": "#FFFFFF", "line": "#EBDCC2",
    "line_light": "#DCCBA8",
    "text": "#43371F", "text_dim": "#5C4D30", "subtle": "#93805E",
    "done_c": "#B3A482", "placeholder": "#A5946F",
    "good": "#7BA84E", "good_light": "#97BC6C",
    "danger": "#C75B45", "danger_light": "#D97E69",
    "warning": "#E0932E", "info": "#5E9BC0",
    "accent": "#E8933C", "accent_light": "#F0A85E",
    "accent_dark": "#C07527", "accent_glow": "#F6CE9A",
    "chip_bg": "#F7E9D2", "chip_fg": "#A8641E",
    "hover_bg": "#FBF3E3", "btn_hover": "#F2E7D0", "active_bg": "#F7EDD8",
    "weekend_fg": "#C9962E", "today_highlight": "#E8933C",
    "selected_bg": "#E8933C22",
    "head_c1": "#D9822B", "head_c2": "#F0B05E", "head_c3": "#F6CE9A",
    "bar_c1": "#F2E2C4", "bar_c2": "#FAF3E4",
    "fhead_c1": "#D9822B", "fhead_c2": "#F0A85E",
    "dialog_head_bg": "#F7EEDC",
    "heat_colors": ["#F7EFDC", "#F2E0B8", "#ECCB84", "#E8AC56", "#E8933C"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 二次元主题:蓝铃花田,浅紫蓝(浅色)
THEMES["蓝铃花海"] = {
    "mode": "light",
    "bg": "#F2F2FA", "bg_light": "#E9E9F5", "panel": "#FFFFFF",
    "panel2": "#E9E9F5", "field": "#FFFFFF", "line": "#D8D8EC",
    "line_light": "#C5C5E2",
    "text": "#2E2E45", "text_dim": "#45455F", "subtle": "#8282A3",
    "done_c": "#A5A5C0", "placeholder": "#9494B2",
    "good": "#5E9C76", "good_light": "#7FB48E",
    "danger": "#C05B6A", "danger_light": "#D67E8A",
    "warning": "#D99A3B", "info": "#5E8FC4",
    "accent": "#7A7FD0", "accent_light": "#999DDC",
    "accent_dark": "#5F64B0", "accent_glow": "#BFC2EA",
    "chip_bg": "#EBEBF6", "chip_fg": "#5F64B0",
    "hover_bg": "#F0F0F8", "btn_hover": "#E4E4F2", "active_bg": "#EAEAF6",
    "weekend_fg": "#C99A5E", "today_highlight": "#7A7FD0",
    "selected_bg": "#7A7FD022",
    "head_c1": "#7A7FD0", "head_c2": "#A3A6E0", "head_c3": "#C8CAEE",
    "bar_c1": "#E0E1F2", "bar_c2": "#F1F1F9",
    "fhead_c1": "#7A7FD0", "fhead_c2": "#999DDC",
    "dialog_head_bg": "#E9E9F5",
    "heat_colors": ["#EDEDF7", "#D2D3EC", "#B0B2DE", "#8F92CC", "#7A7FD0"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 二次元主题:火山晚霞熔岩,深炭红(深色)
THEMES["熔岩黄昏"] = {
    "mode": "dark",
    "bg": "#1C1210", "bg_light": "#241714", "panel": "#2A1A15",
    "panel2": "#3A241C", "field": "#201410", "line": "#56322A",
    "line_light": "#6E4036",
    "text": "#F8EFEA", "text_dim": "#F2E4DD", "subtle": "#C99586",
    "done_c": "#97786C", "placeholder": "#7D6055",
    "good": "#7BC47F", "good_light": "#96D49A",
    "danger": "#E05540", "danger_light": "#E87664",
    "warning": "#E8A54D", "info": "#6FA8C9",
    "accent": "#F0603C", "accent_light": "#F47E5E",
    "accent_dark": "#C84A2E", "accent_glow": "#F6A48C",
    "chip_bg": "#47261E", "chip_fg": "#F6A48C",
    "hover_bg": "#2E1D17", "btn_hover": "#402820", "active_bg": "#4A2E24",
    "weekend_fg": "#F0B45E", "today_highlight": "#F0603C",
    "selected_bg": "#F0603C33",
    "head_c1": "#A03A22", "head_c2": "#D4683E", "head_c3": "#E89468",
    "bar_c1": "#C44E30", "bar_c2": "#E8825C",
    "fhead_c1": "#90301C", "fhead_c2": "#CC603A",
    "dialog_head_bg": "#A03A22",
    "heat_colors": ["#2A1A15", "#46261C", "#6E3426", "#A44C30", "#F0603C"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# ═══ 应用图标同源主题(蓝黄棒球帽可爱便签,09-16 用户定制) ═══

# 景色·星光便签:奶黄便签底配星星金(浅色)
THEMES["星光便签"] = {
    "mode": "light",
    "bg": "#FFF9E8", "bg_light": "#FDF3CE", "panel": "#FFFFFF",
    "panel2": "#FDF3CE", "field": "#FFFFFF", "line": "#F0E4B4",
    "line_light": "#E2D194",
    "text": "#4A3D1A", "text_dim": "#665932", "subtle": "#A5986A",
    "done_c": "#C6B98C", "placeholder": "#B0A478",
    "good": "#5E9C5E", "good_light": "#7CB47C",
    "danger": "#C9604A", "danger_light": "#DE8068",
    "warning": "#DA9A2B", "info": "#6F96C4",
    "accent": "#E3B02B", "accent_light": "#EFC14A",
    "accent_dark": "#B8881D", "accent_glow": "#F5DA8C",
    "chip_bg": "#FAEFC2", "chip_fg": "#96781C",
    "hover_bg": "#FBF5DC", "btn_hover": "#F3E7B8", "active_bg": "#F6E9AE",
    "weekend_fg": "#C79A33", "today_highlight": "#E3B02B",
    "selected_bg": "#E3B02B2E",
    "head_c1": "#D9A32B", "head_c2": "#EAC25A", "head_c3": "#F4D98E",
    "bar_c1": "#F2E5B8", "bar_c2": "#FAF3DC",
    "fhead_c1": "#D9A32B", "fhead_c2": "#EAC25A",
    "dialog_head_bg": "#FDF3CE",
    "heat_colors": ["#F6EFD2", "#EDE1A8", "#E0CC74", "#D2B645", "#C9A227"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 景色·晴空棒球:棒球帽的天蓝,晴空底色(浅色)
THEMES["晴空棒球"] = {
    "mode": "light",
    "bg": "#F0F7FD", "bg_light": "#E2EEF8", "panel": "#FFFFFF",
    "panel2": "#E2EEF8", "field": "#FFFFFF", "line": "#CCE0F0",
    "line_light": "#B4D0E6",
    "text": "#1E3A57", "text_dim": "#35516E", "subtle": "#7E97AE",
    "done_c": "#A3BCCC", "placeholder": "#96AEBF",
    "good": "#4E9C6E", "good_light": "#6CB488",
    "danger": "#C75B50", "danger_light": "#DB7C70",
    "warning": "#D9962E", "info": "#3D85C6",
    "accent": "#3E86C0", "accent_light": "#5E9DD2",
    "accent_dark": "#2C6696", "accent_glow": "#A5CBE8",
    "chip_bg": "#DAEAF7", "chip_fg": "#275E8C",
    "hover_bg": "#E9F3FB", "btn_hover": "#D6E7F5", "active_bg": "#C8DEF2",
    "weekend_fg": "#C98A45", "today_highlight": "#3E86C0",
    "selected_bg": "#3E86C02E",
    "head_c1": "#2C699E", "head_c2": "#5B9BD5", "head_c3": "#8FBCE2",
    "bar_c1": "#C8DFF2", "bar_c2": "#E4F1FB",
    "fhead_c1": "#2C699E", "fhead_c2": "#4A87BC",
    "dialog_head_bg": "#E2EEF8",
    "heat_colors": ["#E3EFF7", "#C4DDF0", "#9CC2E2", "#6AA3D2", "#3E86C0"],
    "card_header_blend": 0.62,
    "header_text_dark": True,
}

# 二次元·星夜棒球:牛仔蓝的夜,帽蓝与星星金(深色)
THEMES["星夜棒球"] = {
    "mode": "dark",
    "bg": "#101B2C", "bg_light": "#14243A", "panel": "#16243C",
    "panel2": "#203354", "field": "#122032", "line": "#2E4668",
    "line_light": "#3F5A85",
    "text": "#EFF4FB", "text_dim": "#E2EAF4", "subtle": "#8FA5C2",
    "done_c": "#6E83A6", "placeholder": "#5B7090",
    "good": "#5FBF8A", "good_light": "#7BD0A0",
    "danger": "#E06A5E", "danger_light": "#E9867C",
    "warning": "#F2C94C", "info": "#5E9BD6",
    "accent": "#5B9BD5", "accent_light": "#7AB3E2",
    "accent_dark": "#3F77AC", "accent_glow": "#A9CDEF",
    "chip_bg": "#24385A", "chip_fg": "#A9CDEF",
    "hover_bg": "#1B2C46", "btn_hover": "#243756", "active_bg": "#2C4266",
    "weekend_fg": "#F0C86E", "today_highlight": "#5B9BD5",
    "selected_bg": "#5B9BD533",
    "head_c1": "#1A3050", "head_c2": "#3A6EA8", "head_c3": "#6B98CC",
    "bar_c1": "#3A6EA8", "bar_c2": "#7BA6D4",
    "fhead_c1": "#1A3050", "fhead_c2": "#2E5688",
    "dialog_head_bg": "#1A3050",
    "heat_colors": ["#1C2C44", "#28425E", "#35587A", "#45719C", "#5B9BD5"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# ═══════════════════════════════════════════════════════════
# 以下 6 款新主题由 AI 设计,覆盖 6 种全新美学风格
# ═══════════════════════════════════════════════════════════

# 🌊 深海水母:透明水蓝 + 荧光青, bioluminescence 灵感(亮色)
THEMES["深海水母"] = {
    "mode": "light",
    "bg": "#F0F5F9", "bg_light": "#E3ECF3", "panel": "#FFFFFF",
    "panel2": "#E8F0F7", "field": "#FFFFFF", "line": "#CFDFEC",
    "line_light": "#BDD3E4",
    "text": "#1A2B3C", "text_dim": "#3B5268", "subtle": "#6C879F",
    "done_c": "#9CB5C9", "placeholder": "#8FA9BE",
    "good": "#2BA896", "good_light": "#46C4B1",
    "danger": "#D95368", "danger_light": "#E97587",
    "warning": "#E89A3C", "info": "#2D88D8",
    "accent": "#008CD6", "accent_light": "#36ABEB",
    "accent_dark": "#006FA8", "accent_glow": "#9EE0FF",
    "chip_bg": "#E1F2FC", "chip_fg": "#0076B3",
    "hover_bg": "#EAF2F8", "btn_hover": "#D8E8F5", "active_bg": "#CDE0F0",
    "weekend_fg": "#E87A5D", "today_highlight": "#0099EA",
    "selected_bg": "#008CD626",
    "head_c1": "#0F4C81", "head_c2": "#2878B5", "head_c3": "#5CB3CC",
    "bar_c1": "#2878B5", "bar_c2": "#72C6DE",
    "fhead_c1": "#185A9D", "fhead_c2": "#43CEA2",
    "dialog_head_bg": "#E7EFF6",
    "heat_colors": ["#E8F2F8", "#BAE0F5", "#68BBEA", "#2692D6", "#006FA8"],
    "card_header_blend": 0.55,
    "header_text_dark": False,
}

# 🪨 水泥工业:极简灰水泥 + 铁锈橙撞色, 冷峻工装感(亮色)
THEMES["水泥工业"] = {
    "mode": "light",
    "bg": "#EDEDED", "bg_light": "#E1E1E1", "panel": "#F9F9F9",
    "panel2": "#DFDFDF", "field": "#FFFFFF", "line": "#CCCCCC",
    "line_light": "#B5B5B5",
    "text": "#212529", "text_dim": "#495057", "subtle": "#6C757D",
    "done_c": "#A0A8AF", "placeholder": "#9AA0A6",
    "good": "#3F855A", "good_light": "#58A375",
    "danger": "#D03E3E", "danger_light": "#E55C5C",
    "warning": "#DE7A22", "info": "#457B9D",
    "accent": "#EA580C", "accent_light": "#F97316",
    "accent_dark": "#C2410C", "accent_glow": "#FED7AA",
    "chip_bg": "#F5EBE6", "chip_fg": "#C2410C",
    "hover_bg": "#E5E5E5", "btn_hover": "#D5D5D5", "active_bg": "#C8C8C8",
    "weekend_fg": "#D9534F", "today_highlight": "#EA580C",
    "selected_bg": "#EA580C25",
    "head_c1": "#2B303A", "head_c2": "#3B4252", "head_c3": "#4C566A",
    "bar_c1": "#3B4252", "bar_c2": "#EA580C",
    "fhead_c1": "#2B303A", "fhead_c2": "#4C566A",
    "dialog_head_bg": "#E0E0E0",
    "heat_colors": ["#E5E5E5", "#CBD5E1", "#94A3B8", "#64748B", "#EA580C"],
    "card_header_blend": 0.5,
    "header_text_dark": False,
}

# 🍵 抹茶奶冻:日式甜品配色, 柔和抹茶绿 + 奶油白(亮色)
THEMES["抹茶奶冻"] = {
    "mode": "light",
    "bg": "#F4F7F2", "bg_light": "#E9EFE6", "panel": "#FCFDFB",
    "panel2": "#E4EDE0", "field": "#FFFFFF", "line": "#D4E2CD",
    "line_light": "#BDD3B3",
    "text": "#263523", "text_dim": "#43563F", "subtle": "#6E856A",
    "done_c": "#9FB59B", "placeholder": "#8FA38B",
    "good": "#489C57", "good_light": "#67B875",
    "danger": "#D45D5D", "danger_light": "#E67777",
    "warning": "#D49339", "info": "#478BA8",
    "accent": "#4D7C40", "accent_light": "#669E55",
    "accent_dark": "#36592C", "accent_glow": "#BDE0B4",
    "chip_bg": "#E5EFE0", "chip_fg": "#38612E",
    "hover_bg": "#ECF3E8", "btn_hover": "#DEEBD7", "active_bg": "#D1E2C8",
    "weekend_fg": "#BF4E4E", "today_highlight": "#4D7C40",
    "selected_bg": "#4D7C4026",
    "head_c1": "#3A5932", "head_c2": "#557F4B", "head_c3": "#7CA870",
    "bar_c1": "#4D7C40", "bar_c2": "#86B579",
    "fhead_c1": "#3A5932", "fhead_c2": "#669E55",
    "dialog_head_bg": "#E7EFE3",
    "heat_colors": ["#EAF2E7", "#CBE3C4", "#97C98C", "#5C9950", "#38682F"],
    "card_header_blend": 0.6,
    "header_text_dark": True,
}

# 🌑 赛博霓虹:赛博朋克, 极黑 + 霓虹粉/青双色(深色)
THEMES["赛博霓虹"] = {
    "mode": "dark",
    "bg": "#0B0C10", "bg_light": "#14161D", "panel": "#191D26",
    "panel2": "#212733", "field": "#12141A", "line": "#2F3847",
    "line_light": "#45536B",
    "text": "#E8F0FE", "text_dim": "#A4B3CA", "subtle": "#697B94",
    "done_c": "#4C5B70", "placeholder": "#5A687D",
    "good": "#00FF9D", "good_light": "#47FFB8",
    "danger": "#FF0055", "danger_light": "#FF4D88",
    "warning": "#FFE600", "info": "#00E5FF",
    "accent": "#FF007F", "accent_light": "#FF459F",
    "accent_dark": "#C70062", "accent_glow": "#FF80C0",
    "chip_bg": "#331224", "chip_fg": "#FF66B2",
    "hover_bg": "#222836", "btn_hover": "#2B3345", "active_bg": "#374158",
    "weekend_fg": "#FF5588", "today_highlight": "#00E5FF",
    "selected_bg": "#FF007F35",
    "head_c1": "#1F0A2E", "head_c2": "#4A0E4E", "head_c3": "#00B4D8",
    "bar_c1": "#7B1FA2", "bar_c2": "#00E5FF",
    "fhead_c1": "#1F0A2E", "fhead_c2": "#00B4D8",
    "dialog_head_bg": "#14161D",
    "heat_colors": ["#1A1D26", "#0E4A59", "#00838F", "#00B4D8", "#00FF9D"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 🏔️ 冰川灰烬:冰与火碰撞, 冷灰底 + 熔岩橙点缀(深色)
THEMES["冰川灰烬"] = {
    "mode": "dark",
    "bg": "#121519", "bg_light": "#191E24", "panel": "#20262E",
    "panel2": "#28303A", "field": "#161A20", "line": "#36414E",
    "line_light": "#4B5A6C",
    "text": "#EDF2F7", "text_dim": "#A0AEC0", "subtle": "#718096",
    "done_c": "#4A5568", "placeholder": "#5A677A",
    "good": "#38B2AC", "good_light": "#4FD1C5",
    "danger": "#E53E3E", "danger_light": "#FC8181",
    "warning": "#DD6B20", "info": "#4299E1",
    "accent": "#F97316", "accent_light": "#FB923C",
    "accent_dark": "#C2410C", "accent_glow": "#FDBA74",
    "chip_bg": "#37241A", "chip_fg": "#FDBA74",
    "hover_bg": "#29323D", "btn_hover": "#323D4A", "active_bg": "#3D4A5A",
    "weekend_fg": "#F87171", "today_highlight": "#F97316",
    "selected_bg": "#F9731633",
    "head_c1": "#1E293B", "head_c2": "#334155", "head_c3": "#475569",
    "bar_c1": "#334155", "bar_c2": "#F97316",
    "fhead_c1": "#1E293B", "fhead_c2": "#EA580C",
    "dialog_head_bg": "#191E24",
    "heat_colors": ["#1E2630", "#2C3E50", "#2E5B70", "#D35400", "#E67E22"],
    "card_header_blend": 0.0,
    "header_text_dark": False,
}

# 🌸 京都红叶:日本传统色, 和纸白 + 秋枫朱红(亮色)
THEMES["京都红叶"] = {
    "mode": "light",
    "bg": "#F9F6F0", "bg_light": "#F2EBE1", "panel": "#FFFFFF",
    "panel2": "#ECE4D8", "field": "#FFFFFF", "line": "#DDD3C4",
    "line_light": "#C9BDB0",
    "text": "#2B211E", "text_dim": "#4A3B35", "subtle": "#7A6B63",
    "done_c": "#ADA097", "placeholder": "#9E8E84",
    "good": "#4E7D56", "good_light": "#679B70",
    "danger": "#B83B3B", "danger_light": "#D25858",
    "warning": "#C47C2B", "info": "#467294",
    "accent": "#BD3A2B", "accent_light": "#D85343",
    "accent_dark": "#91261B", "accent_glow": "#F7A89E",
    "chip_bg": "#F7E8E6", "chip_fg": "#9E291C",
    "hover_bg": "#F3ECE1", "btn_hover": "#E8DDD0", "active_bg": "#DDD0C0",
    "weekend_fg": "#BD3A2B", "today_highlight": "#BD3A2B",
    "selected_bg": "#BD3A2B24",
    "head_c1": "#541E18", "head_c2": "#8F2D22", "head_c3": "#C95738",
    "bar_c1": "#8F2D22", "bar_c2": "#DF7D48",
    "fhead_c1": "#541E18", "fhead_c2": "#C95738",
    "dialog_head_bg": "#F2EBE1",
    "heat_colors": ["#EDE6DA", "#F5CEB8", "#E89074", "#C9523E", "#8F2417"],
    "card_header_blend": 0.65,
    "header_text_dark": True,
}
