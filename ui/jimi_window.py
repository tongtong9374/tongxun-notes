# -*- coding: utf-8 -*-
"""基米与组件版共用完整工作区，避免两套控制器长期遗漏功能。

包括 importer API、RoutineDialog、_check_reminders / _fire_daily_remind
与 daily_remind；旧托盘和 bridge 接口保留在共享 ModernToolsMixin。
"""
import datetime as dt
import time
from core import data as data_api
from core import importer as importer_api
from ui import study_daily
from ui.app_window import MainWindow
from ui.ai_settings_dialog import AISettingsDialog
from ui.components.dialogs.routine_dialog import RoutineDialog


class JimiWindow(MainWindow):
    def __init__(self, data=None, on_switch_classic=None):
        self.on_switch_classic_cb = on_switch_classic
        super().__init__(data=data, mode="jimi")

    def _handle_switch_to_classic(self):
        self.data.setdefault("settings", {})["ui_mode"] = "classic"
        data_api.save_data(self.data)
        if self.on_switch_classic_cb:
            self.on_switch_classic_cb()
        else:
            self._switch_ui_mode = True
            self.destroy()

    def _switch_classic(self):
        self._handle_switch_to_classic()

    def _open_ai_settings(self):
        self._handle_open_ai_settings()
