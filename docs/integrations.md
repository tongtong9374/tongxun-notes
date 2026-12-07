# 2.0.1 接口手册

潼讯便签是日常任务和时间记录工具，不限于备考。可以把**同一份已保存快照**接到日历、报表、看板、自动化工具，或自己的程序。选一种入口即可，不需要启动桌面窗口。

![本地快照到不同集成入口](images/integration-map.png)

## 1. 接口总表

| 接入方式 | 入口 | 适用例子 |
| --- | --- | --- |
| Python | `read_snapshot`、`read_stream`、`query`、`dispatch` | 自写应用、SQLite、定时任务和任意传输适配器 |
| 命令行 | `list`、`export`、`serve` | PowerShell、任务计划程序、CI、其他程序调用 |
| 文件 / 管道 | UTF-8 JSON、CSV、iCalendar；标准输入和输出 | Excel/Power BI、静态网站构建、日历导入、n8n |
| 本机 HTTP | 手动开启的只读 JSON API | 同一台电脑上的仪表盘、自动化或其他语言客户端 |
| 旧版桌面桥 | 本机桌面程序自带的历史接口 | 已有受信客户端的兼容接入；不作公网 API |

2.0.1 带有独立的 `TongxunNotes-Export.exe`，无需安装 Python。源码可运行 `python -m integrations`；两者参数相同。没有提供通用第三方授权，也不会自动联网、同步、添加计划任务或替你写回桌面数据。

## 2. 数据集与字段

JSON 统一返回 `{"schema_version":"1.0","dataset":"focus","rows":[...]}`。按日期升序；日期使用 `YYYY-MM-DD`，起止都包含，最多 366 天。默认今天，按执行机器的本地日历日期，不自动换时区。CSV 列与下表相同（不包含 JSON 外层字段）。JSON/CSV 使用 UTF-8。查无时长或计数时为零；无日记返回空字符串；当天没有安排时不产生 agenda 行。

| 数据集 | 每行字段 | 边界 |
| --- | --- | --- |
| `focus` | `date`、`seconds` | 已落盘总秒数，向下取整；不含尚未结算的计时 |
| `tasks` | `date`、`total`、`completed` | 普通任务计数，不包含周期日程；不含标题、备注或分类名 |
| `schedules` | `date`、`total`、`completed` | 当天出现的日程；沿用桌面端的月末规则；不含标题或备注 |
| `agenda` | `date`、`kind`、`title`、`completed`、`uid` | 普通任务与日程分行，需显式允许正文；`kind` 为 `task` 或 `schedule` |
| `reviews` | `date`、`text` | 日记正文，需显式允许；不包含账号、密钥或其他设置 |

不返回应用配置、备份、配对数据或任务备注。标题和日记仍可能含有个人资料，确认收件方后再分享。建议用备份快照，不把活跃数据文件直接同步到公网。版本字段的主版本变更才表示不兼容；消费端应忽略新增字段。

## 3. 命令行、文件和跨语言调用

在 Windows PowerShell 中（把日期和文件名换成自己的）：

```powershell
.\TongxunNotes-Export.exe list
.\TongxunNotes-Export.exe export focus --input .\snapshot.json --start 2026-01-01 --end 2026-01-07 --format csv --output .\weekly.csv
.\TongxunNotes-Export.exe export agenda --input .\snapshot.json --start 2026-01-01 --end 2026-01-31 --allow-private-text --format ics --output .\agenda.ics
.\TongxunNotes-Export.exe export reviews --input .\snapshot.json --start 2026-01-01 --allow-private-text --output .\review.json
```

