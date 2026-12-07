# -*- coding: utf-8 -*-
"""本地接管通道(bridge):让本机的 ZCode 助手在普通用户权限下读取数据、
代为操作本应用。只绑定 127.0.0.1(外网不可达),令牌鉴权,改动全留审计。

【使用铁律】ZCode 在调用任何改动类操作(POST /op)之前,必须先在 ZCode
对话中征得用户同意;读取(GET /status、/data)可自主进行。该规则由
使用方(ZCode)遵守,应用侧以审计日志 + 屏幕角标提示兜底可见性。

接口一览(默认端口 27501,settings.bridge_port 可改):
  GET  /health          免令牌:存活探测
  GET  /status          需令牌:今日学习分钟/计时状态/今日任务完成度等
  GET  /data            需令牌:完整内存数据快照(与 data.json 同构)
  POST /op              需令牌:改动操作,体 {"op": 名称, "args": {...}}
      study.add     {minutes, key?}      加时长(key=项目key或名称)
      study.reduce  {minutes, key?}      减时长(下限 0)
      study.start   {key?}               开始计时(省略 key 沿用当前项目)
      study.set_key {key}                切换计时项目(null/空串为不分项目)
      study.pause   {}                   暂停计时
      task.add      {key, text, date?}   加任务(date 默认今天)
      task.toggle   {key, index, date?}  勾选/取消任务
      task.delete   {key, index, date?}  删除任务(进回收站)
      window.show   {}                   唤出主窗口
停用:settings 里加 "bridge_enabled": false 后重启;或删除 bridge_token
文件(重启会重新生成)。
"""
import datetime as dt
import hmac
import json
import os
import queue
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core import data as data_api

DEFAULT_PORT = 27501
TOKEN_FILE = "bridge_token"   # 与 data.json 同目录(%APPDATA%\KaoyanNotes)
LOG_FILE = "bridge_log.txt"


def _appdata(*names):
    return os.path.join(os.path.dirname(data_api.DATA_FILE), *names)


def load_or_create_token():
    """读取(或首次生成)桥接令牌;同目录 token 文件,用户级权限即可读写。"""
    path = _appdata(TOKEN_FILE)
    try:
        with open(path, "r", encoding="utf-8") as f:
            tok = f.read().strip()
        if tok:
            return tok
    except OSError:
        pass
    tok = secrets.token_hex(16)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(tok)
    except OSError:
        pass
    return tok


def _audit(op, args, result):
    """改动审计:一行一条追加到 bridge_log.txt,失败不影响操作本身。"""
    try:
        now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(_appdata(LOG_FILE), "a", encoding="utf-8") as f:
            f.write(f"{now} | {op} | {json.dumps(args, ensure_ascii=False)} "
                    f"| ok={result.get('ok')}\n")
    except OSError:
        pass


def _toast(app, text):
    """屏幕右下角提示气泡(3.5 秒自动消失),让用户看得见每次接管动作。"""
    try:
        import customtkinter as ctk
        from ui import modern_final as mf

        w = ctk.CTkToplevel(app)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(fg_color=mf.T.PANEL2)
        ctk.CTkLabel(w, text=text, text_color=mf.T.TEXT,
                     font=(mf.T.FONT, 12), justify="left").pack(padx=16, pady=10)
        w.update_idletasks()
        w.geometry(f"+{max(0, w.winfo_screenwidth() - 380)}"
                   f"+{max(0, w.winfo_screenheight() - 200)}")
        w.after(3500, w.destroy)
    except Exception:
        pass


def _resolve_key(app, name_or_key):
    """项目 key 或名称 → key;找不到返回 None。"""
    if not name_or_key:
        return None
    for s in app.data["sections"]:
        if name_or_key in (s["key"], s["name"]):
            return s["key"]
    return None


def _valid_date(args):
    """args.date → ISO 日期串;缺失/畸形一律回落今天,垃圾串不进 days 键。"""
    raw = str(args.get("date") or "")
    try:
        return dt.date.fromisoformat(raw).isoformat()
    except ValueError:
        return dt.date.today().isoformat()


