"""完整工具箱：经典能力原实现复用，现代工作页共用。

弹窗持有实际主窗口和同一份 data 字典，不创建隐藏的经典主窗。
"""
import datetime as dt
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, colorchooser
import customtkinter as ctk
from core import data as data_api
from core.workspace import TOOL_GROUPS, day_checklist_text
from ui.theme import Theme
from ui import modern_final as classic


def _sync_dialog_theme(host):
    classic.T.apply_theme(host.data.get("settings") or {})


def open_tool(host, key):
    _sync_dialog_theme(host)
    dialogs = {
        "search": classic.SearchDialog, "schedules": classic.ScheduleDialog,
        "major": classic.MajorProjectsWindow, "calendar": classic.CalendarWindow,
        "diary": classic.DiaryDialog, "sleep": classic.SleepDialog,
        "reminders": classic.RemindDialog, "routine": classic.RoutineDialog,
        "reports": classic.StatsDialog, "test_timer": classic.TestTimerDialog,
        "background": classic.BgDialog,
    }
    if key in dialogs:
        return dialogs[key](host)
    actions = {
        "activity": host._open_activity, "study_key": host._open_study_key_menu,
        "manual_add": host._manual_study_add, "manual_reduce": host._manual_study_reduce,
        "study_goal": host._set_study_goal, "countdown": host.set_exam_countdown,
        "section": host.add_section, "pin": host.toggle_pin,
        "float": host.toggle_float, "custom_theme": host._open_theme_menu,
    }
    if key in actions:
        return actions[key]()
    if key == "font":
        return open_font_dialog(host)
    if key == "copy_day":
        host.clipboard_clear()
        host.clipboard_append(day_checklist_text(host.data, host.current))
        return
    modern = hasattr(host, "data_store")
    if key in ("focus", "stats", "ai", "plan"):
        tab = "board" if key == "plan" else key
        if modern:
            host._on_navigate(tab)
        else:
            return open_panel(host, tab)
    if key == "ai_settings":
        return host._handle_open_ai_settings() if modern else host._open_ai_settings()
    if key == "trash":
        return host._handle_open_trash() if modern else classic.TrashDialog(host)
    if key == "cloud":
        return host._handle_open_cloud() if modern else classic.CloudDialog(host)
    if key == "import":
        return host._import_table() if modern else host.import_table()
    if key == "export":
        return host._export_excel() if modern else host.export_excel()
    raise ValueError(f"未知工具：{key}")


