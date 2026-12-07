# -*- coding: utf-8 -*-
"""细致交互层 (UX 小工具):文本省略号、悬停提示气泡、对话框居中。

三代界面共用(modern2 与 jimi 走合并组件时都能取到;classic 原生界面按需
取用)。零业务依赖:只做显示层的事,不读写数据,不调 core 写接口。

- fit_text      : 按可用像素宽度把文本裁成 "…xxx…" 形式,避免长任务标题把
                  卡片里的徽标和删除按钮挤出可视区(实测 20+ 字标题必现)。
- ToolTip       : 悬停 550ms 出现的轻量气泡,给图标按钮和被省略的文本兜底。
- center_on_parent: 弹窗落在父窗正中(而不是屏幕正中/左上角重叠堆)。
"""
import customtkinter as ctk
from ui.theme_facade import Theme
from .hover_hints import HoverHintManager, hide_tooltips, tooltip_widget_visible

_FONT_CACHE = {}
# CTk 复合控件里真正承载文字的 tk.Label(实测只有这两个内部名)
_INNER_LABEL_ATTRS = ("_label", "_text_label")



def _font_of(widget):
    """解析控件**实际渲染**用的字体。

    CTk 会按 DPI 把 13pt 改写成内部的 -20(像素)字号,自己新建同名同字号的
    Font 量出来会偏小 15%,所以必须取内层 tk.Label 已解析好的 font 串——
    这样 measure() 与 winfo_reqwidth() 精确一致(已实测逐像素相等)。
    """
    try:
        import tkinter.font as tkfont
        for attr in _INNER_LABEL_ATTRS:
            inner = getattr(widget, attr, None)
            if inner is None:
                continue
            try:
                raw = inner.cget("font")
            except Exception:
                continue
            if not raw:
                continue
            key = ("inner", widget.tk, str(raw))
            if key not in _FONT_CACHE:
                _FONT_CACHE[key] = tkfont.Font(root=widget, font=raw)
            return _FONT_CACHE[key]

        raw = widget.cget("font")
        if hasattr(raw, "cget"):  # CTkFont
            fam, size, weight = raw.cget("family"), raw.cget("size"), raw.cget("weight")
        else:
            tup = raw if isinstance(raw, (tuple, list)) else tuple(str(raw).split())
            fam = str(tup[0]).strip("'\"{}")
            size = int(float(tup[1])) if len(tup) > 1 else 12
            weight = str(tup[2]) if len(tup) > 2 else "normal"
        try:
            size = int(widget._apply_widget_scaling(size))
        except Exception:
            pass
        key = (widget.tk, fam, size, str(weight))
        if key not in _FONT_CACHE:
            _FONT_CACHE[key] = tkfont.Font(root=widget, family=fam, size=-abs(size),
                                        weight=str(weight))
        return _FONT_CACHE[key]
    except Exception:
        return None




def fit_text(widget, full_text, avail_px, ellipsis="…"):
    """把 full_text 塞进 avail_px 像素里,超出以省略号收尾,返回最终文本。

    纯内存二分(不调 update_idletasks、不反复 configure 探测),所以在几十个
    任务行上连续调用也没有代价。
    """
    if not full_text:
        try:
            widget.configure(text=full_text)
        except Exception:
            pass
        return full_text
    if avail_px <= 16:
        try:
            widget.configure(text=ellipsis)
        except Exception:
            pass
        return ellipsis

    fnt = _font_of(widget)
    if fnt is not None:
        try:
            if fnt.measure(full_text) <= avail_px:
                widget.configure(text=full_text)
                return full_text
            lo, hi = 1, len(full_text) - 1
            best = 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if fnt.measure(full_text[:mid] + ellipsis) <= avail_px:
                    best = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            out = full_text[:best] + ellipsis
            widget.configure(text=out)
            return out
        except Exception:
            pass

    try:  # 兜底:按 reqwidth 比例估算(reqwidth 可能滞后,仅作近似)
        widget.configure(text=full_text)
        natural = max(1, widget.winfo_reqwidth())
        if natural <= avail_px:
            return full_text
        keep = max(1, int(len(full_text) * avail_px / natural))
        out = full_text[:keep] + ellipsis
        widget.configure(text=out)
        return out
    except Exception:
        return full_text


