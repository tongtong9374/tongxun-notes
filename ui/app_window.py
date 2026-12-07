# -*- coding: utf-8 -*-
"""全新现代化主窗口控制器 (MainWindow Coordinator)
彻底推翻旧版 UI，全面接管 100% 考研业务功能（看板/目标/月历/日程/专注/复盘/作息/统计/AI）。
支持主题 A (Claude 陶土) 与默认现代主题自由切换、桌面透明便签、回收站与智能数据流。
"""
import datetime as dt
import os
import time
from ui import study_daily
import customtkinter as ctk

from ui.theme import Theme
from ui import theme_facade
from ui.components.confetti import ConfettiBurst
from ui.components.ach_banner import AchievementBanner
from core import data as data_api
from core import importer as importer_api

# 视图组件
from ui.components.sidebar import Sidebar
from ui.components.header import Header
from ui.components.task_board import TaskBoard
from ui.components.schedule_view import ScheduleView
from ui.components.focus_widget import FocusWidget
from ui.components.stats_view import StatsView
from ui.components.major_view import MajorView
from ui.components.calendar_view import CalendarView
from ui.components.diary_view import DiaryView
from ui.components.sleep_view import SleepView
from ui.components.ai_assistant_view import AIAssistantView
from ui.components.float_window import FloatStickyWindow
from ui.components.dialogs.trash_dialog import TrashDialog
from ui.components.dialogs.cloud_dialog import CloudDialog
from ui.components.dialogs.reminder_dialog import ReminderDialog
from ui.components.dialogs.reminder_settings_dialog import ReminderSettingsDialog
from ui.components.dialogs.routine_dialog import RoutineDialog
from ui.components.countdown_widget import CountdownWidget
from ui.components.dialogs.color_settings_dialog import ColorSettingsDialog
from ui.ai_settings_dialog import AISettingsDialog

from ui.workspace_tools import ModernToolsMixin

