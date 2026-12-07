# -*- coding: utf-8 -*-
"""彩带庆祝组件 (Confetti Burst)

当天全部任务完成时的全屏撒花动画:透明覆盖层上撒落彩色纸屑,落完自动关闭。
自 classic/modern_final 的 ConfettiBurst 移植(夜班2 dev25,2.0-backlog 首项),
配色固定不随主题(装饰性质);destroy 兜底取消挂起动画帧,退出不留 bgerror。
"""
import math
import random
import tkinter as tk

import customtkinter as ctk


class ConfettiBurst(ctk.CTkToplevel):
    """当天全部完成时的彩带庆祝:透明覆盖层上撒落彩色纸屑,落完自动关闭。"""
    COLORS = ["#FFD166", "#6FB3FF", "#7BDC9E", "#FF9E7D", "#B79CFF", "#FF8FB8"]

    def __init__(self, app):
        super().__init__(app)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.attributes("-transparentcolor", "black")  # 黑色不可见,只露纸屑
        w = max(app.winfo_width(), 400)
        h = max(app.winfo_height(), 400)
        self.geometry(f"{w}x{h}+{app.winfo_rootx()}+{app.winfo_rooty()}")
        self.cv = tk.Canvas(self, bg="black", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.bits = [{"x": random.uniform(0, w), "y": random.uniform(-h * 0.4, -6),
                      "v": random.uniform(2.5, 6.5), "s": random.uniform(4, 9),
                      "c": random.choice(self.COLORS), "d": random.uniform(0, math.pi)}
                     for _ in range(130)]
        self.ticks = 0
        self._after_id = None
        self._paint()

    def destroy(self):
        """先取消挂起的动画帧,应用退出时不留会触发 bgerror 的定时器。"""
        if getattr(self, "_after_id", None) is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        super().destroy()

    def _paint(self):
        try:
            if not self.winfo_exists():
                return
            self.ticks += 1
            self.cv.delete("all")
            w = int(self.cv.winfo_width() or 800)
            h = int(self.cv.winfo_height() or 600)
            alive = False
            for b in self.bits:
                b["y"] += b["v"]
                b["d"] += 0.22
                x = b["x"] + math.sin(b["d"]) * 16
                if b["y"] < h + 12:
                    alive = True
                self.cv.create_rectangle(x, b["y"], x + b["s"], b["y"] + b["s"] * 1.6,
                                         fill=b["c"], outline="")
            if alive and self.ticks < 170:
                self._after_id = self.after(33, self._paint)
            else:
                self.destroy()
        except tk.TclError:
            pass  # 应用退出后挂起的 after 回调,静默结束,不触发 bgerror
