# -*- coding: utf-8 -*-
"""潼讯便签 合并版 (2.1):经典界面(1.0) + 组件化新界面(2.0) 双 UI 一体。

- 默认打开经典界面(1.0 布局);侧栏「✨ 2.0 新界面」与 2.0 侧栏「🖥 经典」
  互相切换(写入 settings.ui_mode 后优雅重启,数据完全同一份)。
- 云传输只走 OneDrive + Google Drive 双通道(core/cloud.py + core/gdrive.py),
  两套界面的「☁ 同步」入口都打开同一个云备份中心;旧 WebDAV/服务器通道已移除。
- 互斥体沿用 1.x 名称:合并版与旧 1.x exe 互斥,防止两个程序双写同一 data.json。
"""
import os
import queue
import sys
import threading
import time

MUTEX_NAME = "Local\\TongXunNote.SingleInstance"
ICON_NAME = "icon.ico"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

_mutex_handle = None


def _acquire_single_instance():
    global _mutex_handle
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes
    ERROR_ALREADY_EXISTS = 183
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _mutex_handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    error=ctypes.get_last_error()
    if not _mutex_handle:
        raise ctypes.WinError(error)
    if error == ERROR_ALREADY_EXISTS:
        _release_mutex()
        return False
    return True


def _release_mutex():
    """显式释放互斥体:界面切换重启时,新进程要能立刻拿到它。"""
    global _mutex_handle
    if _mutex_handle and sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32=ctypes.WinDLL('kernel32',use_last_error=True)
        k32.CloseHandle.argtypes=[wintypes.HANDLE]
        k32.CloseHandle.restype=wintypes.BOOL
        if not k32.CloseHandle(_mutex_handle):
            raise ctypes.WinError(ctypes.get_last_error())
        _mutex_handle=None


def _cleanup_old_mei():
    """清理切换重启残留的 PyInstaller 临时目录(1 天以上,静默)。"""
    if sys.platform != "win32":
        return
    try:
        import shutil
        import tempfile
        tmp = tempfile.gettempdir()
        now = time.time()
        for name in os.listdir(tmp):
            if not name.startswith("_MEI"):
                continue
            p = os.path.join(tmp, name)
            try:
                if os.path.isdir(p) and now - os.path.getmtime(p) > 86400:
                    shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass
    except Exception:
        pass


def _warn_already_running():
    import tkinter as tk
    from tkinter import messagebox
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo(
        "潼讯便签",
        "潼讯便签已经在运行了。\n\n"
        "屏幕上看不到窗口时,看一下屏幕右下角托盘区的便签图标,\n"
        "左键点它唤出主窗口,右键菜单里可以退出程序。",
        parent=root)
    root.destroy()


def _icon_path():
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.join(sys._MEIPASS, ICON_NAME))
    candidates.append(os.path.join(BASE_DIR, "打包工具", ICON_NAME))
    for p in candidates:
        try:
            if os.path.exists(p):
                return p
        except OSError:
            continue
    return None


def _tray_image():
    from PIL import Image, ImageDraw

    p = _icon_path()
    if p:
        try:
            img = Image.open(p)
            img.load()
            img = img.convert("RGBA")
            if img.width > 64:
                img = img.resize((64, 64))
            return img
        except OSError:
            pass

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(64):
        r = int(0x6F + (0xB7 - 0x6F) * y / 63)
        g = int(0xB3 + (0x9C - 0xB3) * y / 63)
        d.line([(0, y), (64, y)], fill=(r, g, 255, 255))
    mask = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(mask).rounded_rectangle([2, 2, 62, 62], radius=14, fill=255)
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    for y0 in (18, 30, 42):
        d.line([(16, y0), (48, y0)], fill=(255, 255, 255, 255), width=4)
    return img


def _today_study_minutes():
    import datetime as _dt
    from core import data as data_api
    today = _dt.date.today().isoformat()
    sec = (data_api.load_data().get("study_time") or {}).get(today) or 0
    return int(sec) // 60


