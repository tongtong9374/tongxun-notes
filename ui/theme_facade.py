# -*- coding: utf-8 -*-
"""主题门面 (theme facade):双组件树合一的注入点。

背景(见 OVERNIGHT_QA/reviews/components_merge.md 与 themes_audit.md):
ui/components/ 与 ui/components_classic/ 九对同名组件中,有三对
(ai_assistant_view/header/schedule_view)逐字节只差主题 import 一行。
合一后组件统一 `from ui.theme_facade import Theme`,运行时按当前界面
转发到对应访问器:

- ui_mode="modern2"(或 classic 回退)→ ui.theme.Theme(多主题可切换)
- ui_mode="jimi"                    → ui.theme.Theme(与完整工作区共享全部主题)

组件内部代码零改动(属性/方法都是运行时取值,由 __getattr__ 转发);
调色板"值"不同的问题由"按 ui_mode 运行时注入"解决,不是换文件。

窗口注册:set_mode 在 main.py 界面循环与两个窗口 __init__ 中调用;
未注册时(测试/工具直接构造组件)按落盘 settings 推断,推断失败回退
modern2。进程内同一时刻只有一个界面,全局单例安全。
"""
import importlib

_TARGETS = {
    "modern2": "ui.theme",
    "classic": "ui.theme",        # classic 不构造合并组件,防御性映射
    "jimi": "ui.theme",
}
_mode = {"v": None}


def set_mode(mode):
    """注册当前界面(窗口构造/main.py 循环时调用)。未知值回退 modern2。"""
    _mode["v"] = mode if mode in _TARGETS else "modern2"


def _infer_mode():
    try:
        from core import data as data_api
        settings = data_api.load_data(data_api.DATA_FILE).get("settings") or {}
        mode = settings.get("ui_mode", "modern2")
    except Exception:
        mode = "modern2"
    return mode if mode in _TARGETS else "modern2"


def get_theme():
    """返回当前界面应使用的主题访问器(类对象)。"""
    if _mode["v"] is None:
        set_mode(_infer_mode())
    mod = importlib.import_module(_TARGETS[_mode["v"]])
    return mod.Theme


class _ThemeFacade:
    """轻量转发单例:Theme.X → 当前访问器的 X(属性与方法同路)。"""

    def __getattr__(self, name):
        return getattr(get_theme(), name)


Theme = _ThemeFacade()