class FullToolbox(ctk.CTkToplevel):
    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.title("潼讯便签 · 完整工具箱")
        self.geometry("800x710")
        self.minsize(690, 520)
        self.configure(fg_color=Theme.BG_ROOT)
        self.transient(host)
        ctk.CTkLabel(self, text="把需要的工具放在手边", font=Theme.font_title(),
            text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=24, pady=(22, 4))
        ctk.CTkLabel(self, text="经典、基米、组件化界面共用这些功能和记录。",
            font=Theme.font_body(), text_color=Theme.TEXT_SECONDARY).pack(anchor="w", padx=24)
        modes = ctk.CTkFrame(self, fg_color="transparent")
        modes.pack(fill="x", padx=24, pady=12)
        for label, mode in (("经典界面", "classic"), ("2.0 基米", "jimi"), ("2.0 组件界面", "modern2")):
            ctk.CTkButton(modes, text=label, width=140, height=30,
                fg_color=Theme.BG_CARD, hover_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
                border_width=1, border_color=Theme.BORDER,
                command=lambda m=mode: self._switch(m)).pack(side="left", padx=(0, 8))
        body=ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        body.grid_columnconfigure((0,1), weight=1, uniform="tools")
        self.tool_buttons={}
        row=0
        for title, items in TOOL_GROUPS:
            ctk.CTkLabel(body, text=title, font=Theme.font_headline(),
                text_color=Theme.TEXT_PRIMARY).grid(row=row,column=0,columnspan=2,sticky="w", padx=8,pady=(12,8))
            row += 1
            for i,(key,label,description) in enumerate(items):
                box=ctk.CTkFrame(body, fg_color=Theme.BG_CARD, border_width=1,
                    border_color=Theme.BORDER, corner_radius=12)
                box.grid(row=row+i//2,column=i%2,sticky="nsew",padx=5,pady=4)
                button=ctk.CTkButton(box, text=label+"  →", anchor="w", height=32,
                    font=Theme.font_bold(), fg_color="transparent", hover_color=Theme.BG_PILL,
                    text_color=Theme.TEXT_PRIMARY, command=lambda k=key:self.launch(k))
                button.pack(fill="x",padx=8,pady=(6,0))
                ctk.CTkLabel(box,text=description,anchor="w",justify="left",wraplength=295,
                    font=Theme.font_caption(),text_color=Theme.TEXT_SECONDARY).pack(fill="x",padx=14,pady=(0,9))
                self.tool_buttons[key]=button
            row += (len(items)+1)//2
        self.bind("<Escape>", lambda e:self.destroy())

    def launch(self, key):
        # 非模态工具箱关掉后再打开工具，不叠抓取，也不遮挡主页面。
        self.destroy()
        return open_tool(self.host, key)

    def _switch(self, mode):
        current=getattr(self.host,"workspace_mode","classic")
        if mode == current:
            self.destroy()
            return
        self.host.data.setdefault("settings",{})["ui_mode"]=mode
        data_api.save_data(self.host.data)
        self.host._switch_ui_mode=True
        self.host.destroy()


def open_font_dialog(host):
    import tkinter.font as tkfont
    win=ctk.CTkToplevel(host)
    win.title("更换字体")
    win.geometry("440x230")
    win.transient(host)
    ctk.CTkLabel(win,text="选择本机字体",font=Theme.font_headline()).pack(pady=(24,12))
    families=sorted({f for f in tkfont.families(host) if not f.startswith('@')})
    menu=ctk.CTkOptionMenu(win,values=families,width=340)
    menu.set(host.data.get('settings',{}).get('font_family') or 'Microsoft YaHei UI')
    menu.pack(pady=8)
    def save():
        font=menu.get()
        win.destroy()
        host.set_font_family(font)
    ctk.CTkButton(win,text="应用字体",command=save).pack(pady=12)
    return win


class ModernToolsMixin:
    """主窗口兼容经典工具所需的最小接口，数据与计时只有一个所有者。"""
    @property
    def data(self):
        return self.data_store

    @data.setter
    def data(self, value):
        # 恢复时维持字典身份，悬浮窗等长寿命控件仍引用同一数据源。
        if hasattr(self, 'data_store'):
            self.data_store.clear()
            self.data_store.update(value)
        else:
            self.data_store=value

    @property
    def current(self):
        return self.current_date

    @current.setter
    def current(self, value):
        self.current_date=value

    @property
    def _study_running(self):
        return self.study_running

    @property
    def float_window(self):
        return self.float_win

    def _init_full_tools(self):
        self._filter={}
        self._collapsed=set()
        self._study_key=None
        self._seg_start=None
        self._seg_key=""
        self._activity_doing=self._activity_away=""
        self._activity_started=self._activity_start_date=None
        self.activity_dlg=None
        self.topmost=False
        palette=self.data.get('settings',{}).get('custom_modern_palette')
        if isinstance(palette,dict):
            Theme.THEMES_PALETTES['我的主题']=palette

    def _open_full_tools(self):
        _sync_dialog_theme(self)
        return FullToolbox(self)

    def _open_schedule_editor(self):
        _sync_dialog_theme(self)
        return classic.ScheduleDialog(self)

    def _close_tools_panels(self):
        pass

    def render_cards(self, only_key=None):
        self._render_current_tab()
        self._update_header_progress()
        self._update_timer_pill()
        if self.float_win and self.float_win.winfo_exists():
            self.float_win.refresh_tasks()

    def _struct_change(self):
        data_api.save_data(self.data)
        self.render_cards()

    def _study_paint(self):
        self._update_timer_pill()
        if self.current_tab=='focus' and hasattr(self.active_view,'_render_study_log'):
            self.active_view._render_study_log()

    def _tray_study_minutes(self):
        from ui import study_daily
        return study_daily.seconds_for(self, date=dt.date.today().isoformat()) // 60

    def toggle_study_timer(self):
        self._toggle_study_timer()

    def toggle_float(self):
        self._handle_open_float()

    def hide_to_float(self):
        self._handle_open_float()
        self.withdraw()

    def _open_ai_settings(self):
        self._handle_open_ai_settings()

    def _switch_to_jimi(self):
        self.data.setdefault('settings',{})['ui_mode']='jimi'
        data_api.save_data(self.data)
        self._switch_ui_mode=True
        self.destroy()

    def set_full_theme(self,name):
        self._handle_change_theme(name)

    def set_theme(self,colors):
        from copy import deepcopy
        for key,value in zip(classic.T.THEME_KEYS,colors):
            self.data.setdefault('settings',{})[key]=value
        palette=deepcopy(Theme.THEMES_PALETTES[Theme.current_theme])
        palette.update(name='我的主题',ACCENT=(colors[2],colors[2]),
            ACCENT_HOVER=(colors[4],colors[4]),BORDER_ACCENT=(colors[2],colors[2]))
        self.data['settings']['custom_modern_palette']=palette
        Theme.THEMES_PALETTES['我的主题']=palette
        self._handle_change_theme('我的主题')

    def jump(self, date):
        self.current_tab="board"
        self._on_date_changed(date)
        self.sidebar.current_tab="board"
        self.sidebar._highlight_active_tab()

    def _update_countdown(self):
        if self.current_tab == "stats":
            self._render_current_tab()
        if self.cdw and self.cdw.winfo_exists():
            self.cdw.refresh()

    def _before_data_restore(self):
        if self.study_running:
            self._toggle_study_timer()
        if hasattr(self.active_view,'settle_pending'):
            self.active_view.settle_pending()

    def _auto_backup(self):
        classic.FinalWindow._auto_backup(self)

    def set_font_family(self, family):
        self.data.setdefault("settings",{})["font_family"]=family
        Theme.FONT_FAMILY=family
        self._handle_change_theme(Theme.current_theme)

    def custom_theme(self):
        choice=colorchooser.askcolor(parent=self,title="选择主题强调色")
        if not choice or not choice[1]:
            return
        from copy import deepcopy
        palette=deepcopy(Theme.THEMES_PALETTES[Theme.current_theme])
        palette.update(name="我的主题",ACCENT=(choice[1],choice[1]), BORDER_ACCENT=(choice[1],choice[1]))
        self.data.setdefault("settings",{})["custom_modern_palette"]=palette
        Theme.THEMES_PALETTES["我的主题"]=palette
        self._handle_change_theme("我的主题")

    def _open_study_key_menu(self):
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label="未分项目",command=lambda:self._change_study_key(None))
        for section in self.data.get("sections",[]):
            label=("✓ " if section["key"]==self._study_key else "")+section["name"]
            menu.add_command(label=label,command=lambda k=section['key']:self._change_study_key(k))
        try:
            menu.tk_popup(self.winfo_pointerx(),self.winfo_pointery())
        finally:
            menu.grab_release()

    def _change_study_key(self, key):
        from ui import study_daily
        study_daily.checkpoint(self)
        self._flush_seg()
        self._study_key=key
        if self.study_running:
            self._seg_start=time.time()
            self._seg_key=key or ""
        self._study_paint()

    def _toggle_task(self,key,idx):
        data_api.toggle_task(self.data,self.current,key,idx)
        data_api.save_data(self.data)
        self.render_cards(key)

    def _toggle_schedule(self,sid):
        data_api.toggle_schedule(self.data,sid,self.current)
        data_api.save_data(self.data)
        self.render_cards()

    def _edit_item_text(self,key,item):
        if item.get('kind') != 'schedule':
            self._edit_task_text(key,item['idx'],item['text'])

    def _open_item_menu(self,key,item,widget):
        _sync_dialog_theme(self)
        menu=tk.Menu(self,tearoff=False)
        if item.get('kind')=='schedule':
            menu.add_command(label="编辑周期日程",command=lambda:classic.ScheduleDialog(self))
            if item.get('done'):
                menu.add_command(label="编辑本日备注",command=lambda:self._edit_schedule_note(item['sid'],item.get('note','')))
                menu.add_command(label="修改本日完成时间",command=lambda:self._edit_schedule_time(item['sid'],item.get('done_at','')))
            else:
                menu.add_command(label="完成并填写时间/备注",command=lambda:self._toggle_schedule_flow(item['sid'],False))
        else:
            menu.add_command(label="编辑任务内容",command=lambda:self._edit_item_text(key,item))
            menu.add_command(label="编辑备注",command=lambda:self._edit_task_note(key,item['idx'],item.get('note','')))
            menu.add_command(label="设置/清除截止时间",command=lambda:self._handle_due_task(key,item))
            if item.get('done'):
                menu.add_command(label="修改开始与完成时间",command=lambda:self._edit_task_time(key,item['idx'],item.get('done_at',''),item.get('start_at','')))
            else:
                menu.add_command(label="完成并填写时间/备注",command=lambda:self._toggle_task_flow(key,item['idx'],False))
        try:
            menu.tk_popup(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height())
        finally:
            menu.grab_release()

    def refresh_bg(self):
        # 图片刷新不重建专注组件，避免设置透明度时终止计时。
        from ui.picture_surface import apply_surface
        if not self.winfo_exists() or not self.content_area.winfo_exists():
            return
        settings=self.data.get('settings',{})
        apply_surface(self.content_area,settings.get('bg_img'),settings.get('bg_fade',70),Theme.BG_ROOT)
        view=getattr(self,'active_view',None)
        if hasattr(view,'cards'):
            if view.winfo_exists() and view.scroll_frame.winfo_exists():
                apply_surface(view.scroll_frame,settings.get('bg_img'),settings.get('bg_fade',70),Theme.BG_ROOT)
            for section in self.data.get('sections',[]):
                card=view.cards.get(section['key'])
                if card and card.winfo_exists() and card.scroll_frame.winfo_exists():
                    apply_surface(card.scroll_frame,section.get('card_img') or settings.get('card_img'),settings.get('card_fade',25),Theme.BG_CARD)


