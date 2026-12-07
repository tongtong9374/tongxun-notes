# -*- coding: utf-8 -*-
"""云备份通道一:OneDrive(本地快照,OneDrive 客户端自动上传)。

2.0 起云传输只走两条通道:
1. OneDrive —— 数据经 junction 实体存 OneDrive(自动同步),本模块另外提供
   带时间戳的快照备份(轮转保留),写入 OneDrive\潼讯便签2.0同步\backups。
2. Google Drive —— 见 core/gdrive.py(OAuth REST,纯标准库)。
旧 WebDAV/自建服务器通道已移除。

纯标准库,不依赖 OneDrive 客户端 API:备份=写本地 OneDrive 目录内的文件,
上传由 OneDrive 客户端负责;恢复=读快照文件。
"""
import datetime as dt
import json
import os
import re
import tempfile
import threading
from functools import wraps

from core.data import DATA_DIR, DATA_FILE, ONEDRIVE_SYNC_DIRNAME, onedrive_root

SNAPSHOT_RE = re.compile(r"^data_(\d{8})_(\d{6})(?:_(\d+))?\.json$")
DEFAULT_KEEP = 30
_SNAPSHOT_LOCK = threading.RLock()


def _locked_snapshots(func):
    """手动备份与后台自动备份共享命名/发布/轮转临界区。"""
    @wraps(func)
    def call(*args, **kwargs):
        with _SNAPSHOT_LOCK:
            return func(*args, **kwargs)
    return call


class CloudError(Exception):
    pass


def sync_dir():
    """OneDrive 实体同步目录(数据 junction 目标)。"""
    root = onedrive_root()
    if not root:
        return None
    return os.path.join(root, ONEDRIVE_SYNC_DIRNAME)


def backup_dir():
    """OneDrive 备份快照目录(不存在则创建)。"""
    sd = sync_dir()
    if not sd:
        return None
    bd = os.path.join(sd, "backups")
    try:
        os.makedirs(bd, exist_ok=True)
    except OSError:
        return None
    return bd


def _snap_name(now=None):
    now = now or dt.datetime.now()
    return now.strftime("data_%Y%m%d_%H%M%S.json")


@_locked_snapshots
def onedrive_backup(data=None, keep=DEFAULT_KEEP, src_path=None):
    """把当前数据写一份时间戳快照进 OneDrive backups,轮转保留 keep 份。

    返回快照绝对路径;OneDrive 不在位抛 CloudError。"""
    bd = backup_dir()
    if not bd:
        raise CloudError("未找到 OneDrive 目录,快照备份不可用")
    if data is None:
        if not os.path.exists(src_path or DATA_FILE):
            raise CloudError("本地数据文件尚不存在,无法备份")
        with open(src_path or DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    name = _snap_name()
    path = os.path.join(bd, name)
    # 同秒重名极罕见:追加序号,绝不久等
    i = 0
    while os.path.exists(path):
        i += 1
        path = os.path.join(bd, name[:-5] + f"_{i}.json")
    # 完整写入临时文件后再发布，失败的半份 JSON 不出现在恢复列表。
    fd, pending = tempfile.mkstemp(prefix=".snapshot_", suffix=".tmp", dir=bd)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(pending, path)
    finally:
        if os.path.exists(pending):
            try:
                os.remove(pending)
            except OSError:
                pass
    onedrive_prune(keep)
    return path


@_locked_snapshots
def onedrive_backups():
    """列出全部快照,新→旧。[{name,path,mtime,size}]。"""
    bd = backup_dir()
    if not bd:
        return []
    out = []
    for fn in os.listdir(bd):
        m = SNAPSHOT_RE.match(fn)
        if not m:
            continue
        p = os.path.join(bd, fn)
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"name": fn, "path": p, "mtime": st.st_mtime,
                    "size": st.st_size, "_mtime_ns": st.st_mtime_ns})
    out.sort(key=lambda x: (x["_mtime_ns"],
                           int(SNAPSHOT_RE.match(x["name"]).group(3) or 0)),
             reverse=True)
    for item in out:
        item.pop("_mtime_ns")
    return out


@_locked_snapshots
def onedrive_prune(keep=DEFAULT_KEEP):
    """只保留最近 keep 份快照。返回删除数。"""
    snaps = onedrive_backups()
    removed = 0
    for s in snaps[keep:]:
        try:
            os.remove(s["path"])
            removed += 1
        except OSError:
            pass
    return removed


def onedrive_restore(path):
    """读一份快照返回数据 dict(调用方须再过 sanitize_remote 消毒后落盘)。"""
    if not path or not os.path.exists(path):
        raise CloudError("快照文件不存在")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        raise CloudError(f"快照读取失败: {exc}") from exc
    if not isinstance(data, dict):
        raise CloudError("快照内容不是合法备份数据")
    return data


def onedrive_status():
    """OneDrive 通道状态:{linked, sync_dir, backup_count, latest, junction}。"""
    sd = sync_dir()
    linked = bool(sd and os.path.isdir(sd))
    junction = os.path.isdir(DATA_DIR) and os.path.realpath(DATA_DIR) != os.path.normpath(DATA_DIR)
    snaps = onedrive_backups() if linked else []
    return {
        "linked": linked,
        "sync_dir": sd,
        "backup_count": len(snaps),
        "latest": snaps[0]["name"] if snaps else None,
        "junction": junction,
    }


# ---------- 从 1.x 版本导入 ----------

def legacy_data_file():
    """1.x 生产版数据文件(%APPDATA%/KaoyanNotes/data.json,经 junction 实际在 OneDrive)。"""
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    return os.path.join(appdata, "KaoyanNotes", "data.json")


def read_legacy_data():
    """读 1.x 数据返回 dict;不存在/损坏返回 (None, 原因)。"""
    p = legacy_data_file()
    if not os.path.exists(p):
        return None, "未找到 1.x 数据文件(%s)" % p
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        return None, f"1.x 数据读取失败: {exc}"
    if not isinstance(data, dict):
        return None, "1.x 数据内容异常"
    return data, None
