"""三种界面的清单输出与工具目录，共用业务口径。"""
from core import data as data_api


def day_checklist_text(data, date):
    lines = [f"【潼讯便签】{date} · 本日清单"]
    for section in data.get("sections", []):
        items = data_api.get_items(data, date, section["key"])
        if not items:
            continue
        done = sum(bool(item.get("done")) for item in items)
        lines.append(f"\n● {section['name']} {done}/{len(items)}")
        for item in items:
            mark = "✓" if item.get("done") else "○"
            prefix = "🔁 " if item.get("kind") == "schedule" else ""
            extras = []
            if item.get("est"):
                extras.append(f"预估{item['est']}分")
            if item.get("due"):
                extras.append(f"截止{item['due']}")
            if item.get("done_at"):
                extras.append((item.get("start_at", "") + " → " if item.get("start_at") else "完成 ") + item["done_at"])
            tail = f"（{' · '.join(extras)}）" if extras else ""
            lines.append(f"  {mark} {prefix}{item['text']}{tail}")
            if item.get("note"):
                lines.append(f"     备注：{item['note']}")
    value = data_api.study_view_seconds(data, date)
    lines.append(f"\n本日学习：{data_api.format_hms(value)}")
    return "\n".join(lines)


# 每个入口都对应一个实际可执行动作；测试同时用于检查三界面功能覆盖。
TOOL_GROUPS = (
    ("安排与记录", (
        ("search", "跨日期搜索", "搜索所有日期的任务、备注和日程"),
        ("schedules", "完整日程编辑", "每日、每周、每月，起止日期与打卡记录"),
        ("major", "主要项目管理", "长期目标、子目标和达成记录"),
        ("calendar", "月历", "查看历史任务并跳转到指定日期"),
        ("diary", "每日复盘", "按日写下进展与感受"),
        ("sleep", "起居记录", "起床、入睡与作息记录"),
        ("reminders", "定时提醒", "学科提醒与每日固定提醒"),
        ("routine", "每日例行", "每天自动补入固定任务"),
    )),
    ("学习与计时", (
        ("focus", "专注工作台", "番茄钟、秒表、活动草稿、休息提示与时间线"),
        ("activity", "学习活动", "写下在做什么，结束后生成完成任务"),
        ("study_key", "计时归属", "把全局计时分配到学科卡片"),
        ("manual_add", "手动补记", "补记线下学习时间并选择学科"),
        ("manual_reduce", "修正时长", "减去误记时长，最低为零"),
        ("study_goal", "每日学习目标", "设置目标分钟数并跟踪进度"),
        ("test_timer", "模拟考试计时", "独立秒表、记录备注与 CSV 导出"),
        ("countdown", "考试倒计时", "设置考试日期，开关桌面挂件"),
    )),
    ("复盘与数据", (
        ("plan", "本日行动建议", "15 / 30 / 60 分钟安排与计划复制"),
        ("stats", "统计工作台", "学习指标、热力图、时间线与成就"),
        ("reports", "完整报表与本地恢复", "周目标、周复盘、战报、CSV、体检和本地快照"),
        ("copy_day", "复制本日清单", "含周期日程、备注与本日时长"),
        ("trash", "回收站", "恢复误删的任务与日程"),
        ("cloud", "云备份与恢复", "OneDrive / Google Drive 备份入口"),
        ("import", "导入任务表", "从 Excel / CSV 按日期与学科导入"),
        ("export", "导出 Excel", "导出日程与每日完成记录"),
    )),
    ("界面与助教", (
        ("ai", "AI 助教", "答疑、复盘与生成待办任务"),
        ("ai_settings", "模型设置", "管理助教模型与供应商"),
        ("section", "新建学科分类", "卡片菜单支持排序、改名、筛选和折叠"),
        ("font", "更换字体", "使用本机字体"),
        ("background", "背景与卡片图片", "自定义图片、透明度与完成音效"),
        ("custom_theme", "主题与自定义配色", "完整主题库、渐变预设与自选强调色"),
        ("pin", "窗口置顶", "让当前窗口保持在其他窗口上方"),
        ("float", "桌面悬浮便签", "主窗之外查看任务并勾选完成"),
    )),
)
