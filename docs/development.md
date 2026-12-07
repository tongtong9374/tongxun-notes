# 源码结构与本地构建（Windows）

## 目录速览

| 路径 | 职责 |
| --- | --- |
| `main.py` | 单实例互斥锁、界面启动分发、系统托盘菜单、界面互切重启与自检入口 |
| `core/data.py` | 任务、周期日程、专注秒数与本机 JSON 数据存读 |
| `core/planner.py` | 根据预估耗时、置顶与截止时间计算空档推荐与行动清单 |
| `core/workspace.py` | 三套界面共用的工具目录与当日清单生成 |
| `core/bridge.py` | 本机回环配对桥（仅供受控本机工具联调，切勿暴露至公网） |
| `ui/` | 经典版、基米版、2.0 组件版窗口及共用组件 |
| `integrations/` | 2.0.1 只读快照查询、CSV/JSON/ICS 导出与本机 HTTP 服务 |
| `export_notes.py` | 独立导出器 `TongxunNotes-Export.exe` 打包入口 |

## 本地运行、自检与打包

当前在 Windows 11 x64 + Python 3.14 环境通过验证：

```powershell
# 1. 创建虚拟环境并安装构建依赖
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt

# 2. 运行核心与集成单元测试
.\.venv\Scripts\python.exe -m unittest discover -s tests

# 3. 隔离环境自检（使用临时库，不碰真实数据与托盘/云同步）
.\.venv\Scripts\python.exe main.py --self-check

# 4. 打包桌面主程序
Push-Location 打包工具
..\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath ..\dist --workpath ..\build 潼讯便签2.0.spec
Pop-Location

# 5. 单独打包命令行导出器
.\.venv\Scripts\python.exe -m PyInstaller --onefile --console --name TongxunNotes-Export export_notes.py
```

`--self-check` 会在临时目录和隔离窗口会话中校验启动与切换逻辑，需要可用的 Windows 桌面会话；如测试失败，请勿强制切回真实用户数据目录执行。

## 关于发布副本与许可

- 本公开仓库仅保留 Windows 桌面程序、导出模块、核心回归测试与文档；个人便签、授权凭据、旧日志、中间构建产物与手机遥控模块均未纳入。
- 第三方依赖保留各自上游许可证（其中打包用到的 `pystray` 为 LGPL 许可，可按其条款替换或重建）；项目仓库本身暂未附带开源许可证文件。
- 导出接口字段与调用演示见 [接口手册](integrations.md)。
