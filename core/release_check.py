"""独立发行自检入口：先验证隐藏桌面，再使用临时库构造三个界面。

只在 --self-check 参数下运行，不启动托盘、云线程、桥接或真实数据库。
"""
import ctypes
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
from ctypes import wintypes


def _check_tooltips(win, result):
    """Exercise packaged tooltip code on the private desktop with synthetic text."""
    import customtkinter as ctk
    from ui.components import ux
    from ui.modern_final import _bind_note_tooltip, DoneTimeDialog
    import tkinter as tk

    def pump(milliseconds=250):
        deadline=time.monotonic()+milliseconds/1000
        while time.monotonic()<deadline:
            win.update_idletasks()
            win.update()
            time.sleep(.005)

    win.deiconify()
    pump()
    label=ctk.CTkLabel(win,text='发行验收悬停演示')
    label.place(x=250,y=180)
    pump()
    tooltip=ux.bind(label,'发行验收提示')
    tooltip._show()
    pump()
    assert ux.ToolTip._current is not None
    tip=ux.ToolTip._current[0]
    assert tip.winfo_exists()
    assert tip.winfo_toplevel() is win
    assert not isinstance(tip,tk.Toplevel)
    win.iconify()
    pump()
    assert win.state()=='iconic'
    assert not tip.winfo_exists()
    tooltip._show()
    pump()
    assert ux.ToolTip._current is None
    win.deiconify()
    pump()
    tooltip._schedule()
    win.withdraw()
    pump(700)
    assert ux.ToolTip._current is None
    note=_bind_note_tooltip(label,lambda:'计划时段 12:15 至 12:55 演示备注')
    note['enter'](None)
    assert note['tip'] is None
    win.deiconify()
    pump()
    note['enter'](None)
    pump()
    assert note['tip'] is not None
    note_tip=note['tip']
    assert note_tip.winfo_toplevel() is win
    completion=DoneTimeDialog(win,'完成时间')
    try:
        assert note['tip'] is None
        pump(250)
        note['enter'](None)
        assert note['tip'] is None
    finally:
        completion.destroy()
    pump()
    note['enter'](None)
    assert note['tip'] is not None
    cover=tk.Toplevel(win)
    try:
        cover.geometry('450x300+30+30')
        cover.lift()
        cover.focus_force()
        pump(250)
        assert note['tip'] is None
    finally:
        cover.destroy()
    pump()
    note['enter'](None)
    pump()
    note_tip=note['tip']
    assert note_tip is not None
    # Keep existing bindings intact while modelling a missed native Unmap.
    unmap_script=win.bind('<Unmap>')
    win.unbind('<Unmap>')
    try:
        win.iconify()
        pump(350)
        assert not note_tip.winfo_exists()
    finally:
        win.tk.call('bind',win._w,'<Unmap>',unmap_script)
    note['close']()
    tooltip._hide()
    label.destroy()
    win.withdraw()
    pump(100)
    result['checks'].append(type(win).__name__+': tooltip minimize, delayed hover, restore, missing Unmap')
    result['checks'].append(type(win).__name__+': client hint ownership, completion modal, cover window')


