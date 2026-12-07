"""显式隔离入口：真实窗口回调和真实 EXE 进程链的切换验收。

只接受测试驱动创建的临时目录与随机标记，不加载正式数据库、托盘或云服务。
"""
import ctypes
from ctypes import wintypes
import datetime as dt
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

MODES=('classic','jimi','classic','jimi','classic','modern2','jimi','classic','modern2','classic')


def _start_hidden(command,*,env,cwd=None,creationflags=0x8|0x200,close_fds=True):
    """只改变测试子进程所在桌面，重启命令和环境由正常 helper 提供。"""
    import subprocess
    from types import SimpleNamespace
    class Startup(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('lpReserved',wintypes.LPWSTR),('lpDesktop',wintypes.LPWSTR),
                  ('lpTitle',wintypes.LPWSTR),('dwX',wintypes.DWORD),('dwY',wintypes.DWORD),
                  ('dwXSize',wintypes.DWORD),('dwYSize',wintypes.DWORD),('dwXCountChars',wintypes.DWORD),
                  ('dwYCountChars',wintypes.DWORD),('dwFillAttribute',wintypes.DWORD),('dwFlags',wintypes.DWORD),
                  ('wShowWindow',wintypes.WORD),('cbReserved2',wintypes.WORD),('lpReserved2',ctypes.c_void_p),
                  ('hStdInput',wintypes.HANDLE),('hStdOutput',wintypes.HANDLE),('hStdError',wintypes.HANDLE)]
    class Process(ctypes.Structure):
        _fields_=[('process',wintypes.HANDLE),('thread',wintypes.HANDLE),('pid',wintypes.DWORD),('tid',wintypes.DWORD)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateProcessW.argtypes=[wintypes.LPCWSTR,wintypes.LPWSTR,ctypes.c_void_p,ctypes.c_void_p,wintypes.BOOL,
                                   wintypes.DWORD,ctypes.c_void_p,wintypes.LPCWSTR,ctypes.POINTER(Startup),ctypes.POINTER(Process)]
    kernel.CreateProcessW.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    startup=Startup();startup.cb=ctypes.sizeof(startup);startup.lpDesktop='ZCodeQuietTests'
    startup.dwFlags=1;startup.wShowWindow=0
    process=Process()
    environment=ctypes.create_unicode_buffer('\0'.join(f'{key}={value}' for key,value in sorted(env.items(),key=lambda pair:pair[0].upper()))+'\0\0')
    line=ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    if not kernel.CreateProcessW(command[0],line,None,None,False,creationflags|0x400,environment,cwd,ctypes.byref(startup),ctypes.byref(process)):
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.CloseHandle(process.thread);kernel.CloseHandle(process.process)
    return SimpleNamespace(pid=process.pid)


def _bind_test_desktop():
    user=ctypes.WinDLL('user32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    user.OpenDesktopW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
    user.OpenDesktopW.restype=wintypes.HANDLE
    user.SetThreadDesktop.argtypes=[wintypes.HANDLE]
    user.SetThreadDesktop.restype=wintypes.BOOL
    user.GetThreadDesktop.argtypes=[wintypes.DWORD]
    user.GetThreadDesktop.restype=wintypes.HANDLE
    user.GetUserObjectInformationW.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD)]
    desk=user.OpenDesktopW('ZCodeQuietTests',0,False,0x10000000)
    if not desk or not user.SetThreadDesktop(desk):
        raise RuntimeError('切换验收无法绑定隐藏桌面，已中止')
    name=ctypes.create_unicode_buffer(256)
    needed=wintypes.DWORD()
    handle=user.GetThreadDesktop(kernel.GetCurrentThreadId())
    if not user.GetUserObjectInformationW(handle,2,name,ctypes.sizeof(name),ctypes.byref(needed)) or name.value.lower()!='zcodequiettests':
        raise RuntimeError('切换验收桌面核验失败')
    return name.value


