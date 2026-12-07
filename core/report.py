# -*- coding: utf-8 -*-
"""今日战报图片:PIL 渲染 900x1200 PNG,无 GUI 依赖,便于测试。"""
import datetime as dt
import os

from PIL import Image, ImageDraw, ImageFont

from core import data as data_api

W, H = 900, 1200
# 浅色主题名单:settings.theme_name 在名单内 → 战报用浅色配色(新浅色主题在此登记)
LIGHT_THEMES = {"A", "初雪清晨", "青空海岸", "稻香九月", "雾中竹林", "柑橘清晨", "蓝铃花海",
                "星光便签", "晴空棒球"}
# 深色配色(默认,与"深紫魅影"一致);浅色主题用各自的 _PALETTES 配色
BG_TOP, BG_BOT = (26, 18, 48), (15, 11, 26)
HEAD_C1, HEAD_C2 = (74, 55, 128), (124, 95, 176)
GOOD = (123, 216, 143)
BAR_BG = (42, 33, 64)
TEXT = (245, 243, 250)
SUB = (179, 159, 212)
WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
_FONT_DIRS = [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc"]
_font_cache = {}

# 浅色主题专属配色(name → 调色板);缺省回退深紫
_PALETTES = {
    "A": {"bg_top": (250, 249, 245), "bg_bot": (240, 238, 230),
          "head_c1": (201, 100, 66), "head_c2": (224, 152, 108),
          "good": (110, 159, 110), "bar_bg": (232, 228, 217),
          "text": (61, 57, 41), "sub": (135, 134, 127),
          "ts": (152, 149, 138), "date": (255, 255, 255)},
    "初雪清晨": {"bg_top": (242, 246, 249), "bg_bot": (232, 238, 243),
               "head_c1": (91, 135, 168), "head_c2": (143, 180, 206),
               "good": (94, 156, 118), "bar_bg": (215, 224, 232),
               "text": (46, 58, 69), "sub": (124, 139, 153),
               "ts": (147, 164, 178), "date": (255, 255, 255)},
    "青空海岸": {"bg_top": (243, 248, 247), "bg_bot": (232, 241, 239),
               "head_c1": (47, 163, 160), "head_c2": (111, 196, 190),
               "good": (62, 156, 110), "bar_bg": (211, 226, 222),
               "text": (38, 61, 58), "sub": (116, 144, 138),
               "ts": (136, 160, 154), "date": (255, 255, 255)},
    "稻香九月": {"bg_top": (248, 247, 238), "bg_bot": (239, 240, 226),
               "head_c1": (143, 163, 60), "head_c2": (194, 200, 115),
               "good": (107, 154, 82), "bar_bg": (222, 223, 204),
               "text": (58, 58, 44), "sub": (138, 138, 116),
               "ts": (155, 155, 131), "date": (255, 255, 255)},
    "雾中竹林": {"bg_top": (241, 245, 241), "bg_bot": (230, 238, 230),
               "head_c1": (95, 143, 110), "head_c2": (147, 182, 151),
               "good": (78, 156, 99), "bar_bg": (213, 224, 213),
               "text": (44, 58, 46), "sub": (124, 143, 125),
               "ts": (148, 165, 150), "date": (255, 255, 255)},
    "柑橘清晨": {"bg_top": (255, 248, 236), "bg_bot": (247, 238, 220),
               "head_c1": (217, 130, 43), "head_c2": (240, 176, 94),
               "good": (123, 168, 78), "bar_bg": (235, 220, 194),
               "text": (67, 55, 31), "sub": (147, 128, 94),
               "ts": (165, 148, 111), "date": (255, 255, 255)},
    "蓝铃花海": {"bg_top": (242, 242, 250), "bg_bot": (233, 233, 245),
               "head_c1": (122, 127, 208), "head_c2": (163, 166, 224),
               "good": (94, 156, 118), "bar_bg": (216, 216, 236),
               "text": (46, 46, 69), "sub": (130, 130, 163),
               "ts": (148, 148, 178), "date": (255, 255, 255)},
    "星光便签": {"bg_top": (255, 249, 232), "bg_bot": (253, 243, 206),
               "head_c1": (217, 163, 43), "head_c2": (234, 194, 90),
               "good": (94, 156, 94), "bar_bg": (240, 228, 180),
               "text": (74, 61, 26), "sub": (165, 152, 106),
               "ts": (176, 164, 120), "date": (255, 255, 255)},
    "晴空棒球": {"bg_top": (240, 247, 253), "bg_bot": (226, 238, 248),
               "head_c1": (44, 105, 158), "head_c2": (91, 155, 213),
               "good": (78, 156, 110), "bar_bg": (204, 224, 240),
               "text": (30, 58, 87), "sub": (126, 151, 174),
               "ts": (150, 174, 191), "date": (255, 255, 255)},
}


def _palette(data):
    """按 settings.theme_name 选配色:浅色名单内用专属配色,其余深紫(缺省)。"""
    name = (data.get("settings") or {}).get("theme_name")
    if name in LIGHT_THEMES:
        pal = {"bg_top": BG_TOP, "bg_bot": BG_BOT, "head_c1": HEAD_C1,
               "head_c2": HEAD_C2, "good": GOOD, "bar_bg": BAR_BG,
               "text": TEXT, "sub": SUB, "ts": (136, 118, 164),
               "date": (228, 220, 245)}
        pal.update(_PALETTES.get(name, {}))
        pal["label_dark"] = True
        return pal
    return {"bg_top": BG_TOP, "bg_bot": BG_BOT, "head_c1": HEAD_C1,
            "head_c2": HEAD_C2, "good": GOOD, "bar_bg": BAR_BG,
            "text": TEXT, "sub": SUB, "ts": (136, 118, 164),
            "date": (228, 220, 245), "label_dark": False}


def _font(size, bold=False):
    key = (size, bold)
    if key not in _font_cache:
        cands = ([r"C:\Windows\Fonts\msyhbd.ttc"] if bold else []) + _FONT_DIRS
        for p in cands:
            if os.path.exists(p):
                _font_cache[key] = ImageFont.truetype(p, size)
                break
        else:
            _font_cache[key] = ImageFont.load_default()
    return _font_cache[key]


def _hex_rgb(hexc, fallback=(255, 209, 102)):
    """颜色解析容错:用户数据里可能出现非标准色值。"""
    try:
        h = str(hexc or "").lstrip("#")
        if len(h) != 6:
            raise ValueError(hexc)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, TypeError):
        return fallback