- 输入需明确指定，支持本地 `data.json` 或同结构快照；`--input -` 读 UTF-8 标准输入，便于其他程序直接传入字节；不写源文件。
- 未指定 `--output` 写标准输出；指定后仅创建新文件，拒绝覆盖。成功退出码为 0；参数或输入错误为 2。用定时任务时，先检查退出码，再传递结果。
- CSV 可导入 Excel 等工具；正文像公式时会加前缀防止表格程序执行，保留原文请用 JSON。
- iCalendar 仅用于 `agenda`，每条是其所属日期的全天事件，不猜几点开始。重复任务按范围展开而非创建无限循环。用 [iCalendar 格式](https://www.rfc-editor.org/rfc/rfc5545.html) 导入；这是静态文件，不会自动订阅。普通任务无固定内部 ID 时基于位置生成 UID，调换任务位置后重新导入可能要先清理旧事件。

## 4. Python 及自定义适配器

```python
from integrations import read_snapshot, query, dispatch

snapshot = read_snapshot("snapshot.json")
by_day = query(snapshot, "focus", "2026-01-01", "2026-01-07")

def my_sink(envelope):
    # 改成你自己的本地存档、数据库写入或经过授权的 Webhook。
    return len(envelope["rows"])

count = dispatch(snapshot, "tasks", "2026-01-01", sink=my_sink)
```

| 符号 | 作用 |
| --- | --- |
| `SCHEMA_VERSION` / `DATASETS` | 当前版本及字段顺序；`list` 可机器读取 |
| `read_snapshot(path)` / `read_stream(stream)` | 只读 UTF-8 JSON 文件或二进制流，限制 32 MiB |
| `query(snapshot, dataset, start, end=None, *, allow_private_text=False)` | 纯查询；不改入参、不发送网络请求 |
| `dispatch(..., *, sink, allow_private_text=False)` | 同样的查询结果交给传入的单参数函数；返回该函数的结果，不吞异常和不自动重试 |
| `integrations.calendar.render_agenda(rows)` | 将已许可的 agenda 行转成全天 iCalendar 文本 |
| `integrations.http_local.create_server(path, token, port=0)` | 返回未启动的 HTTPServer；测试可用端口 0，调用方负责启停 |

**接不同目的地**：把 JSON 送到 Power BI 或自己的仪表盘；把 CSV 送到表格；把 ICS 导入日历；用 Python 回调把计数写入本地数据库，或通过经用户授权的适配器发送到 Notion、n8n、Webhook 等。远程系统的身份认证、去重、重试和同意由接收端适配器管理，潼讯便签不会代填密钥或连接这些服务。

## 5. 本机 HTTP（可选）

```powershell
$env:TONGXUN_EXPORT_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
.\TongxunNotes-Export.exe serve --input .\snapshot.json --port 8765
```

在同一台机器上调用 `http://127.0.0.1:8765`；每次请求携带 `Authorization: Bearer <你设置的令牌>`。客户端要安全取得同一令牌；不要把它写进 URL、共享截图和代码仓库。按 Ctrl+C 停服。接口仅绑定 IPv4 回环，拒绝跨来源请求和非回环 Host，禁止直接代理到公网。

| 方法与路径 | 返回 |
| --- | --- |
| `GET /v1/datasets` | 支持的聚合数据集及列清单 |
| `GET /v1/focus?start=YYYY-MM-DD&end=YYYY-MM-DD` | 已保存的总秒数 |
| `GET /v1/tasks?start=YYYY-MM-DD&end=YYYY-MM-DD` | 普通任务完成数 |
| `GET /v1/schedules?start=YYYY-MM-DD&end=YYYY-MM-DD` | 周期日程完成数 |

`end` 可省略；每次请求从指定快照刷新。缺令牌或不匹配返回 401；跨来源或 Host 不匹配为 403；错误日期参数为 400；不可读快照为 503。此服务没有写入路由，也没有 agenda 或日记接口。

## 6. 旧版桌面桥（仅兼容）

此桥与上面的只读服务不是同一个。桌面程序运行时监听回环地址，受信本机客户端通过 `X-Bridge-Token` 鉴权；如不使用，可在应用设置数据中将 `bridge_enabled` 设为 `false` 后重启。不要转发给浏览器前端、分享令牌或把桥接到公网。

| 旧接口 | 用途 |
| --- | --- |
| `GET /health` | 存活探测，不含用户内容 |
| `GET /status` | 当前计时和任务状态 |
| `GET /data` | 完整内存快照，含可能敏感的数据；新接入应优先用聚合导出 |
| `POST /op` | 受信本机客户端的原有操作：`study.add`、`study.reduce`、`study.start`、`study.set_key`、`study.pause`、`task.add`、`task.toggle`、`task.delete`（进回收站）、`window.show`。请求体为 `{"op": "...", "args": {...}}`；以 [桌面桥实现](../core/bridge.py) 为准。写操作应先经使用者同意。 |

项目的 AI 助教和云备份属于用户自己选择的出站服务，不是开放给集成方的入口。Android 和局域网手机遥控不是本版发行内容。
