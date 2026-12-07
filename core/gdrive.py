# -*- coding: utf-8 -*-
"""云备份通道二:Google Drive(OAuth 2.0 + Drive v3 REST,纯标准库)。

2.0 起云传输只走 OneDrive 与 Google Drive 两条通道。

授权模型(桌面应用 loopback 流程,最小权限 scope=drive.appdata):
1. 用户在 Google Cloud Console 自建 OAuth 客户端(类型=桌面应用),
   把 client_id / client_secret 填进本应用设置;
2. 应用打开浏览器授权页(redirect_uri=http://127.0.0.1:<port>),
   本地起一次性 HTTP 服务捕获授权码,换取 refresh_token 持久化;
3. 之后每次上传/下载用 refresh_token 换短期 access_token,自动续期。

备份文件存 appDataFolder(Google Drive 应用专属隐藏区,不占用户网盘
可见空间),文件名 data_YYYYMMDD_HHMMSS.json,轮转保留最近 N 份。
"""
import datetime as dt
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from core.data import DATA_DIR

AUTH_BASE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
LIST_URL = "https://www.googleapis.com/drive/v3/files"
SCOPE = "https://www.googleapis.com/auth/drive.appdata"
FOLDER = "appDataFolder"
DEFAULT_KEEP = 30
TOKEN_FILE = os.path.join(DATA_DIR, "gdrive_token.json")


class GDriveError(Exception):
    pass


# ---------- 凭证持久化 ----------

def load_creds(path=None):
    p = path or TOKEN_FILE
    if not os.path.exists(p):
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return {}


def save_creds(creds, path=None):
    p = path or TOKEN_FILE
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(creds, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def clear_creds(path=None):
    p = path or TOKEN_FILE
    try:
        os.remove(p)
    except OSError:
        pass


def is_configured(creds=None):
    creds = creds if creds is not None else load_creds()
    return bool(creds.get("client_id") and creds.get("client_secret")
                and creds.get("refresh_token"))


# ---------- OAuth ----------

def build_auth_url(client_id, port, state="tx2"):
    """授权页 URL;port 是本地回环服务器端口(必须与 OAuth 客户端里
    登记的重定向 URI http://127.0.0.1:<port> 一致)。"""
    q = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": f"http://127.0.0.1:{port}",
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",   # 要拿 refresh_token
        "prompt": "consent",        # 已授权过也重新下发 refresh_token
        "state": state,
    })
    return f"{AUTH_BASE}?{q}"


def _parse_redirect(url):
    """从回调 URL 提取 code / error / state。"""
    q = urllib.parse.urlparse(url).query
    params = urllib.parse.parse_qs(q)
    return (params.get("code", [None])[0],
            params.get("error", [None])[0],
            params.get("state", [None])[0])


class _CodeHolder:
    code = None
    error = None


def _make_handler(holder):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            code, error, _ = _parse_redirect(self.path)
            holder.code = code
            holder.error = error
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = "✅ 授权成功,请回到潼讯便签继续。" if code else f"❌ 授权失败: {error}"
            self.wfile.write(ok.encode("utf-8"))

        def log_message(self, *a):  # 静默访问日志
            pass
    return H


def _make_loopback_server(port, holder):
    """建一次性回环授权服务器(等 Google 重定向回 http://127.0.0.1:port)。"""
    return HTTPServer(("127.0.0.1", port), _make_handler(holder))


def wait_for_code(port, timeout=300):
    """起一次性回环服务器等 Google 重定向,返回授权码。

    打开浏览器的动作由调用方负责(先 webbrowser.open(build_auth_url(...))
    再调用本函数)。超时/用户拒绝抛 GDriveError。"""
    holder = _CodeHolder()
    try:
        server = _make_loopback_server(port, holder)
    except OSError as exc:
        raise GDriveError(f"本地端口 {port} 不可用: {exc}") from exc
    server.timeout = 1
    try:
        deadline = time.time() + timeout
        while time.time() < deadline:
            server.handle_request()  # timeout=1 逐次醒来检查超时
            if holder.code or holder.error:
                break
        if holder.error:
            raise GDriveError(f"授权被拒绝: {holder.error}")
        if not holder.code:
            raise GDriveError("等待授权超时")
        return holder.code
    finally:
        server.server_close()


def _token_request(fields, timeout=30):
    data = urllib.parse.urlencode(fields).encode("ascii")
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8")).get("error_description", "")
        except Exception:
            msg = ""
        raise GDriveError(f"Google 令牌接口错误 HTTP {e.code} {msg}".strip()) from e
    except Exception as exc:
        raise GDriveError(f"网络错误: {exc}") from exc