def _canvas(title, subtitle, pal):
    """公共底图:背景渐变 + 顶栏渐变 + 标题/副标题。"""
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        k = y / (H - 1)
        px_row = tuple(int(pal["bg_top"][i] + (pal["bg_bot"][i] - pal["bg_top"][i]) * k)
                       for i in range(3))
        for x in range(W):
            px[x, y] = px_row
    d = ImageDraw.Draw(img)

    # 顶栏渐变
    for y in range(150):
        k = y / 149
        c = tuple(int(pal["head_c1"][i] + (pal["head_c2"][i] - pal["head_c1"][i]) * k)
                  for i in range(3))
        d.line([(0, y), (W, y)], fill=c)

    d.text((W // 2, 62), title, font=_font(40, True),
           fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, 116), subtitle, font=_font(24),
           fill=pal["date"], anchor="mm")
    return img, d


def _sec_label_rgb(pal, color):
    """分类名文字色:深色主题用原色,浅色主题向深暖灰混合保证可读。"""
    rgb = _hex_rgb(color)
    if not pal["label_dark"]:
        return rgb
    tgt = pal["text"]
    return tuple(int(a + (b - a) * 0.45) for a, b in zip(rgb, tgt))


def _save(img, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save(path, "PNG")
    return path


def build_report_image(data, path, today=None):
    """渲染今日战报到 path,返回 path。口径:任务+长期日程。配色随主题。"""
    today = today or dt.date.today().isoformat()
    pal = _palette(data)
    img, d = _canvas("潼讯便签 · 今日战报",
                     f"{today}  {WEEK[dt.date.fromisoformat(today).weekday()]}", pal)

    streak = data_api.streak_days(data, today)
    d.text((W // 2, 235), f"连续打卡 {streak} 天", font=_font(38, True),
           fill=pal["good"], anchor="mm")

    study = data_api.get_study_seconds(data, today)
    if study:
        _h, _r = divmod(study, 3600)
        # 不加 emoji:战报用 msyh/simhei 渲染,无 emoji 字形,会画成空方框
        _txt = (f"今日学习 {_h} 小时 {_r // 60} 分钟" if _h
                else f"今日学习 {_r // 60} 分钟")
        d.text((W // 2, 298), _txt, font=_font(26), fill=pal["good"],
               anchor="mm")

    y = 330
    for sec in data["sections"]:
        if y > H - 190:  # 项目太多时止步于落款区之前,避免压住引言/页脚
            break
        items = data_api.get_items(data, today, sec["key"])
        total = len(items)
        done = sum(1 for it in items if it["done"])
        d.text((60, y), sec["name"], font=_font(28, True),
               fill=_sec_label_rgb(pal, sec.get("color")))
        d.text((W - 60, y), f"{done}/{total}", font=_font(28, True),
               fill=pal["text"], anchor="ra")
        # 条画在文字下一行(y+48 起):此前 y+16 会盖住分类名与右侧计数
        # (2026-09-16 用户报告)。行距 108→102,给第 7 行留出落款空间。
        d.rounded_rectangle([60, y + 48, W - 60, y + 76], radius=14, fill=pal["bar_bg"])
        if total and done:
            w = max(int((W - 120) * done / total), 28)
            d.rounded_rectangle([60, y + 48, 60 + w, y + 76], radius=14, fill=pal["good"])
        y += 102

    d.text((W // 2, H - 130), f"「{data_api.get_quote(today)}」",
           font=_font(24), fill=pal["sub"], anchor="mm")
    d.text((W // 2, H - 62), f"生成于 {dt.datetime.now().strftime('%H:%M')} · 潼讯便签",
           font=_font(18), fill=pal["ts"], anchor="mm")

    return _save(img, path)


def _week_section_done(data, days):
    """各分类在这 7 天的完成数(口径与日战报一致:任务+长期日程)。"""
    out = []
    for sec in data["sections"]:
        n = 0
        for iso, _total, _done in days:
            n += sum(1 for it in data_api.get_items(data, iso, sec["key"]) if it["done"])
        out.append((sec, n))
    return out


def build_week_report_image(data, path, today=None):
    """渲染最近 7 天(含今天)战报到 path,返回 path。口径:任务+长期日程。"""
    today = today or dt.date.today().isoformat()
    pal = _palette(data)
    end = dt.date.fromisoformat(today)
    start = end - dt.timedelta(days=6)
    img, d = _canvas("潼讯便签 · 每周战报",
                     f"{start.isoformat()} ~ {end.isoformat()} · 过去 7 天", pal)

    days = data_api.last_days_stats(data, 7, today)
    total_done = sum(x[2] for x in days)
    d.text((W // 2, 235), f"7 天共完成 {total_done} 项", font=_font(38, True),
           fill=pal["good"], anchor="mm")
    best_iso, _, best = max(days, key=lambda x: x[2])
    if best:
        best_wd = WEEK[dt.date.fromisoformat(best_iso).weekday()]
        sub = f"最佳单日 {best_iso[5:]}({best_wd}) 完成 {best} 项"
    else:
        sub = "这 7 天还没有完成记录"
    d.text((W // 2, 283), sub, font=_font(20), fill=pal["sub"], anchor="mm")

    week_study = sum(data_api.get_study_seconds(data, iso)
                     for iso, _t, _d in days)
    if week_study:
        _h, _r = divmod(week_study, 3600)
        # 不加 emoji:战报用 msyh/simhei 渲染,无 emoji 字形,会画成空方框
        _txt = (f"本周学习 {_h} 小时 {_r // 60} 分钟" if _h
                else f"本周学习 {_r // 60} 分钟")
        d.text((W // 2, 325), _txt, font=_font(22), fill=pal["good"],
               anchor="mm")

    # 近 7 天柱状图;柱高上限留 34px 数字空间,满柱也不再顶到学习行
    oy, ah = 360, 230
    ox, step = 90, (W - 180) // 7
    max_n = max((x[2] for x in days), default=0) or 1
    d.line([(60, oy + ah), (W - 60, oy + ah)], fill=pal["bar_bg"], width=2)
    for i, (iso, _total, done) in enumerate(days):
        cx = ox + step * i + step // 2
        bh = int((ah - 34) * done / max_n)
        if done:
            d.rounded_rectangle([cx - 26, oy + ah - bh, cx + 26, oy + ah],
                                radius=10, fill=pal["good"])
        wd = dt.date.fromisoformat(iso).weekday()
        d.text((cx, oy + ah + 26), WEEK[wd], font=_font(20, True),
               fill=pal["text"], anchor="mm")
        d.text((cx, oy + ah + 56), iso[5:], font=_font(16), fill=pal["sub"], anchor="mm")
        d.text((cx, oy + ah - bh - 20 if done else oy + ah - 14), str(done),
               font=_font(20, True), fill=pal["good"] if done else pal["sub"], anchor="mm")

    # 各分类 7 天累计完成。条画在文字下一行(bar_dy 按 step 分档),
    # 此前 y+14 会盖住分类名与右侧计数(2026-09-16 用户报告)
    rows = _week_section_done(data, days)
    top, bottom = 680, H - 160
    step_y = min(84, (bottom - top) // max(1, len(rows)))
    if step_y >= 76:
        f_sz, bar_h, bar_dy = 26, 28, 42
    elif step_y >= 60:
        f_sz, bar_h, bar_dy = 22, 20, 34
    else:
        f_sz, bar_h, bar_dy = 20, 16, 28
    max_sec = max((n for _sec, n in rows), default=0) or 1
    y = top
    for sec, done_n in rows:
        d.text((60, y), sec["name"], font=_font(f_sz, True),
               fill=_sec_label_rgb(pal, sec.get("color")))
        d.text((W - 60, y), f"{done_n} 项", font=_font(f_sz, True),
               fill=pal["text"], anchor="ra")
        d.rounded_rectangle([60, y + bar_dy, W - 60, y + bar_dy + bar_h], radius=bar_h // 2,
                            fill=pal["bar_bg"])
        if done_n:
            w_ = max(int((W - 120) * done_n / max_sec), 28)
            d.rounded_rectangle([60, y + bar_dy, 60 + w_, y + bar_dy + bar_h],
                                radius=bar_h // 2, fill=pal["good"])
        y += step_y

    d.text((W // 2, H - 130), f"「{data_api.get_quote(today)}」",
           font=_font(24), fill=pal["sub"], anchor="mm")
    d.text((W // 2, H - 62), f"生成于 {dt.datetime.now().strftime('%H:%M')} · 潼讯便签",
           font=_font(18), fill=pal["ts"], anchor="mm")

    return _save(img, path)