def run():
    root=None
    folder=None
    row={}
    try:
        folder=Path(os.environ['TXNOTE_SWITCH_CHECK_DIR']).resolve()
        assert folder.parent==Path(tempfile.gettempdir()).resolve()
        assert folder.name.startswith('TongXunSwitchCheck_')
        marker=json.loads((folder/'guard.json').read_text(encoding='utf-8'))
        nonce=os.environ['TXNOTE_SWITCH_CHECK_NONCE']
        assert marker['nonce']==nonce and len(nonce)==32
        stage=int(os.environ.get('TXNOTE_SWITCH_CHECK_STAGE','0'))
        assert 0<=stage<len(MODES)
        row=dict(stage=stage,mode=MODES[stage],pid=os.getpid(),frozen=bool(getattr(sys,'frozen',False)),
                 mei=getattr(sys,'_MEIPASS',None),desktop=_bind_test_desktop(),success=False,callback_errors=[])
        os.environ['TXNOTE_QUIET_TEST']='1'
        from core import data as api
        api.DATA_DIR=str(folder/'data')
        api.DATA_FILE=str(folder/'data/data.json')
        today=dt.date.today().isoformat()
        history=(dt.date.today()-dt.timedelta(days=1)).isoformat()
        if stage==0:
            data=api._default_data()
            data['settings'].update(ui_mode=MODES[0],cdw_on=False,bridge_enabled=False,sound_on_done=False)
            api.add_task(data,today,'math','切换验收保留任务')
            data['study_time']={today:1234,history:456}
            api.save_data(data)
        data=api.load_data()
        assert data['settings']['ui_mode']==MODES[stage]
        assert api.get_study_seconds(data,history)==456
        assert api.get_study_seconds(data,today)>=1234
        assert any(task['text']=='切换验收保留任务' for task in data['days'][today]['math'])
        import main
        main.MUTEX_NAME='Local\\TongXunSwitchCheck_'+nonce
        assert main._acquire_single_instance(),'旧实例互斥句柄未释放'
        from ui.modern_final import FinalWindow
        from ui.jimi_window import JimiWindow
        from ui.app_window import MainWindow
        cls={'classic':FinalWindow,'jimi':JimiWindow,'modern2':MainWindow}[MODES[stage]]
        root=cls()
        root.withdraw()
        root.report_callback_exception=lambda *err:row['callback_errors'].append(''.join(traceback.format_exception(*err)))
        root.update_idletasks()
        root.update()
        # 在计时运行中通过实际切换回调退出，验证尾数和历史记录未丢失。
        root.toggle_study_timer()
        def finish():
            try:
                if stage==len(MODES)-1:
                    root.destroy()
                else:
                    target=MODES[stage+1]
                    if target=='jimi':
                        root._switch_to_jimi()
                    elif target=='classic' and MODES[stage]=='jimi':
                        root._handle_switch_to_classic()
                    else:
                        from ui.workspace_tools import FullToolbox
                        FullToolbox(root)._switch(target)
            except Exception:
                row['callback_errors'].append(traceback.format_exc())
                root.destroy()
        root.after(250,finish)
        root.mainloop()
        saved=api.load_data()
        assert not row['callback_errors'],row['callback_errors']
        assert api.get_study_seconds(saved,history)==456
        row['study_today']=api.get_study_seconds(saved,today)
        row['success']=True
        main._release_mutex()
        if stage<len(MODES)-1:
            assert getattr(root,'_switch_ui_mode',False)
            assert saved['settings']['ui_mode']==MODES[stage+1]
            env=dict(os.environ,TXNOTE_SWITCH_CHECK_STAGE=str(stage+1))
            if os.environ.get('TXNOTE_SWITCH_CHECK_LEGACY')=='1':
                # 仅隔离验收入口保留旧启动方式，用于复现回归；正常启动不走此分支。
                import subprocess
                command=[sys.executable,'--switch-check'] if getattr(sys,'frozen',False) else [sys.executable,str(Path(main.__file__).resolve()),'--switch-check']
                child=_start_hidden(command,env=env)
            else:
                from core.restart import launch_restart
                child=launch_restart(('--switch-check',),env,starter=_start_hidden)
            row['spawn_pid']=child.pid
        (folder/f'stage_{stage:02}.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
        return 0
    except Exception:
        row.update(success=False,error=traceback.format_exc())
        if folder is not None and folder.is_dir() and folder.name.startswith('TongXunSwitchCheck_'):
            (folder/'error.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
        if root is not None:
            try: root.destroy()
            except Exception: pass
        return 1
