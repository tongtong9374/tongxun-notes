# 2.0.1 接口手册

2.0.1 把桌面端的任务、周期日程、专注时长和复盘统一收口为只读数据接口。你可以直接读取**一份本地快照**，在不启动桌面窗口、甚至不安装 Python 环境的情况下，把统计结果喂给表格、日历、仪表盘或自动化脚本。

![本地快照到不同集成入口](images/integration-map.png)

---

## 1. 接入方式总览

| 接入方式 | 核心入口 | 常见用途 |
| --- | --- | --- |
| 独立命令行 | `list` / `export` / `serve` | PowerShell 脚本、Windows 计划任务、外部程序调用 |
| 文件与管道 | UTF-8 JSON / CSV / iCalendar、stdin / stdout | Excel / Power BI 报表、系统日历订阅导入、n8n |
| Python SDK | `read_snapshot` / `read_stream` / `query` / `dispatch` | 写入本地 SQLite、定时汇总、接自定义 Webhook |
| 本机 HTTP | 手动开启的只读 JSON API (`127.0.0.1`) | 同机桌面仪表盘、浏览器插件或其他语言客户端 |
| 兼容桌面桥 | `core/bridge.py` 随桌面端启动的旧版回环接口 | 仅用于兼容既有的本机受控工具；新项目请用上面四种 |

发布包里已附带单文件可执行程序 `TongxunNotes-Export.exe`；源码运行 `python -m integrations` 与之参数完全一致。整个集成模块 **不会主动联网、不会修改原库、也不会自行创建后台同步任务**。

---

## 2. 五类数据集与隐私闸门

所有 JSON 接口统一返回如下信封结构（日期升序，格式 `YYYY-MM-DD`，起止均包含，单次最多跨越 366 天，默认查执行机器当天的本地日期）：

```json
{"schema_version": "1.0", "dataset": "focus", "rows": [...]}
```

CSV 与下表列名一致（不含外层信封字段），统一使用 UTF-8 编码。查无记录时秒数或计数记为 `0`，无日记返回空字符串，当天没有任何安排则不生成 `agenda` 行。

| 数据集 | 包含字段 | 口径与隐私边界 |
| --- | --- | --- |
| `focus` | `date`, `seconds` | 已落盘专注总秒数（向下取整），不含尚未结束结算的实时计时 |
| `tasks` | `date`, `total`, `completed` | 普通待办计数，不含周期日程；不暴露任务标题、备注或分类名 |
| `schedules` | `date`, `total`, `completed` | 当天命中的周期日程计数（沿用桌面端月末对齐规则）；不暴露标题与备注 |
| `agenda` | `date`, `kind`, `title`, `completed`, `uid` | 普通任务（`task`）与周期日程（`schedule`）明细；**需显式放行正文** |
| `reviews` | `date`, `text` | 每日复盘日记正文；**需显式放行正文**，不含账号、密钥或其他配置 |

> [!NOTE]
> 接口永远不会输出应用配置、备份压缩包、配对凭据或任务备注；不过 `agenda` 标题和 `reviews` 正文仍可能含有私人信息，对外传输前请确认接收方。建议始终对备份快照做只读提取，不要把活跃中的 `data.json` 直接暴露给公网。消费端应忽略 `schema_version` 主版本未变时的新增字段。

---

## 3. 命令行、文件与管道用法

在 Windows PowerShell 中直接调用（把路径和日期换成你自己的）：

```powershell
# 查看支持的数据集与 Schema 信息
.\TongxunNotes-Export.exe list

# 导出近一周专注秒数为 CSV
.\TongxunNotes-Export.exe export focus --input .\snapshot.json --start 2026-01-01 --end 2026-01-07 --format csv --output .\weekly.csv

# 显式放行标题，导出整月日程为标准 iCalendar (.ics)
.\TongxunNotes-Export.exe export agenda --input .\snapshot.json --start 2026-01-01 --end 2026-01-31 --allow-private-text --format ics --output .\agenda.ics

# 显式放行正文，导出每日复盘 JSON
.\TongxunNotes-Export.exe export reviews --input .\snapshot.json --start 2026-01-01 --allow-private-text --output .\review.json
```

**使用细节：**
- **标准流管道**：传入 `--input -` 可直接从 stdin 读取 UTF-8 JSON；省略 `--output` 则直接写向 stdout，方便与其他命令串联。
- **防覆盖保护**：指定 `--output` 时只创建新文件，若目标已存在会拒绝覆盖；正常退出码为 `0`，参数或输入校验失败返回 `2`（写自动化脚本时请先判退出码）。
- **Excel 公式防护**：导出 CSV 时若文本开头类似表格公式，会自动添加安全前缀避免执行；需要原样文本请改用 JSON。
- **iCalendar 规则**：仅适用于 `agenda`，每条输出为所属日期的全天事件（按 [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545.html) 展开范围内的重复日程），不猜具体小时。注意：无固定 ID 的普通任务按位置生成 UID，调整顺序后若重复导入同一个 `.ics`，可能需要先清理旧事件。