def exchange_code(client_id, client_secret, code, redirect_uri, timeout=30):
    """授权码 → 令牌。返回含 access_token/refresh_token/expires_at 的 dict。"""
    tok = _token_request({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }, timeout=timeout)
    if "refresh_token" not in tok:
        raise GDriveError("Google 未下发 refresh_token,请在授权页确认允许")
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 120
    return tok


def refresh_access(client_id, client_secret, refresh_token, timeout=30):
    """refresh_token → 新 access_token(只返回增量字段)。"""
    tok = _token_request({
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
    }, timeout=timeout)
    tok["expires_at"] = time.time() + int(tok.get("expires_in", 3600)) - 120
    return tok


def ensure_access(creds, path=None):
    """保证 creds 里有未过期的 access_token(过期则刷新并持久化)。返回 creds。"""
    if creds.get("access_token") and time.time() < creds.get("expires_at", 0):
        return creds
    inc = refresh_access(creds["client_id"], creds["client_secret"],
                         creds["refresh_token"])
    creds.update(inc)
    save_creds(creds, path)
    return creds


# ---------- Drive REST ----------

def _drive_request(url, creds, data=None, method="GET",
                   headers=None, timeout=60):
    creds = ensure_access(creds)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {creds['access_token']}")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8")[:200]
        except Exception:
            pass
        raise GDriveError(f"Drive 接口错误 HTTP {e.code} {body}".strip()) from e
    except Exception as exc:
        raise GDriveError(f"网络错误: {exc}") from exc


def _multipart_body(metadata, payload, boundary="tx2bak"):
    """Drive multipart 上传请求体(metadata JSON + media JSON)。"""
    meta = json.dumps(metadata, ensure_ascii=False).encode("utf-8")
    return (
        f"--{boundary}\r\n"
        "Content-Type: application/json; charset=UTF-8\r\n\r\n"
    ).encode("ascii") + meta + (
        f"\r\n--{boundary}\r\n"
        "Content-Type: application/json\r\n\r\n"
    ).encode("ascii") + payload + f"\r\n--{boundary}--\r\n".encode("ascii")


def upload_backup(creds, payload, name=None, keep=DEFAULT_KEEP):
    """上传备份数据(bytes),返回 file_id;随后轮转只保留最近 keep 份。"""
    name = name or dt.datetime.now().strftime("data_%Y%m%d_%H%M%S.json")
    body = _multipart_body(
        {"name": name, "parents": [FOLDER],
         "mimeType": "application/json"}, payload)
    status, resp = _drive_request(
        f"{UPLOAD_URL}?uploadType=multipart", creds, data=body, method="POST",
        headers={"Content-Type": f"multipart/related; boundary=tx2bak"})
    if status not in (200, 201):
        raise GDriveError(f"上传失败 HTTP {status}")
    try:
        fid = json.loads(resp.decode("utf-8")).get("id")
    except (ValueError, AttributeError):
        fid = None
    prune_backups(creds, keep)
    return fid


def list_backups(creds):
    """列出云端备份,新→旧。[{id,name,size,modifiedTime}]。"""
    q = urllib.parse.quote(f"'{FOLDER}' in parents and name contains 'data_'")
    order = urllib.parse.quote("modifiedTime desc")
    url = (f"{LIST_URL}?q={q}&spaces={FOLDER}"
           f"&fields=files(id,name,size,modifiedTime)&pageSize=100"
           f"&orderBy={order}")
    status, resp = _drive_request(url, creds)
    if status != 200:
        raise GDriveError(f"列表失败 HTTP {status}")
    try:
        files = json.loads(resp.decode("utf-8")).get("files", [])
    except (ValueError, AttributeError):
        files = []
    return files


def download_backup(creds, file_id):
    """下载备份内容 → bytes。"""
    status, resp = _drive_request(
        f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media",
        creds)
    if status != 200:
        raise GDriveError(f"下载失败 HTTP {status}")
    return resp


def delete_backup(creds, file_id):
    status, _ = _drive_request(
        f"https://www.googleapis.com/drive/v3/files/{file_id}",
        creds, method="DELETE")
    if status not in (200, 204):
        raise GDriveError(f"删除失败 HTTP {status}")


def prune_backups(creds, keep=DEFAULT_KEEP):
    """云端轮转:删除 keep 份之外的旧备份。返回删除数。"""
    files = list_backups(creds)
    removed = 0
    for f in files[keep:]:
        try:
            delete_backup(creds, f["id"])
            removed += 1
        except GDriveError:
            pass
    return removed