def _build_tray(app, mode):
    """托盘图标(按界面模式出菜单);回调经队列回 UI 主线程。"""
    q = queue.Queue()

    def _open_pomodoro():
        from ui.modern_final import PomodoroDialog
        if app.winfo_exists():
            PomodoroDialog(app)

    def _open_diary():
        from ui.modern_final import DiaryDialog
        if app.winfo_exists():
            DiaryDialog(app)

    def _open_ai_assistant():
        from ui.ai_assistant_dialog import AIAssistantDialog
        from core import data as data_api
        if app.winfo_exists():
            d = getattr(app, "data", None) or data_api.load_data()
            AIAssistantDialog(app, d)

    try:
        import pystray
    except ImportError:
        return None, q

    if mode == "modern2":
        def _switch_classic():
            if app.winfo_exists() and hasattr(app, "_switch_classic"):
                app.after(0, app._switch_classic)

        def _nav(tab):
            if app.winfo_exists():
                app.after(0, lambda: app._on_navigate(tab))

        def _open_float2():
            if app.winfo_exists():
                app.after(0, app._handle_open_float)

        def _toggle_timer2():
            if app.winfo_exists():
                app.after(0, app._toggle_study_timer)

        def _toggle_cdw():
            if app.winfo_exists():
                app.after(0, app.toggle_countdown_widget)

        def _toggle_clock2():
            if app.winfo_exists() and hasattr(app, "toggle_desktop_clock"):
                app.after(0, app.toggle_desktop_clock)

        # 夜班2 dev34: 对齐 classic 托盘能力(专注页/AI/复盘/悬浮窗/计时启停)
        menu = pystray.Menu(
            pystray.MenuItem(  # 信息行:菜单展开时按真实数据重算
                lambda *_: f"📖 今日学习 {_today_study_minutes()} 分钟",
                None, enabled=False),
            pystray.MenuItem("显示主窗口", lambda *_: q.put(app.deiconify),
                             default=True),
            pystray.MenuItem("⏱️ 专注计时", lambda *_: q.put(lambda: _nav("focus"))),
            pystray.MenuItem("🤖 AI 助手", lambda *_: q.put(lambda: _nav("ai"))),
            pystray.MenuItem("📝 今日复盘", lambda *_: q.put(lambda: _nav("diary"))),
            pystray.MenuItem("📌 悬浮窗", lambda *_: q.put(_open_float2)),
            pystray.MenuItem("📅 倒计时挂件", lambda *_: q.put(_toggle_cdw)),
            pystray.MenuItem("🕒 桌面北京时间 (最底层)", lambda *_: q.put(_toggle_clock2)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda *_: ("⏸ 暂停学习计时" if getattr(app, "study_running", False)
                            else "▶ 开始学习计时"),
                lambda *_: q.put(_toggle_timer2)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("↩ 切回经典界面", lambda *_: q.put(_switch_classic)),
            pystray.MenuItem("退出", lambda *_: q.put(app.destroy)),
        )
    else:
        def _toggle_clock1():
            if app.winfo_exists() and hasattr(app, "toggle_desktop_clock"):
                app.after(0, app.toggle_desktop_clock)

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda *_: f"📖 今日学习 {app._tray_study_minutes()} 分钟",
                None, enabled=False),
            pystray.MenuItem("显示主窗口", lambda *_: q.put(app.deiconify),
                             default=True),
            pystray.MenuItem("🤖 AI 考研助教", lambda *_: q.put(_open_ai_assistant)),
            pystray.MenuItem("悬浮窗", lambda *_: q.put(app.toggle_float)),
            pystray.MenuItem("🍅 番茄专注", lambda *_: q.put(_open_pomodoro)),
            pystray.MenuItem("📝 今日复盘", lambda *_: q.put(_open_diary)),
            pystray.MenuItem("📅 倒计时挂件", lambda *_: q.put(lambda: app.toggle_countdown_widget())),
            pystray.MenuItem("🕒 桌面北京时间 (最底层)", lambda *_: q.put(_toggle_clock1)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda *_: ("⏸ 暂停学习计时" if app._study_running
                            else "▶ 开始学习计时"),
                lambda *_: q.put(app.toggle_study_timer)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", lambda *_: q.put(app.destroy)),
        )

    icon = pystray.Icon("TongXunNote", _tray_image(), "潼讯便签", menu)
    threading.Thread(target=icon.run, daemon=True, name="tray").start()
    return icon, q