# 原有经典弹窗和业务函数无需复制分叉；只给现代窗口兼容接口。
for _name in ("add_section","rename_section","remove_section","change_color","_move_section",
              "_open_section_menu","_ask_filter","_set_filter","_toggle_collapse",
              "pick_card_image","clear_card_image","carry_yesterday","postpone_unfinished",
              "_ask_completion","_edit_task_text","_edit_task_note","_edit_task_time",
              "_edit_schedule_note","_edit_schedule_time","_toggle_task_flow","_toggle_schedule_flow",
              "_manual_study_add","_manual_study_reduce","_set_study_goal","_open_activity",
              "_sync_activity_state","_finish_activity","_countdown_text","set_exam_countdown","toggle_pin","_flush_seg","_open_theme_menu"):
    setattr(ModernToolsMixin,_name,getattr(classic.FinalWindow,_name))


def open_panel(host, tab="board"):
    existing=getattr(host,'_workspace_panel',None)
    if existing and existing.winfo_exists():
        existing.navigate(tab)
        existing.lift()
        return existing
    panel=ClassicWorkspacePanel(host,tab)
    host._workspace_panel=panel
    return panel


class ClassicWorkspacePanel(ctk.CTkToplevel):
    """经典界面内直接使用全部现代工作页，保留主窗的日期和数据。"""
    def __init__(self, host, tab):
        super().__init__(host)
        self.host=host
        self.data_store=host.data
        self.current_date=host.current
        self.active_view=None
        self.current_tab=tab
        self.title("潼讯便签 · 学习工作台")
        self.geometry("1060x730")
        self.minsize(930,650)
        self.configure(fg_color=Theme.BG_ROOT)
        self.transient(host)
        top=ctk.CTkFrame(self,fg_color='transparent')
        top.pack(fill='x',padx=16,pady=(12,0))
        self.date_label=ctk.CTkLabel(top,text=self.current_date,font=Theme.font_headline())
        self.date_label.pack(side='left',padx=(0,12))
        for key,label in (('board','行动建议'),('focus','专注计时'),('stats','统计复盘'),('ai','AI 助教')):
            ctk.CTkButton(top,text=label,width=110,height=30,command=lambda k=key:self.navigate(k),
                fg_color=Theme.BG_CARD,hover_color=Theme.BG_PILL,text_color=Theme.TEXT_PRIMARY).pack(side='left',padx=4)
        self.view=ctk.CTkFrame(self,fg_color='transparent')
        self.view.pack(fill='both',expand=True,padx=12,pady=12)
        self.view.grid_columnconfigure(0,weight=1)
        self.view.grid_rowconfigure(0,weight=1)
        self.navigate(tab)
        self._paint_job=self.after(1000,self._sync_parent)
        self.protocol('WM_DELETE_WINDOW',self.destroy)

    @property
    def study_running(self):
        return self.host._study_running

    def _toggle_study_timer(self):
        self.host.toggle_study_timer()

    def navigate(self,tab):
        self.current_tab=tab
        if self.active_view:
            if hasattr(self.active_view,'settle_pending'):
                self.active_view.settle_pending()
            self.active_view.destroy()
        self.current_date=self.host.current
        self.date_label.configure(text=self.current_date)
        if tab=='focus':
            from ui.components.focus_widget import FocusWidget
            view=FocusWidget(self.view,self.data_store,current_date=self.current_date,
                on_study_session_completed=lambda *args:self.host.render_cards())
        elif tab=='stats':
            from ui.components.stats_view import StatsView
            view=StatsView(self.view,self.data_store)
        elif tab=='ai':
            from ui.components.ai_assistant_view import AIAssistantView
            def add(text,key):
                target=key or (self.data_store.get('sections') or [{}])[0].get('key')
                if target:
                    data_api.add_task(self.data_store,self.host.current,target,text)
                    data_api.save_data(self.data_store)
                    self.host.render_cards()
            view=AIAssistantView(self.view,self.data_store,on_open_settings=self.host._open_ai_settings,on_task_created=add)
        else:
            from ui.components.day_plan import DayPlan
            view=DayPlan(self.view,self.data_store,self.current_date)
        self.active_view=view
        view.grid(row=0,column=0,sticky='nsew')

    def sync_date(self,date):
        self.current_date=date
        self.date_label.configure(text=date)
        if self.current_tab=='focus':
            self.active_view.current_date=date
            self.active_view._render_study_log()
        elif self.current_tab=='board':
            self.active_view.current_date=date
            self.active_view.refresh()

    def _sync_parent(self):
        if self.winfo_exists() and self.host.winfo_exists():
            self.host._study_paint()
            self._paint_job=self.after(1000,self._sync_parent)

    def destroy(self):
        if getattr(self,'_paint_job',None):
            self.after_cancel(self._paint_job)
            self._paint_job=None
        if self.active_view and hasattr(self.active_view,'settle_pending'):
            self.active_view.settle_pending()
            self.host._study_paint()
            self.host.render_cards()
        self.active_view=None
        self.host._workspace_panel=None
        super().destroy()
