# -*- coding: utf-8 -*-
"""学习统计、打卡热力图与数据看板组件 (Stats View)
采用多色系高对比轻彩卡片网格，彻底告别单调纯白，呈现高颜值数据仪表盘。
"""
import datetime as dt
import tkinter.messagebox as messagebox
import customtkinter as ctk
from ui.theme_facade import Theme  # 门面:按 ui_mode 注入 modern2/jimi 主题
from core import data as data_api

class StatsView(ctk.CTkScrollableFrame):
    def __init__(self, master, data_store, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            **kwargs
        )
        self.data_store = data_store
        self._build_ui()

    def _build_ui(self):
        # 1. 顶部 4 列轻彩指标卡片网格
        metric_container = ctk.CTkFrame(self, fg_color="transparent")
        metric_container.pack(fill="x", padx=16, pady=(12, 16))
        for i in range(4):
            metric_container.grid_columnconfigure(i, weight=1, uniform="metric")

        # 统计数据指标提取
        streak = data_api.streak_days(self.data_store)
        study_streak = data_api.study_streak(self.data_store)
        total_sec = data_api.total_study_seconds(self.data_store)
        total_hours = round(total_sec / 3600, 1)
        tot_all, done_all, active_days = data_api.achievement_stats(self.data_store)

        # 考研倒计时:取 settings.exam_date(与桌面挂件、经典版同一口径)。
        # 此前写死 2026-12-19:用户改了考试日期这里不变,考完还一直显示 0 天。
        exam = (self.data_store.get("settings") or {}).get("exam_date")
        days_left = None
        try:
            if exam:
                days_left = (dt.date.fromisoformat(str(exam)) - dt.date.today()).days
        except ValueError:
            days_left = None
        if days_left is None:
            cd_val, cd_sub = "未设置", "在桌面倒计时挂件里设置考研日期"
        elif days_left > 0:
            cd_val, cd_sub = f"{days_left} 天", f"{exam} 初试"
        elif days_left == 0:
            cd_val, cd_sub = "就是今天", "沉着应考，一定能行 💪"
        else:
            cd_val, cd_sub = "已结束", f"{exam} 初试已过 · 辛苦了"

        cards = [
            ("🎯 考研初试倒计时", cd_val, cd_sub, ("#FFEBEB", "#361B20"), ("#F43F5E", "#FB7185"), ("#FECDD3", "#612732")),
            ("⏱️ 累计专注学时", f"{total_hours} 小时", f"总计 {int(total_sec // 60)} 分钟", ("#EFF6FF", "#172740"), ("#0284C7", "#38BDF8"), ("#BFDBFE", "#26436E")),
            ("🔥 连续打卡天数", f"{streak} 天", f"学习连续记录 {study_streak} 天", ("#FFFBEB", "#382914"), ("#D97706", "#FBBF24"), ("#FDE68A", "#63471F")),
            ("✅ 任务完成斩获", f"{done_all} 项", f"活跃打卡 {active_days} 天", ("#ECFDF5", "#133024"), ("#059669", "#34D399"), ("#A7F3D0", "#1E543C")),
        ]

        for idx, (title, val, sub, bg, text_c, border_c) in enumerate(cards):
            card = ctk.CTkFrame(
                metric_container,
                fg_color=bg,
                corner_radius=Theme.RADIUS_CARD,
                border_width=1.5,
                border_color=border_c,
                height=110
            )
            card.grid(row=0, column=idx, padx=6, pady=0, sticky="nsew")

            t_lbl = ctk.CTkLabel(card, text=title, font=Theme.font_caption(), text_color=text_c)
            t_lbl.pack(anchor="w", padx=14, pady=(14, 2))

            v_lbl = ctk.CTkLabel(card, text=val, font=("Microsoft YaHei UI", 24, "bold"), text_color=text_c)
            v_lbl.pack(anchor="w", padx=14)

            s_lbl = ctk.CTkLabel(card, text=sub, font=Theme.font_caption(), text_color=Theme.TEXT_MUTED)
            s_lbl.pack(anchor="w", padx=14, pady=(2, 12))

        # 2. GitHub 风格打卡热力图卡片
        heat_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        heat_card.pack(fill="x", padx=16, pady=8)

        h_head = ctk.CTkFrame(heat_card, fg_color="transparent")
        h_head.pack(fill="x", padx=16, pady=(16, 12))

        h_title = ctk.CTkLabel(
            h_head,
            text="🟩 每日学习与完成热力图 (近 12 周)",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        h_title.pack(side="left")

        grid_frame = ctk.CTkFrame(heat_card, fg_color="transparent")
        grid_frame.pack(padx=16, pady=(0, 20), anchor="w")

        heat_cols = data_api.heatmap_days(self.data_store, weeks=12)
        HEAT_PALETTE = [Theme.BG_PILL[0], "#A7F3D0", "#34D399", "#10B981", "#047857"]

        for col_idx, col in enumerate(heat_cols):
            for row_idx, item in enumerate(col):
                if item is None:
                    cell_color = "transparent"
                else:
                    iso, cnt = item
                    lvl = data_api.heatmap_level(cnt)
                    cell_color = HEAT_PALETTE[min(4, max(0, lvl))]
                cell = ctk.CTkFrame(
                    grid_frame,
                    width=15,
                    height=15,
                    fg_color=cell_color,
                    corner_radius=3
                )
                cell.grid(row=row_idx, column=col_idx, padx=2, pady=2)

        # 3. 各学科学习时长彩色分布卡片
        dist_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        dist_card.pack(fill="x", padx=16, pady=(8, 20))

        d_head = ctk.CTkFrame(dist_card, fg_color="transparent")
        d_head.pack(fill="x", padx=16, pady=(16, 10))

        d_title = ctk.CTkLabel(
            d_head,
            text="📊 各学科投入比例与任务统计",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        d_title.pack(side="left")

        sections = self.data_store.get("sections", [])
        d_body = ctk.CTkFrame(dist_card, fg_color="transparent")
        d_body.pack(fill="x", padx=16, pady=(0, 16))

        # 计算每个学科完成的任务数
        sec_done = {}
        for day in self.data_store.get("days", {}).values():
            for k, ts in day.items():
                sec_done[k] = sec_done.get(k, 0) + sum(1 for t in ts if t.get("done"))

        for sec in sections:
            k = sec["key"]
            name = sec["name"]
            color = sec.get("color", "#6366F1")
            done_cnt = sec_done.get(k, 0)
            pal = Theme.get_card_palette(color)

            row = ctk.CTkFrame(d_body, fg_color=pal["bg_card"], corner_radius=Theme.RADIUS_BUTTON, height=38)
            row.pack(fill="x", pady=3)

            c_dot = ctk.CTkFrame(row, width=12, height=12, fg_color=color, corner_radius=6)
            c_dot.pack(side="left", padx=(12, 8))

            n_lbl = ctk.CTkLabel(row, text=name, font=Theme.font_body(), text_color=Theme.TEXT_PRIMARY)
            n_lbl.pack(side="left")

            cnt_lbl = ctk.CTkLabel(row, text=f"累计完成 {done_cnt} 项", font=Theme.font_bold(), text_color=color)
            cnt_lbl.pack(side="right", padx=14)

        # 4. 近 7 天趋势速览(自 components_classic 版并集合入,2026-09-25
        #    组件树合一:两代统计页此前内容分叉,取并集后三代同源)
        trend_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        trend_card.pack(fill="x", padx=16, pady=(8, 20))

        trend_head = ctk.CTkLabel(
            trend_card,
            text="📈 最近 7 天完成情况速报",
            font=Theme.font_headline(),
            text_color=Theme.TEXT_PRIMARY
        )
        trend_head.pack(anchor="w", padx=16, pady=(16, 10))

        seven_days = data_api.last_days_stats(self.data_store, n=7)
        week_task_total = week_task_done = week_pomos = 0
        week_sec = 0
        week_met = 0
        # 每日学习目标(分钟):settings 有合法正值才启用达成标记列
        goal_min = 0
        try:
            _g = (self.data_store.get("settings") or {}).get(
                "study_goal_minutes")
            if isinstance(_g, (int, float)) and not isinstance(_g, bool) \
                    and _g > 0:
                goal_min = int(_g)
        except Exception:
            goal_min = 0
        for stat in seven_days:
            date_s, t_cnt, d_cnt = stat
            sec = data_api.get_study_seconds(self.data_store, date_s)
            st_min = int(sec // 60)
            pomo = 0
            for tasks in ((self.data_store.get("days") or {}).get(date_s)
                          or {}).values():
                for t_ in tasks or []:
                    if (t_ or {}).get("done") and str(
                            t_.get("text", "")).startswith("🍅 专注"):
                        pomo += 1
            week_task_total = week_task_total + t_cnt
            week_task_done = week_task_done + d_cnt
            week_pomos = week_pomos + pomo
            week_sec = week_sec + sec

            row = ctk.CTkFrame(trend_card, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON, height=36)
            row.pack(fill="x", padx=16, pady=3)

            d_lbl = ctk.CTkLabel(row, text=date_s, font=Theme.font_body(), text_color=Theme.TEXT_PRIMARY, width=100)
            d_lbl.pack(side="left", padx=12)

            t_lbl = ctk.CTkLabel(row, text=f"任务完成: {d_cnt} / {t_cnt}", font=Theme.font_caption(), text_color=Theme.TEXT_SECONDARY)
            t_lbl.pack(side="left", padx=12)

            p_lbl = ctk.CTkLabel(row, text=f"🍅 {pomo}", font=Theme.font_caption(), text_color=("#DB2777", "#F472B6"))
            p_lbl.pack(side="left", padx=12)

            m_lbl = ctk.CTkLabel(row, text=f"学习时长: {st_min} 分钟", font=Theme.font_caption(), text_color=Theme.ACCENT)
            m_lbl.pack(side="right", padx=16)

            # 每日目标达成标记(settings.study_goal_minutes 有值才显示)
            if goal_min > 0:
                if st_min >= goal_min:
                    week_met += 1
                    g_txt, g_color = "✅ 达标", ("#059669", "#34D399")
                else:
                    g_txt, g_color = (f"🎯 差 {goal_min - st_min} 分钟",
                                      Theme.TEXT_SECONDARY)
                g_lbl = ctk.CTkLabel(row, text=g_txt, font=Theme.font_caption(),
                                     text_color=g_color)
                g_lbl.pack(side="right", padx=(0, 12))

        # 7 天合计行(列布局与上行一致,加粗)
        foot = ctk.CTkFrame(trend_card, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(6, 2))
        ctk.CTkLabel(foot, text="7 天合计", font=Theme.font_bold(),
                     text_color=Theme.TEXT_PRIMARY, width=100).pack(
            side="left", padx=12)
        ctk.CTkLabel(foot,
                     text=f"任务完成: {week_task_done} / {week_task_total}",
                     font=Theme.font_caption(),
                     text_color=Theme.TEXT_PRIMARY).pack(side="left", padx=12)
        ctk.CTkLabel(foot, text=f"🍅 {week_pomos}",
                     font=Theme.font_caption(),
                     text_color=("#DB2777", "#F472B6")).pack(
            side="left", padx=12)
        ctk.CTkLabel(foot, text=f"学习时长: {int(week_sec // 60)} 分钟",
                     font=Theme.font_caption(),
                     text_color=Theme.ACCENT).pack(side="right", padx=16)
        # 合计行目标达成天数汇总(goal_min>0 才显示)
        if goal_min > 0:
            ctk.CTkLabel(foot, text=f"✅ 达标 {week_met} 天",
                         font=Theme.font_caption(),
                         text_color=("#059669", "#34D399")).pack(
                side="right", padx=(0, 12))

        ctk.CTkLabel(trend_card, text="", height=8).pack()

        # 5. 成就徽章网格(夜班2 dev26:compute_achievements/ACH_DEFS 在 core,
        #    达成=彩底亮显,未达成=灰显+进度;合并版统计页 modern2/jimi 共用)
        ach_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        ach_card.pack(fill="x", padx=16, pady=(8, 20))

        ach_head = ctk.CTkFrame(ach_card, fg_color="transparent")
        ach_head.pack(fill="x", padx=16, pady=(16, 10))
        achs = data_api.compute_achievements(self.data_store)
        n_done = sum(1 for a in achs if a[4])
        ctk.CTkLabel(ach_head, text="🏅 成就徽章",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(side="left")
        ctk.CTkLabel(ach_head, text=f"{n_done} / {len(achs)}",
                     font=Theme.font_bold(), text_color=Theme.ACCENT).pack(side="right")

        grid = ctk.CTkFrame(ach_card, fg_color="transparent")
        grid.pack(fill="x", padx=16, pady=(0, 16))
        cols = 6
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="ach")
        for idx, (aid, icon, name, desc, achieved, prog) in enumerate(achs):
            cell = ctk.CTkFrame(
                grid,
                fg_color=Theme.ACCENT_BG if achieved else Theme.BG_INPUT,
                corner_radius=Theme.RADIUS_BUTTON,
                border_width=1,
                border_color=Theme.ACCENT if achieved else Theme.BORDER,
                height=86
            )
            cell.grid(row=idx // cols, column=idx % cols, padx=4, pady=4,
                      sticky="nsew")
            icon_lbl = ctk.CTkLabel(cell, text=icon if achieved else "🔒",
                                    font=("Segoe UI Emoji", 20),
                                    text_color=Theme.TEXT_PRIMARY if achieved
                                    else Theme.TEXT_MUTED)
            icon_lbl.pack(pady=(8, 0))
            name_lbl = ctk.CTkLabel(cell, text=name,
                                    font=Theme.font_caption(),
                                    text_color=Theme.TEXT_PRIMARY if achieved
                                    else Theme.TEXT_MUTED)
            name_lbl.pack()
            stat_lbl = ctk.CTkLabel(cell,
                                    text=prog if achieved else f"未达成 {prog}",
                                    font=Theme.font_caption(),
                                    text_color=Theme.ACCENT if achieved
                                    else Theme.TEXT_MUTED)
            stat_lbl.pack(pady=(0, 6))

        # 6. 数据体检(夜班2 dev27:口径与 classic 面板一致,core.health_summary
        #    共享;含带确认的清空回收站)
        health_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        health_card.pack(fill="x", padx=16, pady=(8, 20))

        # 7. 今天时间线 + CSV 导出(夜班2 dev30:classic 同口径,core.timeline_rows)
        tl_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        tl_card.pack(fill="x", padx=16, pady=(8, 20))
        tl_head = ctk.CTkFrame(tl_card, fg_color="transparent")
        tl_head.pack(fill="x", padx=16, pady=(16, 8))
        ctk.CTkLabel(tl_head, text="🕒 今天时间线",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(side="left")
        # 导出全家桶(夜班2 dev37:时间线/学习时长/复盘 CSV + 体检报告 TXT)
        for txt, cb in (("📤 时间线CSV", self._export_studylog_csv),
                        ("📊 学习时长CSV", self._export_study_csv),
                        ("📝 复盘CSV", self._export_diary_csv),
                        ("📋 体检报告TXT", self._export_health_report)):
            ctk.CTkButton(
                tl_head, text=txt, font=Theme.font_caption(),
                fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
                hover_color=Theme.BORDER, height=30,
                corner_radius=Theme.RADIUS_BUTTON, command=cb
            ).pack(side="right", padx=(6, 0))

        today = dt.date.today().isoformat()
        segs = data_api.get_study_log(self.data_store, today)
        tl_body = ctk.CTkFrame(tl_card, fg_color="transparent")
        tl_body.pack(fill="x", padx=16, pady=(0, 16))
        if not segs:
            ctk.CTkLabel(tl_body, text="今天还没有专注段——去专注页开始计时吧 ✨",
                         font=Theme.font_caption(),
                         text_color=Theme.TEXT_MUTED).pack(anchor="w", pady=6)
        else:
            sec_names = {s["key"]: s["name"]
                         for s in self.data_store.get("sections", [])}
            total_min = 0
            for x in segs:
                s_m = data_api._hm_minutes(x.get("start", ""))
                e_m = data_api._hm_minutes(x.get("end", ""))
                mins = (max(0, e_m - s_m)
                        if s_m is not None and e_m is not None else 0)
                total_min += mins
                label = sec_names.get(x.get("key"), "未分项目")
                row = ctk.CTkFrame(tl_body, fg_color=Theme.BG_INPUT,
                                   corner_radius=Theme.RADIUS_BUTTON, height=32)
                row.pack(fill="x", pady=2)
                ctk.CTkLabel(row, text=f"{x.get('start', '?')} - {x.get('end', '?')}",
                             font=Theme.font_body(),
                             text_color=Theme.TEXT_PRIMARY).pack(side="left",
                                                                 padx=14)
                ctk.CTkLabel(row, text=label, font=Theme.font_caption(),
                             text_color=Theme.ACCENT).pack(side="left", padx=10)
                ctk.CTkLabel(row, text=f"{mins} 分钟", font=Theme.font_caption(),
                             text_color=Theme.SUCCESS).pack(side="right", padx=14)
            ctk.CTkLabel(tl_body, text=f"合计 {len(segs)} 段 · {total_min} 分钟",
                         font=Theme.font_caption(),
                         text_color=Theme.TEXT_MUTED).pack(anchor="e", pady=(6, 0))
        ctk.CTkLabel(health_card, text="🩺 数据体检",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=16,
                                                         pady=(16, 8))
        body = ctk.CTkFrame(health_card, fg_color="transparent")
        body.pack(fill="x", padx=16, pady=(0, 8))
        for label, val in data_api.health_summary(self.data_store):
            row = ctk.CTkFrame(body, fg_color=Theme.BG_INPUT,
                               corner_radius=Theme.RADIUS_BUTTON, height=32)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=label, font=Theme.font_body(),
                         text_color=Theme.TEXT_SECONDARY).pack(side="left",
                                                               padx=14)
            ctk.CTkLabel(row, text=val, font=Theme.font_body(),
                         text_color=Theme.TEXT_PRIMARY).pack(side="right",
                                                             padx=14)
        trash_n = len(data_api.get_trash(self.data_store))
        if trash_n:
            ctk.CTkButton(
                health_card, text=f"🧹 清空回收站({trash_n} 条)",
                font=Theme.font_body(),
                fg_color=Theme.BG_PILL, text_color=Theme.DANGER,
                hover_color=Theme.DANGER_BG, height=34,
                corner_radius=Theme.RADIUS_BUTTON,
                command=self._empty_trash
            ).pack(fill="x", padx=16, pady=(4, 16))

    def _empty_trash(self):
        """清空回收站(带确认;classic 同语义,不可恢复)。"""
        if not messagebox.askyesno("清空回收站", "确定清空回收站全部条目吗?\n清空后不可恢复。",
                                   parent=self):
            return
        data_api.get_trash(self.data_store).clear()
        data_api.save_data(self.data_store)
        self._rebuild()

    def _rebuild(self):
        """重建自身内容(清空回收站后刷新体检数字)。"""
        for w in self.winfo_children():
            w.destroy()
        self._build_ui()

    def _export_study_csv(self):
        """导出全部日期的学习时长(分钟)CSV(classic 同口径)。"""
        self._write_csv("学习时长", ["日期", "学习分钟"],
                        data_api.study_csv_rows(self.data_store))

    def _export_diary_csv(self):
        """导出全部复盘 CSV(classic 同口径)。"""
        self._write_csv("复盘", ["日期", "复盘内容"],
                        data_api.diary_csv_rows(self.data_store))

    def _export_health_report(self):
        """导出数据体检报告 TXT(classic 同口径)。"""
        from tkinter import filedialog, messagebox
        path = filedialog.asksaveasfilename(
            title="导出数据体检报告", defaultextension=".txt",
            initialfile=f"数据体检报告_{dt.date.today().isoformat()}.txt",
            filetypes=[("文本文件", "*.txt")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write(data_api.health_report_text(self.data_store))
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入报告出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _write_csv(self, name, header, rows):
        """CSV 写盘共用(时间线/学习时长/复盘)。"""
        from tkinter import filedialog, messagebox
        import csv
        path = filedialog.asksaveasfilename(
            title=f"导出{name}", defaultextension=".csv",
            initialfile=f"{name}_{dt.date.today().isoformat()}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(header)
                w.writerows(rows)
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入 CSV 出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)

    def _export_studylog_csv(self):
        """导出全部学习时间段 CSV(五列,classic 同口径,core.timeline_rows)。"""
        from tkinter import filedialog, messagebox
        import csv
        path = filedialog.asksaveasfilename(
            title="导出学习时间线", defaultextension=".csv",
            initialfile=f"学习时间线_{dt.date.today().isoformat()}_{dt.datetime.now().strftime('%H%M')}.csv",
            filetypes=[("CSV 文件", "*.csv")], parent=self)
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["日期", "开始", "结束", "分类", "时长(分钟)"])
                w.writerows(data_api.timeline_rows(self.data_store))
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入 CSV 出错:\n{exc}", parent=self)
            return
        messagebox.showinfo("导出完成", f"已导出到:\n{path}", parent=self)
