"""以独立实例重启，避免与退出中的 onefile 进程共用解包目录。"""
import os
from pathlib import Path
import subprocess
import sys


def launch_restart(extra_args=(), environment=None, *, starter=None):
    env=dict(os.environ if environment is None else environment)
    if getattr(sys,'frozen',False):
        command=[sys.executable,*extra_args]
        # PyInstaller >=6.9 的自重启必须显式创建新解包环境。
        # 否则新实例复用旧 _MEI，旧进程清理后文件丢失，或触发安全校验错误。
        env['PYINSTALLER_RESET_ENVIRONMENT']='1'
        cwd=str(Path(sys.executable).parent)
    else:
        entry=Path(__file__).resolve().parents[1]/'main.py'
        command=[sys.executable,str(entry),*extra_args]
        cwd=str(entry.parent)
    options=dict(env=env,cwd=cwd,close_fds=True)
    if sys.platform=='win32':
        options['creationflags']=0x00000008 | 0x00000200
    return (starter or subprocess.Popen)(command,**options)