---

## 4. Python SDK 与自定义适配器

```python
from integrations import read_snapshot, query, dispatch

snapshot = read_snapshot("snapshot.json")
by_day = query(snapshot, "focus", "2026-01-01", "2026-01-07")

def my_sink(envelope):
    # 在这里接入你自己的本地 SQLite、Notion 或受控 Webhook
    return len(envelope["rows"])

count = dispatch(snapshot, "tasks", "2026-01-01", sink=my_sink)
```

| 导出符号 | 用途说明 |
| --- | --- |
| `SCHEMA_VERSION` / `DATASETS` | 当前 Schema 版本号与各数据集列定义；`list` 命令输出同源结构 |
| `read_snapshot(path)` / `read_stream(stream)` | 只读加载 UTF-8 JSON 文件或二进制流，限制最大 32 MiB |
| `query(snapshot, dataset, start, end=None, *, allow_private_text=False)` | 纯内存查询，不改入参、不发起任何网络请求 |
| `dispatch(..., *, sink, allow_private_text=False)` | 将查询结果交给单参数回调函数 `sink` 并原样返回其返回值；不吞异常也不擅自重试 |
| `integrations.calendar.render_agenda(rows)` | 将已授权的 `agenda` 行渲染为全天 iCalendar 文本 |
| `integrations.http_local.create_server(path, token, port=0)` | 构造未启动的 `HTTPServer`（传 `port=0` 便于测试），启停生命周期由调用方掌管 |

如果你的下游是 Notion、n8n 或外部 Webhook，认证凭据、请求重试和去重逻辑全部由你自己的 `sink` 适配器负责，潼讯便签本身不会代管或上传任何密钥。

---

## 5. 本机只读 HTTP 服务（可选）

```powershell
$env:TONGXUN_EXPORT_TOKEN = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
.\TongxunNotes-Export.exe serve --input .\snapshot.json --port 8765
```

服务仅监听 `http://127.0.0.1:8765`，按 `Ctrl+C` 随时停止。所有请求必须在请求头携带 `Authorization: Bearer <你设置的令牌>`（切勿把令牌拼进 URL、写死进仓库或发到公开截图）。接口拒绝跨源请求与非回环 Host，请勿直接反代到公网。

| 路由 | 返回内容 |
| --- | --- |
| `GET /v1/datasets` | 支持的聚合数据集与字段定义 |
| `GET /v1/focus?start=YYYY-MM-DD&end=YYYY-MM-DD` | 已落盘专注秒数 |
| `GET /v1/tasks?start=YYYY-MM-DD&end=YYYY-MM-DD` | 普通任务总数与完成数 |
| `GET /v1/schedules?start=YYYY-MM-DD&end=YYYY-MM-DD` | 周期日程总数与完成数 |

`end` 参数可省略（默认只查 `start` 当天）；每次请求实时从指定快照读取最新内容。状态码约定：`401` 缺令牌或令牌不匹配、`403` 跨源或 Host 非法、`400` 日期参数无效、`503` 快照不可读。此服务没有写入路由，也不开放 `agenda` 与 `reviews`。

---

## 6. 旧版桌面桥（仅限本机兼容）

桌面主程序运行时可附带监听回环地址的兼容桥（与上面独立的只读 HTTP 服务不是同一个进程），通过 `X-Bridge-Token` 鉴权。如不需要本机联调，可在应用设置数据里将 `bridge_enabled` 设为 `false` 后重启。严禁将桌面桥转发给公网或未受信任的浏览器页面。

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 存活探测，不含用户任务数据 |
| `GET /status` | 当前计时器状态与任务摘要 |
| `GET /data` | 完整内存快照（含敏感内容，新接入请改用聚合导出） |
| `POST /op` | 受控操作入口：`study.add`、`study.reduce`、`study.start`、`study.set_key`、`study.pause`、`task.add`、`task.toggle`、`task.delete`（移入回收站）、`window.show`。请求体格式为 `{"op": "...", "args": {...}}`，具体字段以 [桌面桥源码](../core/bridge.py) 为准；写操作务必先经使用者确认。 |

> 应用内的 AI 助教和云备份属于桌面端主动出站能力，不作为对外开放的集成接口；Android 端与局域网手机遥控暂不在本次发行范围内。