def run():
    os.environ['TXNOTE_QUIET_TEST']='1'
    report_path = os.environ.get("TXNOTE_SELF_CHECK_REPORT")
    result = {"success": False, "checks": [], "data_isolated": True, "callback_errors": []}
    desk = None
    win = None
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32.CreateDesktopW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p,
            ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        user32.CreateDesktopW.restype = wintypes.HANDLE
        user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
        user32.SetThreadDesktop.restype = wintypes.BOOL
        user32.GetThreadDesktop.argtypes = [wintypes.DWORD]
        user32.GetThreadDesktop.restype = wintypes.HANDLE
        user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int,
            ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        desk = user32.CreateDesktopW("TongXunReleaseCheck", None, None, 0, 0x10000000, None)
        if not desk or not user32.SetThreadDesktop(desk):
            raise RuntimeError("发行自检无法创建隐藏桌面，已中止")
        name = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        current = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())
        if not user32.GetUserObjectInformationW(current, 2, name, ctypes.sizeof(name), ctypes.byref(needed)):
            raise RuntimeError("无法验证隐藏桌面")
        if name.value.lower() != "tongxunreleasecheck":
            raise RuntimeError("隐藏桌面不匹配，已中止")
        result["desktop"] = name.value

        from core import data as api
        with tempfile.TemporaryDirectory(prefix="TongXunReleaseCheck_") as folder:
            api.DATA_DIR = folder
            api.DATA_FILE = os.path.join(folder, "data.json")
            seed = api._default_data()
            today = dt.date.today().isoformat()
            seed["settings"].update(theme_name="default", study_goal_minutes=120)
            api.add_task_full(seed, today, "math", "发行自检任务 ~25")
            api.save_data(seed)
            from ui.app_window import MainWindow
            from ui.jimi_window import JimiWindow
            from ui.modern_final import FinalWindow
            from ui.workspace_tools import FullToolbox, open_tool
            for cls in (MainWindow, JimiWindow, FinalWindow):
                win = cls()
                win.report_callback_exception=lambda *error:result['callback_errors'].append(
                    ''.join(traceback.format_exception(*error)))
                win.withdraw()
                win.update_idletasks()
                win.update()
                result["checks"].append(cls.__name__ + ": constructed")
                toolbox=FullToolbox(win)
                assert len(toolbox.tool_buttons)==32
                toolbox.destroy()
                for key in ('schedules','reports','test_timer','background'):
                    dialog=open_tool(win,key)
                    dialog.destroy()
                result['checks'].append(cls.__name__ + ': 32 tools and classic dialogs')
                if cls is not FinalWindow:
                    assert win.active_view.day_plan.plan["candidate"]["text"] == "发行自检任务"
                    win._on_navigate("focus")
                    win.update_idletasks()
                    assert win.active_view.goal_entry.get() == "120"
                    win._on_navigate("stats")
                    win.update_idletasks()
                    for tab in ("major", "calendar", "schedule", "diary", "sleep", "ai", "board"):
                        win._on_navigate(tab)
                        win.update_idletasks()
                    future = (dt.date.today() + dt.timedelta(days=1)).isoformat()
                    win._on_date_changed(future)
                    assert "00:00:00" in win.header.timer_btn.cget("text")
                    result["checks"].append(cls.__name__ + ": nine views, planner, focus, future zero")
                else:
                    assert win.day_plan.plan['candidate']['text']=='发行自检任务'
                    win._set_status_filter('待办')
                    panel=win._open_workspace_page('focus')
                    assert panel.active_view.goal_entry.get()=='120'
                    panel.navigate('stats')
                    panel.destroy()
                    win.jump((dt.date.today()+dt.timedelta(days=1)).isoformat())
                    assert '0:00:00' in win.study_lbl.cget('text')
                    result['checks'].append('FinalWindow: planner, status filter, focus, stats, future zero')
                if cls is FinalWindow:
                    win.jump(today)
                    plan = win.day_plan
                else:
                    win._on_date_changed(today)
                    win._on_navigate('board')
                    plan = win.active_view.day_plan
                plan.budget_menu.set('我有 30 分钟')
                plan.refresh()
                assert plan.plan['timebox_minutes'] == 25
                assert sum(item['estimated_minutes'] for item in plan.plan['timebox']) <= 30
                assert plan._prepare_focus()[0]
                focus = win._workspace_panel.active_view if cls is FinalWindow else win.active_view
                assert focus.act_entry.get() == '发行自检任务'
                assert not focus.is_running
                if cls is FinalWindow:
                    win._workspace_panel.destroy()
                else:
                    win._on_navigate('board')
                monthly = api.add_schedule(api._default_data(), 'math', '月末复盘', 'monthly', '2026-01-31')
                assert api.schedule_occurs(monthly, '2026-02-28')
                assert api.schedule_occurs(monthly, '2026-03-31')
                result['checks'].append(cls.__name__ + ': timebox, prepare focus without timer, monthly instances')
                _check_tooltips(win, result)
                assert not result['callback_errors'],result['callback_errors']
                win.destroy()
                win = None
            result["success"] = True
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        if report_path:
            file = Path(report_path)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["success"] else 1
