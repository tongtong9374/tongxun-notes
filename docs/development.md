# 开发与构建（Windows）

| 组件 | 职责 |
| --- | --- |
| `main.py` | 单实例、启动所选界面、托盘、界面切换与自检入口 |
| `core/data.py` | 任务、周期日程、专注记录与本机数据存读 |
| `core/planner.py` | 从当日任务计算行动建议与空档安排 |
| `core/workspace.py` | 三套界面共用的工具目录和本日清单输出 |
| `ui/` | 经典、基米和组件版的窗口、交互及共用部件 |
| `core/bridge.py` | 本机配对桥，监听回环地址；不应直接暴露到公网 |

已在 Windows 11 x64、Python 3.14 上构建和自检。手机遥控服务端和 APK 不在此版本发布范围。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe main.py --self-check
Push-Location 打包工具
..\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath ..\dist --workpath ..\build 潼讯便签2.0.spec
Pop-Location
```

`--self-check` 尝试在隔离桌面和临时数据库中检查，不启动正式应用的托盘、云备份或本机桥。需 Windows 桌面会话；测试失败时不要切换到真实数据目录强行执行。

第三方组件保留其上游许可。构建依赖中有 LGPL 第三方组件（pystray），允许按上游许可修改、替换并重建该组件。项目自身未附开源许可证。

## 首次公开整理

发布副本只保留 Windows 桌面程序、建置入口、核心回归测试和说明。已移除无引用的旧渐变、背景特效、缓动及 CSV 导出辅助函数；现有主题、Excel 导出和回归仍保留。私有数据、备份、日志、旧构建和配对配置未纳入仓库。


独立导出器使用同一套构建依赖，返回仓库根目录后可单独构建：

    .\.venv\Scripts\python.exe -m PyInstaller --onefile --console --name TongxunNotes-Export export_notes.py

接口说明和接入演示见 [接口手册](integrations.md)。
