# -*- coding: utf-8 -*-
"""成就达成横幅 (Achievement Banner)

新成就达成时的顶部横幅提示:topmost 无边框小条,数秒后自动消失。
非模态(区别于 classic 的 messagebox,隐藏桌面测试不会被打断);
判定走 core.new_achievements/mark_achievements_toasted(三代共用)。
"""
import customtkinter as ctk

AUTO_DISMISS_MS = 4000


class AchievementBanner(ctk.CTkToplevel):
    """显示新达成成就的横幅,AUTO_DISMISS_MS 后自动关闭。"""

    def __init__(self, app, lines, **kwargs):
        super().__init__(app, **kwargs)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color="#312E81")  # 靛蓝深底,不随主题(庆祝性质)

        sw = app.winfo_screenwidth()
        self.geometry(f"420x{min(160, 56 + 26 * max(1, len(lines)))}"
                      f"+{(sw - 420) // 2}+{app.winfo_rooty() + 8}")

        head = ctk.CTkLabel(self, text="🏆 成就达成!",
                            font=("Microsoft YaHei UI", 15, "bold"),
                            text_color="#FFD166")
        head.pack(anchor="w", padx=16, pady=(10, 2))
        body = ctk.CTkLabel(self, text="\n".join(lines),
                            font=("Microsoft YaHei UI", 12),
                            text_color="#F8FAFC", justify="left", anchor="w")
        body.pack(anchor="w", padx=16, pady=(0, 10))
        self.after(AUTO_DISMISS_MS, self._auto_close)
        try:
            self.attributes("-alpha", 0.96)
        except Exception:
            pass

    def _auto_close(self):
        try:
            if self.winfo_exists():
                self.destroy()
        except Exception:
            pass  # 应用已退出:挂起的 after 回调静默结束