def _start_tray_poller(app, q):
    def poll():
        if not app.winfo_exists():
            return
        while True:
            try:
                action = q.get_nowait()
            except queue.Empty:
                break
            try:
                action()
            except Exception:
                pass
        try:
            app.after(50, poll)
        except Exception:
            pass
    app.after(50, poll)


def _auto_backup_loop():
    """每 30 分钟静默备份:OneDrive 快照 + (已授权时) Google Drive 上传。
    与界面无关(两套界面共用),失败完全静默。"""
    import json
    from core import cloud
    from core import data as data_api
    from core import gdrive

    while True:
        time.sleep(30 * 60)
        data = None  # 每轮独立快照，读盘失败时不得复用上轮数据
        try:
            data = data_api.load_data()
            cloud.onedrive_backup(data)
        except Exception:
            pass
        try:
            creds = gdrive.load_creds()
            if gdrive.is_configured(creds):
                data = data if data is not None else data_api.load_data()
                payload = json.dumps(data, ensure_ascii=False,
                                     indent=1).encode("utf-8")
                gdrive.upload_backup(creds, payload)
        except Exception:
            pass


def main():
    _cleanup_old_mei()
    if not _acquire_single_instance():
        _warn_already_running()
        return

    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    from core import data as data_api
    init_data = data_api.load_data()
    mode = (init_data.get("settings", {}) or {}).get("ui_mode", "classic")
    first_mode = mode

    # 云备份自动化:进程级一条线程,与界面模式无关
    threading.Thread(target=_auto_backup_loop, daemon=True,
                     name="cloud-backup").start()

    while True:
        if mode == "modern2":
            # 记录来源界面,2.0 侧栏「返回 1.0 界面」回这里(默认 jimi=日常主界面)
            prev = init_data.get("settings", {}).get("ui_prev_mode") or (
                "jimi" if first_mode == "jimi" else "classic")
            st = init_data.get("settings") or {}
            st["ui_prev_mode"] = prev
            init_data["settings"] = st
            data_api.save_data(init_data)
            from ui import theme_facade
            theme_facade.set_mode("modern2")
            from ui.app_window import MainWindow
            app = MainWindow()
        elif mode == "jimi":
            from ui import theme_facade
            theme_facade.set_mode("jimi")
            from ui.jimi_window import JimiWindow
            app = JimiWindow(init_data)
        else:
            from ui.modern_final import FinalWindow
            app = FinalWindow()

        icon_path = _icon_path()
        if icon_path:
            try:
                app.iconbitmap(icon_path)
            except Exception:
                pass

        icon, tray_q = _build_tray(app, mode)
        if icon is not None:
            _start_tray_poller(app, tray_q)

        if mode in ("classic", "jimi", "modern2"):
            # 三种界面都具备同样的 bridge 刷新接口，共享本地授权通道。
            from core.bridge import start_bridge
            _bridge = start_bridge(app)  # noqa: F841 失败不影响应用

        app.mainloop()

        if icon is not None:
            icon.stop()

        switch = getattr(app, "_switch_ui_mode", None)
        if not switch:
            break  # 正常退出

        # 切换回调已保存界面和结算计时。关闭互斥句柄，再独立重启。
        # onefile 新实例必须有自己的解包目录，不能复用退出进程的 _MEI。
        from core.restart import launch_restart
        _release_mutex()
        launch_restart()
        return


if __name__ == "__main__":
    if '--switch-check' in sys.argv:
        from core.switch_check import run
        sys.exit(run())
    if "--self-check" in sys.argv:
        from core.release_check import run
        sys.exit(run())
    try:
        main()
    except Exception:
        import traceback
        _crash_path = os.path.join(os.environ.get("APPDATA", ""), "KaoyanNotes", "crash.log")
        try:
            with open(_crash_path, "w", encoding="utf-8") as f:
                f.write(traceback.format_exc())
        except Exception:
            pass
        raise
