# -*- coding: utf-8 -*-
"""沉浸专注计时与活动分段流水工作台 (Focus Widget)
支持秒表 / 番茄钟、实时“在干什么”活动便签、时间段流水 (study_log) 与今日分段明细。
"""
import time
import math
import datetime as dt
import customtkinter as ctk
from ui.theme_facade import Theme
from core import data as data_api

class FocusWidget(ctk.CTkFrame):
    def __init__(self, master, data_store, on_study_session_completed, current_date=None, **kwargs):
        super().__init__(
            master,
            fg_color="transparent",
            **kwargs
        )
        self.data_store = data_store
        self.on_study_session_completed = on_study_session_completed
        self.current_date = current_date or dt.date.today().isoformat()

        # 计时器状态
        self.mode = "stopwatch"  # "pomodoro" or "stopwatch"
        self.is_running = False
        self.seconds = 0
        minutes=(self.data_store.get('settings') or {}).get('focus_minutes',25)
        minutes=minutes if minutes in (5,15,25,50,90) else 25
        self.pomo_target_seconds = minutes * 60
        self.pomo_remaining_seconds = self.pomo_target_seconds
        self._active_subject_name=None
        self._timer_job = None
        self._last_clock = None
        self._clock_fraction = 0.0
        self._accounted_seconds = 0
        self._save_pending = False
        self._pending_spans = []
        self._run_start_dt = None
        self._run_logged_seconds = 0
        self._session_day = dt.date.today().isoformat()
        self.session_start_hm = None

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=3, minsize=398) # 左侧计时器卡片
        self.grid_columnconfigure(1, weight=2, minsize=260) # 右侧今日分段流水卡片

        self._build_ui()

    def _build_ui(self):
        # ── 1. 左侧大计时控制卡片 (轻彩专注卡片) ──
        timer_card = ctk.CTkScrollableFrame(
            self,
            fg_color=("#F5F9FF", "#182338"),
            corner_radius=Theme.RADIUS_CARD,
            border_width=1.5,
            border_color=("#BFDBFE", "#2C4066")
        )
        timer_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=0)

        # 模式切换
        mode_box = ctk.CTkFrame(timer_card, fg_color="transparent")
        mode_box.pack(pady=(20, 12))

        self.mode_selector = ctk.CTkSegmentedButton(
            mode_box,
            values=["⏱️ 自由学习秒表", "🍅 番茄专注钟"],
            font=Theme.font_bold(),
            selected_color=Theme.ACCENT,
            selected_hover_color=Theme.ACCENT_HOVER,
            corner_radius=Theme.RADIUS_BUTTON,
            command=self._on_mode_change
        )
        self.mode_selector.set("⏱️ 自由学习秒表")
        self.mode_selector.pack()
        self.duration_box=ctk.CTkFrame(timer_card,fg_color='transparent')
        self.duration_box.pack(pady=(0,8))
        ctk.CTkLabel(self.duration_box,text='每轮时长',font=Theme.font_caption(),text_color=Theme.TEXT_SECONDARY).pack(side='left',padx=6)
        self.duration_menu=ctk.CTkOptionMenu(self.duration_box,values=['5 分钟','15 分钟','25 分钟','50 分钟','90 分钟'],
            width=112,height=28,font=Theme.font_caption(),fg_color=Theme.BG_INPUT,text_color=Theme.TEXT_PRIMARY,
            button_color=Theme.ACCENT,command=self._change_duration)
        self.duration_menu.set(f'{self.pomo_target_seconds//60} 分钟')
        self.duration_menu.pack(side='left')

        # 学科归属
        subject_box = ctk.CTkFrame(timer_card, fg_color="transparent")
        subject_box.pack(pady=(0, 12))

        sub_label = ctk.CTkLabel(
            subject_box,
            text="学科归属:",
            font=Theme.font_body(),
            text_color=Theme.TEXT_SECONDARY
        )
        sub_label.pack(side="left", padx=(0, 8))

        sections = self.data_store.get("sections", [])
        section_names = [s.get("name", "未命名") for s in sections] or ["综合学习"]
        self.subject_dropdown = ctk.CTkOptionMenu(
            subject_box,
            values=section_names,
            font=Theme.font_body(),
            fg_color=Theme.BG_INPUT,
            button_color=Theme.ACCENT,
            button_hover_color=Theme.ACCENT_HOVER,
            text_color=Theme.TEXT_PRIMARY,
            corner_radius=Theme.RADIUS_BUTTON,
            width=160,
            command=self._remember_subject
        )
        # 会话级记忆:切页重建后回选上次学科(存宿主窗口属性,不落数据)
        host = self.winfo_toplevel()
        last_subject = getattr(host, "_last_focus_subject", None)
        if last_subject in section_names:
            self.subject_dropdown.set(last_subject)
        else:
            self.subject_dropdown.set(section_names[0])
        self.subject_dropdown.pack(side="left")

        # 实时便签：“现在正在干什么”
        act_box = ctk.CTkFrame(timer_card, fg_color="transparent")
        act_box.pack(fill="x", padx=18, pady=(0, 16))

        self.act_entry = ctk.CTkEntry(
            act_box,
            placeholder_text="✍️ 现在正在专注什么？(如: 肖秀荣 1000 题、真题精讲)",
            font=Theme.font_body(),
            height=36,
            fg_color=Theme.BG_INPUT,
            border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY,
            placeholder_text_color=Theme.TEXT_MUTED,
            corner_radius=Theme.RADIUS_INPUT
        )
        self.act_entry.pack(fill="x")

        # 核心数字表盘
        self.display_lbl = ctk.CTkLabel(
            timer_card,
            text="00:00:00",
            font=("Consolas", 52, "bold"),
            text_color=Theme.TEXT_PRIMARY
        )
        self.display_lbl.pack(pady=10)

        # 会话级记忆:上次用番茄钟则恢复番茄模式(表盘已建,可安全刷新;
        # 不走 _on_mode_change,因其引用尚未创建的 start_btn)
        _lm = getattr(self.winfo_toplevel(), "_last_focus_mode", None)
        if _lm and "番茄" in _lm:
            self.mode_selector.set("🍅 番茄专注钟")
            self.mode = "pomodoro"
            self.pomo_remaining_seconds = self.pomo_target_seconds
            self._update_display(self.pomo_remaining_seconds)
        else:
            self.duration_box.pack_forget()

        # 番茄完成休息建议(内联横幅,非弹窗)
        self.break_lbl = ctk.CTkLabel(
            timer_card,
            text="",
            font=Theme.font_bold(),
            text_color=("#DB2777", "#F472B6")
        )
        self.break_lbl.pack()
        self._break_job = None
        self._break_remaining = 0

        # 控制按钮
        ctl_frame = ctk.CTkFrame(timer_card, fg_color="transparent")
        ctl_frame.pack(pady=(10, 16))

        self.start_btn = ctk.CTkButton(
            ctl_frame,
            text="▶  开始专注",
            font=Theme.font_bold(),
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER,
            width=130,
            height=44,
            corner_radius=Theme.RADIUS_PILL,
            command=self._toggle_timer
        )
        self.start_btn.pack(side="left", padx=8)

        self.finish_btn = ctk.CTkButton(
            ctl_frame,
            text="🏁 结清记录",
            font=Theme.font_bold(),
            fg_color=Theme.SUCCESS,
            hover_color=Theme.SUCCESS_BG,
            width=110,
            height=44,
            corner_radius=Theme.RADIUS_PILL,
            command=self._finish_session
        )
        self.finish_btn.pack(side="left", padx=8)

        self.reset_btn = ctk.CTkButton(
            ctl_frame,
            text="重置",
            font=Theme.font_body(),
            fg_color=Theme.BG_PILL,
            text_color=Theme.TEXT_SECONDARY,
            hover_color=Theme.BORDER,
            width=70,
            height=44,
            corner_radius=Theme.RADIUS_PILL,
            command=self._reset_timer
        )
        self.reset_btn.pack(side="left", padx=8)

        # 两套组件化界面共用入口；保存目标不会中断当前计时。
        goal_box = ctk.CTkFrame(timer_card, fg_color="transparent")
        goal_box.pack(fill="x", padx=18, pady=(0, 8))
        ctk.CTkLabel(goal_box, text="每日目标(分钟)", font=Theme.font_caption(),
                     text_color=Theme.TEXT_SECONDARY).pack(side="left", padx=(0, 8))
        self.goal_entry = ctk.CTkEntry(
            goal_box, width=90, height=30, placeholder_text="如 120",
            fg_color=Theme.BG_INPUT, border_color=Theme.BORDER,
            text_color=Theme.TEXT_PRIMARY, font=Theme.font_body())
        self.goal_entry.pack(side="left")
        goal = (self.data_store.get("settings") or {}).get("study_goal_minutes")
        if (isinstance(goal, (int, float)) and not isinstance(goal, bool)
                and math.isfinite(goal) and goal > 0):
            self.goal_entry.insert(0, str(int(goal)))
        ctk.CTkButton(
            goal_box, text="保存目标", width=80, height=30,
            fg_color=Theme.ACCENT, hover_color=Theme.ACCENT_HOVER,
            command=self._save_goal).pack(side="left", padx=(8, 0))
        self.goal_entry.bind("<Return>", lambda _event: self._save_goal())
        self.goal_status = ctk.CTkLabel(
            timer_card, text="留空保存可清除目标", font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED)
        self.goal_status.pack(pady=(0, 6))

        # 每日名言
        quote = data_api.get_quote() or "自律不是束缚，而是自由的地基。"
        q_label = ctk.CTkLabel(
            timer_card,
            text=f"“ {quote} ”",
            font=Theme.font_caption(),
            text_color=Theme.TEXT_MUTED,
            wraplength=340
        )
        q_label.pack(padx=16, pady=16)

        # ── 2. 右侧今日时间段分段流水卡片 ──
        log_card = ctk.CTkFrame(
            self,
            fg_color=Theme.BG_CARD,
            corner_radius=Theme.RADIUS_CARD,
            border_width=1,
            border_color=Theme.BORDER
        )
        log_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=0)
        log_card.grid_rowconfigure(1, weight=1)
        log_card.grid_columnconfigure(0, weight=1)

        log_header = ctk.CTkFrame(log_card, fg_color="transparent")
        log_header.grid(row=0, column=0, sticky="ew", padx=16, pady=16)
        log_header.grid_columnconfigure(0, weight=1)
        log_header.grid_columnconfigure(1, weight=1)
        title_row = ctk.CTkFrame(log_header, fg_color="transparent")
        title_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))

        lh_title = ctk.CTkLabel(
            title_row,
            text="学习时间线",
            font=Theme.font_bold(),
            text_color=Theme.TEXT_PRIMARY
        )
        lh_title.pack(side="left")

        # 段数计数
        segs = data_api.get_study_log(self.data_store, self.current_date)
        self.seg_cnt_lbl = ctk.CTkLabel(
            title_row,
            text=f"{len(segs)} 个专注段",
            font=Theme.font_caption(),
            text_color=Theme.INFO,
            fg_color=Theme.INFO_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        self.seg_cnt_lbl.pack(side="right")

        # 本周番茄计数徽章(与统计页同口径:周一至今,完成且「🍅 专注」开头)
        self.week_pomo_lbl = ctk.CTkLabel(
            log_header,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.SUCCESS,
            fg_color=Theme.SUCCESS_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        self.week_pomo_lbl.configure(wraplength=118)
        self.week_pomo_lbl.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=3)
        self._paint_week_pomo()

        # 连续学习天数徽章(study_time>0 记 1 天,今天没学宽容从昨天起算)
        self.streak_lbl = ctk.CTkLabel(
            log_header,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.WARNING,
            fg_color=Theme.WARNING_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        self.streak_lbl.configure(wraplength=118)
        self.streak_lbl.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=3)
        self._paint_streak()

        # 本周学习分钟徽章(与统计页同口径:周一至今 study_time 秒汇总)
        self.week_study_lbl = ctk.CTkLabel(
            log_header,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.INFO,
            fg_color=Theme.INFO_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        self.week_study_lbl.configure(wraplength=118)
        self.week_study_lbl.grid(row=2, column=0, sticky="ew", padx=(0, 4), pady=3)
        self._paint_week_study()

        # 今日学习目标进度徽章(settings.study_goal_minutes 有值才显示;
        # 左侧支持直接设置；与经典版使用同一 settings 键)
        self.goal_lbl = ctk.CTkLabel(
            log_header,
            text="",
            font=Theme.font_caption(),
            text_color=Theme.ACCENT,
            fg_color=Theme.ACCENT_BG,
            corner_radius=Theme.RADIUS_PILL,
            padx=8,
            pady=2
        )
        self.goal_lbl.configure(wraplength=118)
        self.goal_lbl.grid(row=2, column=1, sticky="ew", padx=(4, 0), pady=3)
        self._paint_today_goal()

        self.log_scroll = ctk.CTkScrollableFrame(log_card, fg_color="transparent")
        self.log_scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 14))
        self._render_study_log()


    def _remember_subject(self, value):
        """会话级记住最近一次选择的学科(存宿主窗口属性,不落数据)。"""
        host = self.winfo_toplevel()
        running=self.is_running
        if running:
            self._pause_timer()
        if self._pending_seconds() > 0:
            self._record_session(finalize_activity=False)
        self._active_subject_name=value
        if running:
            self._start_timer()
        try:
            host._last_focus_subject = value
        except Exception:
            pass

    def _paint_week_pomo(self):
        """番茄计数:今日 M · 本周 N 次(周一至今,done 且「🍅 专注」开头,
        与统计页同口径;今日按当前查看日期计)。"""
        try:
            today = dt.date.today()
            monday = today - dt.timedelta(days=today.weekday())
            n = 0
            today_n = 0
            for d, day_dict in (self.data_store.get("days") or {}).items():
                if str(d) < monday.isoformat() or str(d) > today.isoformat():
                    continue
                for tasks in day_dict.values():
                    for t in tasks or []:
                        if (t or {}).get("done") and str(
                                t.get("text", "")).startswith("🍅 专注"):
                            n += 1
                            if str(d) == str(self.current_date):
                                today_n += 1
            txt = ""
            if n:
                txt = f"🍅 今日 {today_n} · 本周 {n} 次"
            self.week_pomo_lbl.configure(text=txt)
        except Exception:
            self.week_pomo_lbl.configure(text="")

    def _paint_week_study(self):
        """本周学习分钟徽章:周一至今 study_time 秒汇总(core 同口径)。"""
        try:
            mins = round(data_api.week_study_seconds(self.data_store) / 60)
            txt = ""
            if mins >= 60:
                h, m = divmod(mins, 60)
                txt = f"📖 本周学习 {h} 小时" + (f" {m} 分钟" if m else "")
            elif mins > 0:
                txt = f"📖 本周学习 {mins} 分钟"
            self.week_study_lbl.configure(text=txt)
        except Exception:
            self.week_study_lbl.configure(text="")

    def _paint_streak(self):
        """连续学习天数徽章:study_time>0 记 1 天,今天没学宽容从昨天起算。
        里程碑轻游戏化(7/14/30 天 💪/🌟/👑 并转琥珀金,Forest 同款思路)。"""
        try:
            n = data_api.study_streak(self.data_store)
            if n < 1:
                self.streak_lbl.configure(text="")
                return
            extra, color = "", Theme.WARNING
            if n >= 30:
                extra, color = " 👑", ("#B45309", "#FBBF24")
            elif n >= 14:
                extra, color = " 🌟", ("#B45309", "#FBBF24")
            elif n >= 7:
                extra, color = " 💪", ("#B45309", "#FBBF24")
            self.streak_lbl.configure(text=f"🔥 连续学习 {n} 天{extra}",
                                      text_color=color)
        except Exception:
            self.streak_lbl.configure(text="")

    def _paint_today_goal(self):
        """今日学习目标进度:settings.study_goal_minutes(分钟)>0 才显示;
        达标换 ✅。按当前查看日期计。"""
        try:
            goal = (self.data_store.get("settings") or {}).get(
                "study_goal_minutes")
            txt = ""
            if isinstance(goal, (int, float)) and not isinstance(
                    goal, bool) and goal > 0:
                done_min = data_api.study_view_seconds(
                    self.data_store, str(self.current_date)) // 60
                mark = "✅" if done_min >= goal else "🎯"
                day_word = "今日" if self.current_date == dt.date.today().isoformat() else "本日"
                txt = f"{mark} {day_word} {done_min}/{int(goal)} 分钟"
            self.goal_lbl.configure(text=txt)
        except Exception:
            self.goal_lbl.configure(text="")

    def _save_goal(self):
        raw = self.goal_entry.get().strip()
        if raw and (not raw.isascii() or not raw.isdigit()
                    or len(raw) > 4 or not 1 <= int(raw) <= 1440):
            self.goal_status.configure(text="请输入 1～1440 的整数分钟数，留空可清除",
                                       text_color=Theme.DANGER)
            return
        settings = self.data_store.setdefault("settings", {})
        previous = settings.get("study_goal_minutes")
        if raw:
            settings["study_goal_minutes"] = int(raw)
        else:
            settings.pop("study_goal_minutes", None)
        try:
            data_api.save_data(self.data_store)
        except OSError:
            if previous is None:
                settings.pop("study_goal_minutes", None)
            else:
                settings["study_goal_minutes"] = previous
            self.goal_status.configure(text="保存失败，请稍后重试", text_color=Theme.DANGER)
            return
        self._paint_today_goal()
        self.goal_status.configure(text="目标已保存" if raw else "目标已清除",
                                   text_color=Theme.SUCCESS)

    def _render_study_log(self):
        for w in self.log_scroll.winfo_children():
            w.destroy()

        segs = data_api.get_study_log(self.data_store, self.current_date)
        self.seg_cnt_lbl.configure(text=f"{len(segs)} 个专注段")
        self._paint_week_pomo()
        self._paint_week_study()
        self._paint_streak()
        self._paint_today_goal()
        for badge in (self.week_pomo_lbl, self.streak_lbl,
                      self.week_study_lbl, self.goal_lbl):
            if badge.cget("text"):
                badge.grid()
            else:
                badge.grid_remove()

        if not segs:
            lbl = ctk.CTkLabel(
                self.log_scroll,
                text="这天还没有专注记录\n开始一段专注，按实际日期自动归档",
                font=Theme.font_caption(),
                text_color=Theme.TEXT_MUTED,
                wraplength=220
            )
            lbl.pack(pady=40)
            return

        sec_dict = {s["key"]: s["name"] for s in self.data_store.get("sections", [])}

        for s in segs:
            start = s.get("start", "--:--")
            end = s.get("end", "--:--")
            k = s.get("key", "")
            k_name = sec_dict.get(k, "综合学习")

            # 计算时长
            dur_mins = 0
            try:
                sh, sm = map(int, start.split(":"))
                eh, em = map(int, end.split(":"))
                diff = (eh * 60 + em) - (sh * 60 + sm)
                if diff < 0:
                    diff += 24 * 60
                dur_mins = diff
            except Exception:
                pass

            item = ctk.CTkFrame(self.log_scroll, fg_color=Theme.BG_INPUT, corner_radius=Theme.RADIUS_BUTTON, height=40)
            item.pack(fill="x", pady=3)

            t_lbl = ctk.CTkLabel(
                item,
                text=f"{start} - {end}",
                font=Theme.font_body(),
                text_color=Theme.TEXT_PRIMARY
            )
            t_lbl.pack(side="left", padx=10)

            k_badge = ctk.CTkLabel(
                item,
                text=k_name,
                font=Theme.font_caption(),
                text_color=Theme.ACCENT,
                fg_color=Theme.ACCENT_BG,
                corner_radius=Theme.RADIUS_PILL,
                padx=6,
                pady=1
            )
            k_badge.pack(side="left", padx=4)

            if dur_mins > 0:
                d_lbl = ctk.CTkLabel(
                    item,
                    text=f"{dur_mins} 分钟",
                    font=Theme.font_caption(),
                    text_color=Theme.SUCCESS
                )
                d_lbl.pack(side="right", padx=10)

    def _on_mode_change(self, value):
        self._pause_timer()
        try:
            self.winfo_toplevel()._last_focus_mode = value
        except Exception:
            pass
        if self._pending_seconds() > 0:
            self._record_session()
        self._reset_timer()
        self._clear_break_hint()
        if "番茄" in value:
            self.duration_box.pack(pady=(0,8),before=self.subject_dropdown.master)
            self.mode = "pomodoro"
            self.pomo_remaining_seconds = self.pomo_target_seconds
            self._update_display(self.pomo_remaining_seconds)
        else:
            self.duration_box.pack_forget()
            self.mode = "stopwatch"
            self._update_display(self.seconds)

    def _change_duration(self,value):
        minutes=int(value.split()[0])
        if minutes not in (5,15,25,50,90):
            return
        self.settle_pending()
        self.pomo_target_seconds=minutes*60
        self.pomo_remaining_seconds=self.pomo_target_seconds
        self.data_store.setdefault('settings',{})['focus_minutes']=minutes
        data_api.save_data(self.data_store)
        if self.mode=='pomodoro':
            self._update_display(self.pomo_remaining_seconds)

    def _toggle_timer(self):
        if self.is_running:
            self._pause_timer()
        else:
            self._start_timer()

    def _start_timer(self):
        if self.is_running:
            return
        # 两处计时共用学习总时长，切换入口先结算旧计时，避免重复累计。
        host = self.winfo_toplevel()
        if getattr(host, "study_running", False):
            host._toggle_study_timer()
        self.checkpoint_day()
        self._active_subject_name=self.subject_dropdown.get()
        self._clear_break_hint()
        self.is_running = True
        self._last_clock = time.monotonic()
        self._run_start_dt = dt.datetime.now()
        self._run_logged_seconds = 0
        self._session_day = self._run_start_dt.date().isoformat()
        if not self.session_start_hm:
            self.session_start_hm = dt.datetime.now().strftime("%H:%M")
        self.start_btn.configure(
            text="⏸  暂停",
            fg_color=Theme.WARNING,
            hover_color=Theme.WARNING_BG
        )
        self._tick()

    def pause_and_checkpoint(self):
        """让出全局计时入口：保存已学时间，保留活动草稿与番茄余时。"""
        self._pause_timer()
        if self._pending_seconds() > 0:
            self._record_session(finalize_activity=False)

    def _pause_timer(self):
        self._sync_elapsed()
        self.is_running = False
        self._last_clock = None
        if self._timer_job:
            self.after_cancel(self._timer_job)
            self._timer_job = None
        self.start_btn.configure(
            text="▶  继续",
            fg_color=Theme.ACCENT,
            hover_color=Theme.ACCENT_HOVER
        )

    def _reset_timer(self):
        self._pause_timer()
        self.start_btn.configure(text="▶  开始专注")
        self.seconds = 0
        self._clock_fraction = 0.0
        self._accounted_seconds = 0
        self._pending_spans = []
        self._run_start_dt = None
        self._run_logged_seconds = 0
        self.session_start_hm = None
        if self.mode == "pomodoro":
            self.pomo_remaining_seconds = self.pomo_target_seconds
            self._update_display(self.pomo_remaining_seconds)
        else:
            self._update_display(0)

    def _show_break_hint(self):
        """番茄归零后的休息倒计时:内联横幅逐秒倒数 5 分钟,归零提示开下一轮;
        再次开始专注/切模式即清除(切页销毁安全,after 回调带 winfo_exists 守卫)。"""
        self._clear_break_hint()
        self._break_remaining = 300
        self.break_lbl.configure(text="🍵 番茄完成!建议休息 5 分钟,起来走走")
        self._break_job = self.after(1000, self._break_tick)

    def _break_tick(self):
        if not self.winfo_exists():
            return  # 视图已销毁:不得再触碰子控件
        self._break_remaining -= 1
        if self._break_remaining <= 0:
            self.break_lbl.configure(text="☕ 休息结束,开始下一轮吧")
            self._break_job = None
            return
        m, s = divmod(self._break_remaining, 60)
        self.break_lbl.configure(text=f"🍵 休息中 {m:02d}:{s:02d}(番茄已完成)")
        self._break_job = self.after(1000, self._break_tick)

    def _clear_break_hint(self):
        if self._break_job:
            try:
                self.after_cancel(self._break_job)
            except Exception:
                pass
            self._break_job = None
        self._break_remaining = 0
        if self.winfo_exists():
            self.break_lbl.configure(text="")

    def _sync_elapsed(self):
        """按单调时钟结清经过的秒数，保留小数；暂停时间不计入。"""
        if not self.is_running or self._last_clock is None:
            return
        now = time.monotonic()
        gap = max(0.0, now - self._last_clock)
        self._last_clock = now
        if gap > data_api.STUDY_GAP_LIMIT:
            self._run_start_dt = dt.datetime.now()
            self._run_logged_seconds = 0
            return  # 与主窗一致：休眠或长时间挂起的断档不计作学习
        elapsed = gap + self._clock_fraction
        whole = int(elapsed)
        self._clock_fraction = elapsed - whole
        if self.mode == "pomodoro":
            whole = min(whole, self.pomo_remaining_seconds)
        if whole and self._run_start_dt is not None:
            start = self._run_start_dt + dt.timedelta(seconds=self._run_logged_seconds)
            if (self._pending_spans and self._pending_spans[-1][0]
                    + dt.timedelta(seconds=self._pending_spans[-1][1]) == start):
                prior, duration = self._pending_spans[-1]
                self._pending_spans[-1] = (prior, duration + whole)
            else:
                self._pending_spans.append((start, whole))
            self._run_logged_seconds += whole
        if self.mode == "stopwatch":
            self.seconds += whole
            self._update_display(self.seconds)
        else:
            self.pomo_remaining_seconds = max(0, self.pomo_remaining_seconds - whole)
            self._update_display(self.pomo_remaining_seconds)

    def _tick(self):
        if not self.is_running:
            return
        if not self.winfo_exists():
            return  # 视图已被切页销毁:已排的 after 回调不得再触碰子控件

        self._timer_job = None
        try:
            self._sync_elapsed()
            self.checkpoint_day()
            self._flush_pending_save()
            if self.mode == "pomodoro" and self.pomo_remaining_seconds <= 0:
                self._pause_timer()
                self._show_break_hint()
                self._finish_session()
        finally:
            # 网盘短暂占用文件时，异常不能同时终止专注节拍。
            if self.is_running and self.winfo_exists():
                self._timer_job = self.after(1000, self._tick)

    def _update_display(self, sec_count):
        m, s = divmod(sec_count, 60)
        h, m = divmod(m, 60)
        self.display_lbl.configure(text=f"{h:02d}:{m:02d}:{s:02d}")

    def _pending_seconds(self):
        total = self.seconds if self.mode == "stopwatch" else (self.pomo_target_seconds - self.pomo_remaining_seconds)
        return max(0, total - self._accounted_seconds)

    def pending_for_date(self, date, now=None):
        now = now or dt.datetime.now()
        if date > now.date().isoformat():
            return 0
        spans = list(self._pending_spans)
        # GUI 尚未刷出的不到一个节拍也仅计入实际发生日。
        if self.is_running and self._last_clock is not None:
            gap = max(0, time.monotonic() - self._last_clock)
            if gap <= data_api.STUDY_GAP_LIMIT:
                seconds = int(gap + self._clock_fraction)
                if self.mode == "pomodoro":
                    seconds = min(seconds, self.pomo_remaining_seconds)
                if seconds:
                    spans.append((now - dt.timedelta(seconds=seconds), seconds))
        return sum(data_api.study_view_seconds({}, date, now=now,
                                              start_dt=start, elapsed=seconds)
                   for start, seconds in spans)

    def checkpoint_day(self):
        today = dt.date.today().isoformat()
        if self._session_day != today:
            self._sync_elapsed()
            if self._pending_seconds() > 0:
                self._record_session(finalize_activity=False)
            self._session_day = today

    def _record_session(self, finalize_activity=True):
        """记录时间段流水与活动任务并落盘。返回 (logged_sec, sec_key, chosen_name)。"""
        logged_sec = self._pending_seconds()
        chosen_name = self._active_subject_name or self.subject_dropdown.get()
        sec_key = None
        for s in self.data_store.get("sections", []):
            if s.get("name") == chosen_name:
                sec_key = s.get("key")
                break

        # 自己持有实际运行区间并归账；窗口回调仅刷新，不能再按浏览日记账。
        now = dt.datetime.now()
        spans = list(self._pending_spans)
        untracked = logged_sec - sum(seconds for _, seconds in spans)
        if untracked > 0:  # 兼容旧状态/测试构造的已暂停会话
            spans.append((now - dt.timedelta(seconds=untracked), untracked))
        start_hm = self.session_start_hm or now.strftime("%H:%M")
        for start, seconds in spans:
            data_api.add_study_span(self.data_store, start, seconds)
            data_api.add_study_span_key(self.data_store, start, seconds, sec_key)
            cursor = start
            for iso, duration in data_api._iter_span_days(start, seconds):
                end = cursor + dt.timedelta(seconds=duration)
                end_hm = end.strftime("%H:%M") if end.date() == cursor.date() else "23:59"
                data_api.add_study_segment(self.data_store, iso, cursor.strftime("%H:%M"), end_hm, sec_key)
                cursor = end

        # 若填写了活动内容，自动记录完成态任务
        act_text = self.act_entry.get().strip()
        if finalize_activity and not act_text and self.mode == "pomodoro" and self.pomo_remaining_seconds == 0:
            act_text = f"{self.pomo_target_seconds // 60} 分钟"
        if finalize_activity and act_text and sec_key:
            prefix = "🍅 专注: " if self.mode == "pomodoro" else "⏱️ 专注: "
            data_api.add_done_task(self.data_store, now.date().isoformat(), sec_key, f"{prefix}{act_text}", start_at=start_hm)
            self.act_entry.delete(0, "end")

        self._accounted_seconds += logged_sec
        self._pending_spans = []
        self.session_start_hm = now.strftime("%H:%M")
        self._save_pending = True
        self._flush_pending_save()
        self._render_study_log()
        return (logged_sec, sec_key, chosen_name)

    def _flush_pending_save(self):
        if self._save_pending:
            data_api.save_data(self.data_store)
            self._save_pending = False

    def _finish_session(self, notify=True):
        self._pause_timer()
        # 已在跨日或切换计时入口时保存的会话，仍可正常结清活动内容。
        has_activity = self._accounted_seconds > 0 and self.act_entry.get().strip()
        info = self._record_session() if self._pending_seconds() > 0 or has_activity else None
        self._flush_pending_save()
        # 回调可能切页并销毁当前组件：必须先清零，避免重入 settle 重复记账。
        self._reset_timer()
        if info and notify and self.on_study_session_completed:
            self.on_study_session_completed(*info)

    def settle_pending(self):
        """切页销毁前静默结算未落盘会话(2026-09-25:此前计时中切 tab 会整段丢弃)。

        只落数据(段流水/活动任务),不触发 on_study_session_completed——那个回调
        会强制跳回看板页,覆盖用户所选标签;时长由本组件按实际区间归账。
        返回 (logged_sec, sec_key, chosen_name, current_date);无未结算时间返回 None。"""
        self._pause_timer()
        has_activity = self._accounted_seconds > 0 and self.act_entry.get().strip()
        if self._pending_seconds() <= 0 and not has_activity:
            self._flush_pending_save()
            return None
        info = self._record_session()
        self._reset_timer()
        return (*info, self.current_date)

    def destroy(self):
        # 宿主负责结算，此处仅撤销本控件的回调，避免销毁后的 Tcl 错误。
        for name in ("_timer_job", "_break_job"):
            job = getattr(self, name, None)
            if job:
                try:
                    self.after_cancel(job)
                except Exception:
                    pass
                setattr(self, name, None)
        super().destroy()