class ToolTip:
    """Shared owner-bound hint adapter, including classic dynamic notes."""

    _current = None
    _current_owner = None
    DELAY_MS = 550

    def __init__(self, widget, text, *, delay_ms=None, options=None, on_change=None):
        self.widget = widget
        self.host = widget.winfo_toplevel()
        self.text = text
        self.delay_ms = self.DELAY_MS if delay_ms is None else delay_ms
        self.options = options
        self.on_change = on_change
        self.manager = HoverHintManager.for_widget(widget)
        for event, callback in (("<Enter>", self._schedule), ("<Leave>", self._hide),
                                ("<Button-1>", self._hide), ("<Destroy>", self._hide)):
            widget.bind(event, callback, add="+")

    @property
    def _job(self):
        return self.manager.pending_job if self.manager.pending is self else None

    def _text(self):
        return str((self.text() if callable(self.text) else self.text) or "")

    def _options(self):
        if self.options is not None:
            return self.options() if callable(self.options) else self.options
        return dict(background=Theme.BG_CARD, foreground=Theme.TEXT_PRIMARY,
                    font=Theme.font_caption(), wraplength=280)

    def _visibility_changed(self, popup):
        if popup is not None:
            ToolTip._current = (popup, self.widget)
            ToolTip._current_owner = self
        elif ToolTip._current_owner is self:
            ToolTip._current = ToolTip._current_owner = None
        if self.on_change is not None:
            self.on_change(popup)

    def _schedule(self, _event=None):
        self._destroy_current()
        self.manager.request(self, self.delay_ms)

    def _show(self):
        self._destroy_current()
        self.manager.show_now(self)

    def _cancel_job(self):
        self.manager.cancel_pending(self)

    def _hide(self, _event=None):
        self.manager.cancel_owner(self)

    _on_destroy = _hide

    @classmethod
    def _destroy_current(cls):
        if cls._current_owner is not None:
            cls._current_owner._hide()


def bind(widget, text):
    """快捷绑定悬停提示,返回 ToolTip 实例(调用方一般无需持有)。"""
    try:
        return ToolTip(widget, text)
    except Exception:
        return None


def center_on_parent(win, width=0, height=0):
    """把弹窗摆到父窗正中(并夹在屏幕内)。父窗不可用时退化为屏幕正中。

    width/height 必须显式给:窗口尚未 map 时 Tk 的 geometry()/reqwidth 都还
    是默认的 133x133(实测),读不到调用方刚设的尺寸。
    """
    try:
        w = int(width) or max(1, win.winfo_reqwidth())
        h = int(height) or max(1, win.winfo_reqheight())
        parent = getattr(win, "master", None)
        px = py = 0
        pw = ph = 0
        try:
            alive = parent is not None and parent.winfo_exists()
        except Exception:
            alive = False
        if alive and parent.winfo_width() > 1:
            px, py = parent.winfo_rootx(), parent.winfo_rooty()
            pw, ph = parent.winfo_width(), parent.winfo_height()
        else:
            pw, ph = win.winfo_screenwidth(), win.winfo_screenheight()
        x = px + max(0, pw - w) // 2
        y = py + max(0, ph - h) // 2
        x = max(0, min(x, win.winfo_screenwidth() - w - 8))
        y = max(0, min(y, win.winfo_screenheight() - h - 40))
        win.geometry(f"{w}x{h}+{x}+{y}")
        return (w, h, x, y)
    except Exception:
        return None


def enable_close(win, command=None):
    """给对话框补齐基本键盘出口:Esc 关闭。command 为空则 destroy。"""
    win.bind("<Escape>", lambda _e: (command() if command else win.destroy()))


def confirm_destructive(parent, title, message):
    """危险操作二次确认(统一样式,避免"点一下就清空 50 条历史"这种事故)。"""
    from tkinter import messagebox
    return messagebox.askyesno(title, message, parent=parent, icon=messagebox.WARNING)