class MainWindow(ModernToolsMixin, ctk.CTk):
    def destroy(self):
        view = getattr(self, "active_view", None)
        if hasattr(view, "settle_pending"):
            view.settle_pending()
        if getattr(self, "study_running", False):
            study_daily.checkpoint(self)
            self.study_running = False
            self._flush_seg()
        self._close_tools_panels()
        # 同一进程重建窗口时，不让已销毁控件的周期回调遗留到新窗口。
        try:
            for aid in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", str(aid))
        except Exception:
            pass
        super().destroy()

    def __init__(self, data=None, mode="modern2"):
        super().__init__()
        self.workspace_mode = mode
        theme_facade.set_mode(mode)  # 合并组件经门面取主题(组件树合一)

        # 1. 隔离测试数据加载
        self.data_store = data if data is not None else data_api.load_data()
        self._init_full_tools()
        self.current_date = dt.date.today().isoformat()
        self.current_tab = "board"
        self.filter_keyword = ""

        # 2. 检查与应用持久化主题配置 (尊重用户原本的主题设定)
        saved_theme = self.data_store.get("settings", {}).get("theme_name", "水泥工业")
        Theme.set_theme(saved_theme)
        Theme.FONT_FAMILY = self.data_store.get("settings", {}).get("font_family") or "Microsoft YaHei UI"

        # 幂等补入每日例行任务
        data_api.ensure_daily_routine(self.data_store, self.current_date)

        # 3. 窗口基础设置
        self.title(f"潼讯便签 2.0 · 融合工作区 (v{data_api.APP_VERSION})")
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        w = min(1240, max(screen_w - 80, 1000))
        h = min(820, max(screen_h - 100, 700))
        self.geometry(f"{w}x{h}")
        self.minsize(980, 680)

        # 外观模式设置
        self.appearance_mode = self.data_store.get("settings", {}).get("appearance_mode") or Theme.THEMES_PALETTES.get(Theme.current_theme, {}).get("mode", "light")
        ctk.set_appearance_mode(self.appearance_mode)
        self.configure(fg_color=Theme.BG_ROOT)

        # 4. 学习秒表计时器状态
        self.study_running = False
        self.study_start_timestamp = None
        self.study_accumulated_seconds = data_api.get_study_seconds(self.data_store, self.current_date)
        self._study_timer_job = None
        self.float_win = None
        self.protocol('WM_DELETE_WINDOW', self.hide_to_float)

        # 5. 搭建主布局与生命周期
        self._setup_layout()
        self._auto_backup()
        self._update_header_progress()
        self._schedule_study_tick()

        # 6. 跨零点看门狗:modern2 原本没有翻日机制,挂机过 0 点后新增/勾选
        #    会误记到昨天(classic 的 _midnight_watch 同款保护,2026-09-25 补齐)
        self._auto_today = True
        self.after(30000, self._midnight_watch)

    def _setup_layout(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)

        # 左侧导航栏 (9 大工作台 + 快捷工具)
        self.sidebar = Sidebar(
            self,
            on_navigate=self._on_navigate,
            on_toggle_mode=self._toggle_appearance_mode,
            on_change_theme=self._handle_change_theme,
            on_open_float=self._handle_open_float,
            on_open_trash=self._handle_open_trash,
            on_open_cloud=self._handle_open_cloud,
            on_open_color_settings=self._handle_open_color_settings,
            on_open_reminders=self._handle_open_reminder_settings,
            on_open_routine=self._handle_open_routine,
            on_switch_classic=self._switch_classic,
            on_open_tools=self._open_full_tools,
            on_add_section=self.add_section,
            workspace_mode=self.workspace_mode
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")

        # 右侧主内容区域
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.grid(row=0, column=1, sticky="nsew", padx=16, pady=16)
        self.content_area.grid_rowconfigure(1, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        # 顶部 Header 状态栏
        self.header = Header(
            self.content_area,
            current_date=self.current_date,
            on_date_change=self._on_date_changed,
            on_toggle_timer=self._toggle_study_timer,
            on_study_key=self._open_study_key_menu,
            on_activity=self._open_activity,
            on_filter_change=self._on_filter_changed
        )
        self.header.grid(row=0, column=0, sticky="ew", pady=(0, 12))

        # 主视图容器
        self.view_container = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.view_container.grid(row=1, column=0, sticky="nsew")
        self.view_container.grid_rowconfigure(0, weight=1)
        self.view_container.grid_columnconfigure(0, weight=1)

        self.active_view = None
        self._render_current_tab()

        # 提醒后台轮询器 (每 15 秒检查一次,到点弹 ReminderDialog,每条每日至多一次)
        # 切主题会整窗重建(_handle_change_theme → _setup_layout):去重表与轮询
        # 任务只在首次建立——重复排会叠出多条永久轮询,清空已弹记录还会让同一
        # 提醒当天重复弹(2026-09-25 修复)
        if getattr(self, "_reminder_job", None) is None:
            self._rem_fired = {}
            self._daily_fired = None
            self._reminder_job = self.after(15000, self._check_reminders)

        # 桌面倒计时挂件(夜班2 dev35):按开关恢复
        self.cdw = None
        if (self.data_store.get("settings") or {}).get("cdw_on"):
            try:
                self.cdw = CountdownWidget(self)
            except Exception:
                self.cdw = None

        # 桌面北京时间透明悬浮挂件(置于最底层):按开关恢复
        self.desktop_clock = None
        if (self.data_store.get("settings") or {}).get("desktop_clock_on"):
            try:
                from ui.components.desktop_clock import DesktopClockWidget
                self.desktop_clock = DesktopClockWidget(self, self.data_store)
            except Exception:
                self.desktop_clock = None


    def _render_current_tab(self):
        if self.active_view:
            # 专注页计时中切走:静默结算未落盘会话(段流水+时长归账),不再整段
            # 丢弃;settle 不触发 on_study_session_completed,以免强制跳回看板页
            # 覆盖用户所选标签(2026-09-25 决策落地:静默结算)
            if isinstance(self.active_view, FocusWidget):
                self.active_view.settle_pending()
            self.active_view.destroy()

        if self.current_tab == "board":
            self.active_view = TaskBoard(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_add_task=self._handle_add_task,
                on_toggle_task=self._handle_toggle_task,
                on_delete_task=self._handle_delete_task,
                on_postpone_task=self._handle_postpone_task,
                on_pin_task=self._handle_pin_task,
                on_due_task=self._handle_due_task,
                on_carry_yesterday=self._handle_carry_yesterday,
                on_copy_day_text=self._handle_copy_day_text,
                on_import_table=self._import_table,
                on_export_excel=self._export_excel,
                on_change_color=self._handle_change_section_color,
                on_open_color_settings=self._handle_open_color_settings,
                on_section_menu=self._open_section_menu,
                on_item_menu=self._open_item_menu,
                on_edit_task=self._edit_item_text,
                on_recurring_task=self._handle_recurring_task,
                filter_keyword=self.filter_keyword
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")
            self._update_header_progress()

        elif self.current_tab == "major":
            self.active_view = MajorView(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_data_changed=self._handle_data_changed,
                on_transfer_to_board=self._handle_transfer_major_to_board
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "calendar":
            self.active_view = CalendarView(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_select_date=self._on_date_changed
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "schedule":
            self.active_view = ScheduleView(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_toggle_schedule=self._handle_toggle_schedule,
                on_add_schedule=self._handle_add_schedule,
                on_delete_schedule=self._handle_delete_schedule
                , on_manage=lambda: self._open_schedule_editor()
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "focus":
            self.active_view = FocusWidget(
                self.view_container,
                data_store=self.data_store,
                on_study_session_completed=self._handle_study_session_completed,
                current_date=self.current_date
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "diary":
            self.active_view = DiaryView(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_data_changed=self._handle_data_changed
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "sleep":
            self.active_view = SleepView(
                self.view_container,
                data_store=self.data_store,
                current_date=self.current_date,
                on_data_changed=self._handle_data_changed
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "stats":
            self.active_view = StatsView(
                self.view_container,
                data_store=self.data_store
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        elif self.current_tab == "ai":
            self.active_view = AIAssistantView(
                self.view_container,
                data_store=self.data_store,
                on_open_settings=self._handle_open_ai_settings,
                on_task_created=self._handle_ai_task_created
            )
            self.active_view.grid(row=0, column=0, sticky="nsew")

        self.after_idle(self.refresh_bg)

    def _on_navigate(self, tab_key):
        if tab_key not in self.sidebar._buttons:
            return
        self.current_tab = tab_key
        self.sidebar.current_tab = tab_key
        self.sidebar._highlight_active_tab()
        self._render_current_tab()

    def _toggle_appearance_mode(self):
        self.appearance_mode = "dark" if self.appearance_mode == "light" else "light"
        ctk.set_appearance_mode(self.appearance_mode)
        self.data_store.setdefault("settings", {})["appearance_mode"] = self.appearance_mode
        data_api.save_data(self.data_store)

    def _handle_change_theme(self, theme_key):
        # 主题重建也会销毁专注页；先结算，避免未保存的学习时间直接消失。
        view = getattr(self, "active_view", None)
        if hasattr(view, "settle_pending"):
            view.settle_pending()
        self.active_view = None
        Theme.set_theme(theme_key)
        self.data_store.setdefault("settings", {})["theme_name"] = theme_key
        data_api.save_data(self.data_store)

        # 重建整窗渲染以全面应用新主题调色
        for widget in self.winfo_children():
            widget.destroy()
        self.configure(fg_color=Theme.BG_ROOT)
        self._setup_layout()
        self.sidebar.current_tab = self.current_tab
        self.sidebar._highlight_active_tab()
        if self.filter_keyword:
            self.header.search_entry.insert(0, self.filter_keyword)
            self.header._filter_sent = self.filter_keyword
        self._update_header_progress()
        self._update_timer_pill()

    def _on_date_changed(self, new_date):
        self.current_date = new_date
        self.header.current_date = new_date
        # 手动翻看历史/未来日期时不被看门狗拉回;翻回今天则恢复自动跟随
        self._auto_today = (new_date == dt.date.today().isoformat())
        self.study_accumulated_seconds = data_api.get_study_seconds(self.data_store, self.current_date)
        self.header.date_label.configure(text=self.header._format_date_text(new_date))
        self._render_current_tab()
        self._update_timer_pill()

    def _on_filter_changed(self, keyword):
        self.filter_keyword = keyword
        if self.current_tab == "board":
            self._render_current_tab()

    def _update_header_progress(self):
        tot, done = data_api.day_stats(self.data_store, self.current_date)
        self.header.update_progress(done, tot)
        # 任务栏标题也带上今日进度(一眼可见,不点开主窗)
        day_label = "今日" if self.current_date == dt.date.today().isoformat() else self.current_date
        mode_name='基米工作区' if self.workspace_mode=='jimi' else '现代工作区'
        self.title(f"潼讯便签 2.0 · {mode_name} · {day_label} {done}/{tot}")

    # 任务操作
    def _handle_add_task(self, sec_key, text, est=None):
        # 三代对齐:支持 @分类/#HH:MM/` *`置顶/`~分钟`预估(与 classic 同语法)
        p = data_api.parse_task_input(
            text, self.data_store.get("sections") or [], sec_key)
        if not p["text"]:
            return
        data_api.add_task(self.data_store, self.current_date, p["key"], p["text"])
        tasks = (self.data_store.get("days", {}).get(self.current_date, {}).get(p["key"]) or [])
        if tasks:
            t = tasks[-1]
            if p["due"]:
                t["due"] = p["due"]
            if p["pinned"]:
                t["pinned"] = True
            eff_est = est or p["est"]
            if eff_est:
                t["est"] = eff_est
        data_api.save_data(self.data_store)
        self._render_current_tab()

    def _handle_toggle_task(self, sec_key, item_or_index, new_val=None, date=None):
        d = date or self.current_date  # 悬浮窗等外部调用可显式指定日期
        was_done = item_or_index.get('done',False) if isinstance(item_or_index,dict) else False
        if isinstance(item_or_index, dict) and item_or_index.get("kind") == "schedule":
            data_api.toggle_schedule(self.data_store, item_or_index["sid"], d)
        elif isinstance(item_or_index, dict) and "idx" in item_or_index:
            data_api.toggle_task(self.data_store, d, sec_key, item_or_index["idx"])
        elif isinstance(item_or_index, int):
            data_api.toggle_task(self.data_store, d, sec_key, item_or_index)
        data_api.save_data(self.data_store)
        self._render_current_tab()
        self._check_celebrate()  # 当天全部完成 → 撒彩带(三代同口径,夜班2 dev25)
        if not was_done:
            from core import sound
            sound.play_done(self.data_store)
        self._check_achievements()  # 新成就 → 顶部横幅(非模态,夜班2 dev26)

    def _check_achievements(self):
        """新达成的成就弹一次横幅(settings.ach_toasted 记录已提醒,core 共享)。"""
        newly = data_api.new_achievements(self.data_store)
        if not newly:
            return
        data_api.mark_achievements_toasted(self.data_store, [a[0] for a in newly])
        data_api.save_data(self.data_store)
        try:
            AchievementBanner(self, [f"{a[1]} {a[2]} — {a[3]}" for a in newly])
        except Exception:
            pass
        if self.float_win and self.float_win.winfo_exists():
            self.float_win.refresh_tasks()

    def _handle_delete_task(self, sec_key, item_or_index):
        if isinstance(item_or_index, dict) and item_or_index.get("kind") == "schedule":
            sch=next((s for s in data_api.get_schedules(self.data_store) if s['id']==item_or_index['sid']),None)
            if sch:
                data_api.push_trash(self.data_store,self.current_date,sec_key,"schedule",sch)
            data_api.delete_schedule(self.data_store, item_or_index["sid"])
        else:
            idx = item_or_index["idx"] if isinstance(item_or_index, dict) else item_or_index
            tasks = (self.data_store.get("days", {}).get(self.current_date, {}).get(sec_key) or [])
            if 0 <= idx < len(tasks):
                t = tasks[idx]
                data_api.push_trash(self.data_store, self.current_date, sec_key, "task", t)
            data_api.delete_task(self.data_store, self.current_date, sec_key, idx)
        data_api.save_data(self.data_store)
        self._render_current_tab()
        if self.float_win and self.float_win.winfo_exists():
            self.float_win.refresh_tasks()

    def _handle_postpone_task(self, sec_key, item_or_index):
        if isinstance(item_or_index, dict) and item_or_index.get("kind") == "schedule":
            return
        idx = item_or_index["idx"] if isinstance(item_or_index, dict) else item_or_index
        curr_d = dt.date.fromisoformat(self.current_date)
        tom_d = (curr_d + dt.timedelta(days=1)).isoformat()
        success = data_api.move_task(self.data_store, self.current_date, tom_d, sec_key, idx)
        if success:
            data_api.save_data(self.data_store)
            self._render_current_tab()
            if self.float_win and self.float_win.winfo_exists():
                self.float_win.refresh_tasks()

    def _handle_pin_task(self, sec_key, item_or_index):
        if isinstance(item_or_index, dict) and item_or_index.get("kind") == "schedule":
            return
        idx = item_or_index["idx"] if isinstance(item_or_index, dict) else item_or_index
        tasks = (self.data_store.get("days", {}).get(self.current_date, {}).get(sec_key) or [])
        if 0 <= idx < len(tasks):
            tasks[idx]["pinned"] = not tasks[idx].get("pinned", False)
            data_api.save_data(self.data_store)
            self._render_current_tab()

    def _import_table(self):
        """导入任务表(xlsx/csv):自动识别日期/时间/分类列(core.importer,
        与 classic 同源)。"""
        from tkinter import filedialog, messagebox
        p = filedialog.askopenfilename(
            title="导入任务表(xlsx/csv)", parent=self,
            filetypes=[("表格", "*.xlsx *.xlsm *.csv"), ("所有文件", "*.*")])
        if not p:
            return
        try:
            headers, rows = importer_api.read_table(p)
            items = importer_api.normalize_import_rows(
                headers, rows, dt.date.fromisoformat(self.current_date),
                self.data_store.get("sections") or [])
        except Exception as exc:
            messagebox.showerror("导入失败", f"读取表格出错:\n{exc}", parent=self)
            return
        items = [it for it in items if it["content"]]
        if not items:
            messagebox.showinfo("导入结果", "表格里没有可导入的任务", parent=self)
            return
        if not messagebox.askyesno(
                "确认导入",
                f"识别到 {len(items)} 条任务,将导入便签(有日期列按日期分日,"
                "无分类列按关键词自动归类),继续?", parent=self):
            return
        n = data_api.apply_import_rows(self.data_store, items)
        data_api.save_data(self.data_store)
        self._render_current_tab()
        messagebox.showinfo("导入完成", f"已导入 {n} 条任务", parent=self)

    def _export_excel(self):
        """导出 Excel:长期日程清单 + 每日完成记录(core.importer 共享)。"""
        from tkinter import filedialog, messagebox
        path = filedialog.asksaveasfilename(
            title="导出 Excel", defaultextension=".xlsx",
            initialfile=f"潼讯便签_导出_{dt.date.today().isoformat()}.xlsx",
            filetypes=[("Excel 工作簿", "*.xlsx")], parent=self)
        if not path:
            return
        try:
            importer_api.export_excel(self.data_store, path)
        except Exception as exc:
            messagebox.showerror("导出失败", f"写入 Excel 出错:\n{exc}", parent=self)
            return
        if messagebox.askyesno("导出成功",
                               f"已导出到:\n{path}\n\n现在打开所在文件夹吗?",
                               parent=self):
            os.startfile(os.path.dirname(path))

    def _handle_copy_day_text(self):
        from core.workspace import day_checklist_text
        self.clipboard_clear()
        self.clipboard_append(day_checklist_text(self.data_store, self.current_date))

    # 日程与大目标
    def _handle_toggle_schedule(self, sch_id):
        schedule=next((s for s in data_api.get_schedules(self.data_store) if s['id']==sch_id),None)
        was_done=bool(schedule and data_api.is_schedule_done(schedule,self.current_date))
        data_api.toggle_schedule(self.data_store, sch_id, self.current_date)
        data_api.save_data(self.data_store)
        if not was_done:
            from core import sound
            sound.play_done(self.data_store)
        self._render_current_tab()

    def _handle_recurring_task(self, sec_key, text, frequency):
        from ui.modern_final import QuickScheduleDialog
        parsed=data_api.parse_task_input(text,self.data_store.get('sections') or [],sec_key)
        if not parsed['text']:
            return False
        result=QuickScheduleDialog(self,frequency,parsed['text']).get_result()
        if not result:
            return False
        if data_api.add_schedule_from_task(self.data_store,parsed,frequency,result['start'],result['end']) is None:
            return False
        data_api.save_data(self.data_store)
        self._render_current_tab()
        return True

    def _handle_add_schedule(self, text):
        sections=self.data_store.get('sections') or []
        if not sections:
            return
        data_api.add_schedule(self.data_store, text=text, key=sections[0]['key'], freq="daily", start=self.current_date)
        data_api.save_data(self.data_store)
        self._render_current_tab()

    def _handle_delete_schedule(self, sch_id):
        sch=next((s for s in data_api.get_schedules(self.data_store) if s['id']==sch_id),None)
        if sch:
            data_api.push_trash(self.data_store,self.current_date,sch.get('key',''),"schedule",sch)
        data_api.delete_schedule(self.data_store, sch_id)
        data_api.save_data(self.data_store)
        self._render_current_tab()

    def _handle_data_changed(self):
        data_api.save_data(self.data_store)
        self._update_header_progress()

    def _handle_transfer_major_to_board(self, item_text, target_key=None):
        sections = self.data_store.get("sections") or []
        sec_key = next((s.get("key") for s in sections
                        if s.get("key") == target_key), None)
        if not sec_key:
            sec_key = (sections or [{}])[0].get("key", "course")
        data_api.add_done_task(self.data_store, self.current_date, sec_key,
                               f"🎯 目标达成: {item_text}")
        data_api.save_data(self.data_store)

    # 学习计时与专注
    def _toggle_study_timer(self):
        if self.study_running:
            study_daily.checkpoint(self)
            self.study_running = False
            self.study_start_timestamp = None
            self._flush_seg()
        else:
            view = getattr(self, "active_view", None)
            if hasattr(view, "pause_and_checkpoint"):
                view.pause_and_checkpoint()
            self.study_running = True
            self.study_start_timestamp = time.time()
            self.study_start_dt = dt.datetime.fromtimestamp(self.study_start_timestamp)
            self._last_tick_ts = self.study_start_timestamp
            self._seg_start = self.study_start_timestamp
            self._seg_key = self._study_key or ""
            if self._activity_started is None:
                self._activity_started = dt.datetime.now().strftime("%H:%M")
                self._activity_start_date = dt.date.today().isoformat()
        self._sync_activity_state()
        self._update_timer_pill()

    def _handle_due_task(self, sec_key, item_or_index):
        """双击任务文字设置/清除截止时间(三代对齐 classic 的卡片直改)。
        对话框取消=不改;留空=清除;格式非法=提示后不落盘。"""
        import re
        import tkinter.messagebox as mb
        if isinstance(item_or_index, dict) and (
                item_or_index.get("kind") == "schedule"
                or "idx" not in item_or_index):
            return
        idx = item_or_index["idx"] if isinstance(item_or_index, dict) else item_or_index
        tasks = (self.data_store.get("days", {}).get(self.current_date, {}).get(sec_key) or [])
        if not (0 <= idx < len(tasks)):
            return
        dlg = ctk.CTkInputDialog(
            text="截止时间 HH:MM(如 21:30)\n留空清除,取消返回:",
            title="设置截止时间")
        raw = dlg.get_input()
        if raw is None:
            return  # 取消:不做任何改动
        v = raw.strip()
        if v:
            v = v.replace("点", ":").replace("：", ":")
            m = re.match(r"^(\d{1,2})(?::(\d{1,2}))?$", v)
            if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
                mb.showinfo("提示", "格式应为 HH:MM", parent=self)
                return
            tasks[idx]["due"] = f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"
        else:
            tasks[idx].pop("due", None)  # 留空 = 清除截止
        data_api.save_data(self.data_store)
        self._render_current_tab()

    def _handle_carry_yesterday(self, sec_key):
        """搬运昨日未完成(三代对齐 classic carry_yesterday:复制非搬家)。"""
        import tkinter.messagebox as mb
        yesterday = (dt.date.fromisoformat(self.current_date)
                     - dt.timedelta(days=1)).isoformat()
        n = data_api.carry_over(self.data_store, yesterday,
                                self.current_date, sec_key)
        if n:
            data_api.save_data(self.data_store)
            self._render_current_tab()
        msg = (f"已把昨天 {n} 条未完成任务搬到 {self.current_date}" if n
               else "昨天该分类没有未完成的任务")
        mb.showinfo("搬运昨日", msg, parent=self)

    def _midnight_watch(self):
        """跨零点自动翻日:仅当停在"今天"视图时跟随(手动翻看历史不拉回)。

        try/finally 保证翻日分支内任何异常都不会杀死巡检循环
        (classic 曾因无兜底在异常后永久停摆)。"""
        try:
            if self.winfo_exists():
                today = dt.date.today().isoformat()
                study_daily.checkpoint(self)
                view = getattr(self, "active_view", None)
                if hasattr(view, "checkpoint_day"):
                    view.checkpoint_day()
                if (getattr(self, "_auto_today", True)
                        and self.current_date != today):
                    self.current_date = today
                    self.header.current_date = today
                    self._auto_today = True
                    data_api.ensure_daily_routine(self.data_store, today)
                    data_api.save_data(self.data_store)
                    self.study_accumulated_seconds = data_api.get_study_seconds(
                        self.data_store, today)
                    self.header.date_label.configure(
                        text=self.header._format_date_text(today))
                    if isinstance(view, FocusWidget):
                        # 自然翻日只换流水日期；保留正在运行的番茄、活动草稿和余时。
                        view.current_date = today
                        view._render_study_log()
                    else:
                        self._render_current_tab()
                    self._update_header_progress()
                    self._update_timer_pill()
        except Exception:
            pass
        finally:
            if self.winfo_exists():
                self.after(30000, self._midnight_watch)

    def _schedule_study_tick(self):
        study_daily.tick(self)

    def _update_timer_pill(self):
        study_daily.paint(self)

    def _handle_study_session_completed(self, logged_seconds, sec_key, sec_name):
        # FocusWidget 已把时长按实际区间落库，回调只负责刷新。
        self._update_timer_pill()
        self._on_navigate("board")

    def _account_study_session(self, logged_seconds, sec_key, date=None):
        # 专注段按自然日切分归账(跨 0 点的会话尾部归到实际发生的那天);
        # date 供切页静默结算使用(记到会话所属视图的日期)
        data_api.add_study_span(
            self.data_store,
            dt.datetime.now() - dt.timedelta(seconds=logged_seconds),
            logged_seconds)
        if sec_key:
            data_api.add_study_span_key(self.data_store,
                                        dt.datetime.now() - dt.timedelta(seconds=logged_seconds),
                                        logged_seconds, sec_key)
        data_api.save_data(self.data_store)
        self.study_accumulated_seconds = data_api.study_view_seconds(self.data_store, self.current_date)
        self._update_timer_pill()

    def _check_celebrate(self):
        """当天任务全部完成(且当天有任务)时撒一次彩带,每天最多一次。

        判定与标记走 core(三代共用);彩带组件不随主题(装饰性质)。"""
        if not data_api.should_celebrate(self.data_store, self.current_date):
            return
        data_api.mark_celebrated(self.data_store, self.current_date)
        data_api.save_data(self.data_store)
        try:
            ConfettiBurst(self)
        except Exception:
            pass

    # 快捷浮层与辅助工具
    def _handle_open_float(self):
        if self.float_win and self.float_win.winfo_exists():
            self.float_win.lift()
            return
        self.float_win = FloatStickyWindow(
            self,
            data_store=self.data_store,
            current_date=self.current_date,
            on_toggle_task=self._handle_toggle_task
        )

    def _handle_open_trash(self):
        TrashDialog(self, data_store=self.data_store, on_restored=self._render_current_tab)

    def _handle_open_cloud(self):
        CloudDialog(self, data_store=self.data_store, on_imported=self._reload_data)

    def _reload_data(self):
        """云恢复/导入 1.x 数据后重载数据并重建整窗视图。"""
        self.data_store.clear()
        self.data_store.update(data_api.load_data())
        saved = self.data_store.get("settings", {}).get("theme_name", "水泥工业")
        Theme.set_theme(saved)
        self._render_current_tab()
        self._update_header_progress()

    def _switch_classic(self):
        """返回 1.0 主界面(进入 2.0 前的来源模式):写入 ui_mode 后优雅重启。"""
        import tkinter.messagebox as mb
        if not mb.askyesno(
                "切换界面",
                "返回 1.0 主界面?(同一份数据,可随时再切回来;应用会自动重启一次)"):
            return
        st = self.data_store.get("settings") or {}
        st["ui_mode"] = st.get("ui_prev_mode") or "classic"
        self.data_store["settings"] = st
        data_api.save_data(self.data_store)
        self._switch_ui_mode = True  # mainloop 返回后由 main.py 重启
        self.destroy()

    def _handle_open_ai_settings(self):
        AISettingsDialog(self, data_store=self.data_store, on_save_callback=self._render_current_tab)

    def _handle_ai_task_created(self, task_text, sec_key):
        target_k = sec_key or (self.data_store.get("sections") or [{}])[0].get("key", "course")
        data_api.add_task(self.data_store, self.current_date, target_k, task_text)
        data_api.save_data(self.data_store)
        self._on_navigate("board")

    def _check_reminders(self):
        """每 15 秒轮询定时提醒,到点弹 ReminderDialog(每条每日至多一次);
        兼触发 settings.daily_remind 每日固定提醒(夜班2 dev31 接入)。"""
        try:
            if not self.winfo_exists():
                return
            now = dt.datetime.now().strftime("%H:%M")
            today = dt.date.today().isoformat()
            for r in data_api.get_reminders(self.data_store):
                if not r.get("enabled", True):
                    continue
                if (r.get("time") == now
                        and self._rem_fired.get(r["id"]) != today):
                    self._rem_fired[r["id"]] = today
                    self._fire_reminder(r)
            dr = (self.data_store.get("settings") or {}).get("daily_remind")
            if (isinstance(dr, dict) and dr.get("time") == now
                    and self._daily_fired != today):
                self._daily_fired = today
                self._fire_daily_remind(dr)
        finally:
            if self.winfo_exists():
                self._reminder_job = self.after(15000, self._check_reminders)

    def _fire_daily_remind(self, dr):
        """每日固定提醒:弹纯文案 ReminderDialog(经典版同语义)。"""
        self._daily_fired = dt.date.today().isoformat()
        ReminderDialog(self, reminder_text=dr.get("text") or "到点啦 ⏰",
                       on_open_main=None)

    def _handle_open_reminder_settings(self):
        ReminderSettingsDialog(self, data_store=self.data_store)

    def _handle_open_routine(self):
        RoutineDialog(self, data_store=self.data_store)

    def toggle_countdown_widget(self):
        """开关桌面倒计时挂件(托盘菜单;classic 同语义)。"""
        if self.cdw is not None and self.cdw.winfo_exists():
            self.cdw.destroy()
            self.cdw = None
            self.data_store.setdefault("settings", {})["cdw_on"] = False
        else:
            self.cdw = CountdownWidget(self)
            self.data_store.setdefault("settings", {})["cdw_on"] = True
        data_api.save_data(self.data_store)

    def toggle_desktop_clock(self):
        """开关桌面北京时间挂件 (置于桌面最底层、纯透明悬浮)。"""
        if getattr(self, "desktop_clock", None) is not None and self.desktop_clock.winfo_exists():
            self.desktop_clock.destroy()
            self.desktop_clock = None
            self.data_store.setdefault("settings", {})["desktop_clock_on"] = False
        else:
            from ui.components.desktop_clock import DesktopClockWidget
            self.desktop_clock = DesktopClockWidget(self, self.data_store)
            self.data_store.setdefault("settings", {})["desktop_clock_on"] = True
        data_api.save_data(self.data_store)

    def _fire_reminder(self, reminder):
        """组装提醒文案(项目名+今日完成度)并弹 ReminderDialog。"""
        sec = next((s for s in self.data_store.get("sections", [])
                    if s.get("key") == reminder.get("key")), None)
        sec_name = sec["name"] if sec else "项目"
        today = dt.date.today().isoformat()
        items = data_api.get_items(self.data_store, today,
                                   reminder.get("key"))
        total = len(items)
        done = sum(1 for it in items if it.get("done"))
        progress = (f"今日完成 {done}/{total}"
                    + (f"，还有 {total - done} 项未完成" if total > done
                       else ("，全部完成 🎉" if total else "")))
        ReminderDialog(
            self,
            reminder_text=f"【{sec_name}】{progress}",
            on_snooze=lambda: self._snooze_reminder(reminder),
            on_open_main=self._open_main
        )

    def _open_main(self):
        """提醒弹窗跳转主窗:置前并聚焦(主窗常显,无需 deiconify)。"""
        self.lift()
        self.focus_set()

    def _snooze_reminder(self, reminder):
        """贪睡:10 分钟后重弹同一提醒(手动排程,不受到点检查限制)。"""
        self.after(10 * 60 * 1000, lambda: self._fire_reminder(reminder))

    def _handle_change_section_color(self, sec_key, new_hex):
        sections = self.data_store.get("sections", [])
        for s in sections:
            if s.get("key") == sec_key:
                s["color"] = new_hex
                break
        data_api.save_data(self.data_store)
        self._render_current_tab()

    def _handle_open_color_settings(self):
        ColorSettingsDialog(self, data_store=self.data_store, on_colors_changed=self._render_current_tab)