def _pos_int(args, name, default=None):
    v = args.get(name, default)
    if v is None:
        return None
    try:
        v = int(float(v))
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


class BridgeServer:
    """本地 HTTP 桥:请求线程只做鉴权与收发,实际读写全部经队列丢回
    Tk 主线程串行执行(执行完才回包),避免跨线程动 tkinter/数据竞争。"""

    def __init__(self, app, port=None, token=None):
        self.app = app
        self.q = queue.Queue()          # (fn, 结果box, 完成event)
        self.token = token or load_or_create_token()
        if port is None:
            try:
                port = int(app.data.get("settings", {}).get("bridge_port")
                           or DEFAULT_PORT)
            except (TypeError, ValueError):
                port = DEFAULT_PORT
        self._http = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self._http.daemon_threads = True
        self.port = self._http.server_address[1]
        self._poll()

    def start(self):
        threading.Thread(target=self._http.serve_forever, daemon=True,
                         name="bridge").start()

    def stop(self):
        try:
            self._http.shutdown()
            self._http.server_close()
        except Exception:
            pass

    # ── 主线程执行队列 ──

    def _poll(self):
        def poll():
            try:
                self.app.winfo_exists()
            except Exception:
                return  # 应用已销毁:停止轮询,未决请求靠超时返回
            while True:
                try:
                    fn, box, ev = self.q.get_nowait()
                except queue.Empty:
                    break
                try:
                    box["result"] = fn()
                except Exception as exc:  # 操作异常原样回给调用方
                    box["result"] = {"ok": False,
                                     "error": f"{type(exc).__name__}: {exc}"}
                finally:
                    ev.set()
            try:
                self.app.after(80, poll)
            except Exception:
                pass
        self.app.after(80, poll)

    def _run_on_main(self, fn, timeout=6.0):
        box, ev = {}, threading.Event()
        self.q.put((fn, box, ev))
        if not ev.wait(timeout):
            return {"ok": False, "error": "主线程执行超时"}
        return box.get("result") or {"ok": False, "error": "无结果"}

    # ── 只读快照(主线程执行) ──

    def _snapshot_status(self):
        app = self.app
        today = dt.date.today().isoformat()
        total, done = data_api.day_stats(app.data,today)
        cur = None
        if getattr(app, "_study_running", False):
            cur = app._study_key
        return {
            "date": today,
            "study_minutes_today": data_api.get_study_seconds(app.data, today) // 60,
            "study_running": bool(getattr(app, "_study_running", False)),
            "study_current_key": cur,
            "study_selected_key": getattr(app, "_study_key", None),
            "study_project_supported": callable(self._study_key_switcher()),
            "study_goal_minutes": app.data.get("settings", {}).get("study_goal_minutes"),
            "tasks_today": {"done": done, "total": total},
            "sections": [{"key": s["key"], "name": s["name"]}
                         for s in app.data.get("sections", [])],
            "window_visible": app.state() == "normal",
        }

    # ── 改动操作(主线程执行) ──

    def _op_study_add(self, args, sign=1):
        minutes = _pos_int(args, "minutes")
        if minutes is None:
            return {"ok": False, "error": "minutes 必须是正整数(分钟)"}
        app = self.app
        today = dt.date.today().isoformat()
        secs = minutes * 60 * sign
        key = None
        if args.get("key"):
            key = _resolve_key(app, args["key"])
            if key is None:
                return {"ok": False, "error": f"找不到项目 {args['key']!r}"}
        data_api.add_study_seconds(app.data, today, secs)
        if key:
            data_api.add_study_by_key_seconds(app.data, today, key, secs)
        data_api.save_data(app.data)
        app._study_paint()
        total = data_api.get_study_seconds(app.data, today)
        return {"ok": True, "date": today, "study_minutes_today": total // 60,
                "key": key}

    def _op_study_reduce(self, args):
        return self._op_study_add(args, sign=-1)

    def _study_key_switcher(self):
        # Use each desktop UI's existing checkpoint/segment boundary logic.
        app = self.app
        for name in ("_study_switch_key", "_change_study_key"):
            switch = getattr(app, name, None)
            if callable(switch):
                return switch
        return None

    def _op_study_set_key(self, args):
        if "key" not in args:
            return {"ok": False, "error": "必须提供 key(null 或空串为不分项目)"}
        raw = args["key"]
        if raw is not None and not isinstance(raw, str):
            return {"ok": False, "error": "key 必须是项目 key、名称或 null"}
        key = None if raw in (None, "") else _resolve_key(self.app, raw)
        if raw not in (None, "") and key is None:
            return {"ok": False, "error": f"找不到项目 {raw!r}"}
        switch = self._study_key_switcher()
        if switch is None:
            return {"ok": False, "error": "当前电脑界面不支持切换计时项目"}
        if getattr(self.app, "_study_key", None) != key:
            switch(key)
        return {"ok": True, "study_selected_key": getattr(self.app, "_study_key", None),
                "study_running": bool(getattr(self.app, "_study_running", False))}

    def _op_study_start(self, args):
        app = self.app
        if "key" in args:
            result = self._op_study_set_key(args)
            if not result.get("ok"):
                return result
        if not getattr(app, "_study_running", False):
            app.toggle_study_timer()
        return {"ok": True, "study_running": True,
                "study_selected_key": getattr(app, "_study_key", None)}

    def _op_study_pause(self, args):
        app = self.app
        if getattr(app, "_study_running", False):
            app.toggle_study_timer()
        return {"ok": True, "study_running": False}

    def _op_task_add(self, args):
        app = self.app
        text = str(args.get("text") or "").strip()
        if not text:
            return {"ok": False, "error": "text 不能为空"}
        key = _resolve_key(app, args.get("key"))
        if key is None:
            return {"ok": False, "error": "key 必须是有效项目 key 或名称",
                    "sections": [s["key"] for s in app.data["sections"]]}
        date = _valid_date(args)
        data_api.add_task(app.data, date, key, text)
        data_api.save_data(app.data)
        app._struct_change()
        return {"ok": True, "date": date, "key": key, "text": text}

    def _task_list(self, date, key):
        return self.app.data.get("days", {}).get(date, {}).get(key) or []

    def _op_task_toggle(self, args):
        app = self.app
        key = _resolve_key(app, args.get("key"))
        if key is None:
            return {"ok": False, "error": "key 必须是有效项目 key 或名称"}
        date = _valid_date(args)
        idx = args.get("index")
        tl = self._task_list(date, key)
        if not isinstance(idx, int) or isinstance(idx, bool) \
                or not 0 <= idx < len(tl):
            return {"ok": False, "error": f"index 越界(该日该项目共 {len(tl)} 条)"}
        data_api.toggle_task(app.data, date, key, idx)
        data_api.save_data(app.data)
        app.render_cards()
        if tl[idx].get("done") and date == dt.date.today().isoformat():
            # 与 UI 完成路径(_toggle_task_flow)同口径:完成音+庆祝+成就
            # 仅 classic 窗口有这些方法(jimi/modern2 无,hasattr 兜底)
            try:
                from core import sound as _sound
                _sound.play_done(app.data)
            except Exception:
                pass
            for _name in ("_check_celebrate", "_check_achievements"):
                _fn = getattr(app, _name, None)
                if callable(_fn):
                    try:
                        _fn()
                    except Exception:
                        pass
        return {"ok": True, "date": date, "key": key, "index": idx,
                "done": bool(tl[idx].get("done"))}

    def _op_task_delete(self, args):
        app = self.app
        key = _resolve_key(app, args.get("key"))
        if key is None:
            return {"ok": False, "error": "key 必须是有效项目 key 或名称"}
        date = _valid_date(args)
        idx = args.get("index")
        tl = self._task_list(date, key)
        if not isinstance(idx, int) or isinstance(idx, bool) \
                or not 0 <= idx < len(tl):
            return {"ok": False, "error": f"index 越界(该日该项目共 {len(tl)} 条)"}
        removed = tl[idx]
        data_api.push_trash(app.data, date, key, "task", dict(removed))
        data_api.delete_task(app.data, date, key, idx)
        data_api.save_data(app.data)
        app._struct_change()
        return {"ok": True, "date": date, "key": key, "index": idx,
                "removed": removed.get("text") if isinstance(removed, dict) else None}

    def _op_window_show(self, args):
        self.app.deiconify()
        self.app.lift()
        return {"ok": True}

    # 操作注册表:名称 → (处理函数, 是否改动类)
    OPS = {
        "study.add": (_op_study_add, True),
        "study.reduce": (_op_study_reduce, True),
        "study.start": (_op_study_start, True),
        "study.set_key": (_op_study_set_key, True),
        "study.pause": (_op_study_pause, True),
        "task.add": (_op_task_add, True),
        "task.toggle": (_op_task_toggle, True),
        "task.delete": (_op_task_delete, True),
        "window.show": (_op_window_show, True),
    }

    def _execute_op(self, req):
        op = req.get("op")
        args = req.get("args") or {}
        if op not in self.OPS:
            return {"ok": False, "error": f"未知操作 {op!r}",
                    "ops": sorted(self.OPS)}
        fn, mutating = self.OPS[op]
        result = fn(self, args)
        if mutating and result.get("ok"):
            name = {s["key"]: s["name"] for s in self.app.data["sections"]}
            shown = dict(args)
            if "key" in shown and shown["key"] in name:
                shown["key"] = name[shown["key"]]
            _audit(op, shown, result)
            _toast(self.app, f"🤖 ZCode 已执行:{op}\n"
                             f"{json.dumps(shown, ensure_ascii=False)}")
        return result

    # ── HTTP 层 ──

    def _handler(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # 静默访问日志
                pass

            def _send(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type",
                                 "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authed(self):
                return hmac.compare_digest(
                    (self.headers.get("X-Bridge-Token", "") or "").encode(),
                    self._bridge_token_bytes)

            _bridge_token_bytes = bridge.token.encode()

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/health":
                    self._send(200, {"ok": True, "app": "潼讯便签"})
                    return
                if not self._authed():
                    self._send(401, {"ok": False, "error": "令牌缺失或不匹配"})
                    return
                if path == "/status":
                    self._send(200, {"ok": True,
                                     "status": bridge._run_on_main(
                                         bridge._snapshot_status)})
                elif path == "/data":
                    self._send(200, {"ok": True,
                                     "data": bridge._run_on_main(
                                         lambda: bridge.app.data)})
                else:
                    self._send(404, {"ok": False, "error": f"未知路径 {path}"})

            def do_POST(self):
                path = self.path.split("?")[0]
                if path != "/op":
                    self._send(404, {"ok": False, "error": f"未知路径 {path}"})
                    return
                if not self._authed():
                    self._send(401, {"ok": False, "error": "令牌缺失或不匹配"})
                    return
                try:
                    n = int(self.headers.get("Content-Length", 0) or 0)
                    req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                    if not isinstance(req, dict):
                        raise ValueError("请求体必须是 JSON 对象")
                except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
                    self._send(400, {"ok": False,
                                     "error": f"请求体解析失败:{exc}"})
                    return
                result = bridge._run_on_main(
                    lambda: bridge._execute_op(req), timeout=10.0)
                self._send(200 if result.get("ok") else 400, result)

        return Handler


def start_bridge(app):
    """按设置启动桥;settings.bridge_enabled 为 False 时不启动。"""
    if app.data.get("settings", {}).get("bridge_enabled") is False:
        return None
    try:
        bridge = BridgeServer(app)
    except Exception:
        return None  # 端口被占等场景:不影响应用本身
    bridge.start()
    return bridge
