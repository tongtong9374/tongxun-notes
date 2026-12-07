# -*- coding: utf-8 -*-
"""☁️ 云备份中心 (Cloud Backup Center)

2.0 起云传输只走两条通道:
- OneDrive:数据实体存 OneDrive 自动同步 + 时间戳快照备份(轮转保留)
- Google Drive:OAuth 2.0 备份到应用专属隐藏区(drive.appdata)

所有网络/磁盘操作走后台线程,完成后经 after(0) 回主线程刷新 UI。
"""
import json
import threading
import tkinter
import time
import traceback
import webbrowser

import customtkinter as ctk
from ui.theme import Theme
from core import data as data_api
from core import cloud
from core import gdrive


class CloudDialog(ctk.CTkToplevel):
    def __init__(self, master, data_store, on_imported=None, **kwargs):
        super().__init__(master, **kwargs)
        self.data_store = data_store
        self.on_imported = on_imported  # 导入/恢复数据成功后的主窗刷新回调
        self._busy = False  # 防并发网络操作

        self.title("☁️ 云备份中心 (OneDrive + Google Drive)")
        self.geometry("560x660")
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)

        self._build_ui()
        self.after(120, self._refresh_status)

    # ---------- UI 骨架 ----------

    def _build_ui(self):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=24, pady=16)

        title = ctk.CTkLabel(container, text="☁️ 云备份中心",
                             font=Theme.font_title(),
                             text_color=Theme.TEXT_PRIMARY)
        title.pack(anchor="w")

        sub = ctk.CTkLabel(
            container,
            text="2.0 起云传输只走 OneDrive 与 Google Drive 两条通道",
            font=Theme.font_caption(), text_color=Theme.TEXT_MUTED)
        sub.pack(anchor="w", pady=(0, 12))

        # -- OneDrive 卡片 --
        od_box = ctk.CTkFrame(container, fg_color=Theme.BG_INPUT,
                              corner_radius=Theme.RADIUS_CARD)
        od_box.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(od_box, text="通道一 · OneDrive",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=14, pady=(10, 2))
        self.od_status = ctk.CTkLabel(od_box, text="检查中…",
                                      font=Theme.font_caption(),
                                      text_color=Theme.TEXT_SECONDARY,
                                      justify="left")
        self.od_status.pack(anchor="w", padx=14)
        od_btns = ctk.CTkFrame(od_box, fg_color="transparent")
        od_btns.pack(fill="x", padx=14, pady=(6, 12))
        self.od_backup_btn = ctk.CTkButton(
            od_btns, text="💾 立即备份", font=Theme.font_bold(),
            fg_color=Theme.ACCENT, text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER, height=34,
            corner_radius=Theme.RADIUS_BUTTON, command=self._od_backup)
        self.od_backup_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.od_restore_btn = ctk.CTkButton(
            od_btns, text="📥 恢复备份…", font=Theme.font_body(),
            fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER, height=34,
            corner_radius=Theme.RADIUS_BUTTON, command=self._od_restore_pick)
        self.od_restore_btn.pack(side="left", expand=True, fill="x")

        # -- Google Drive 卡片 --
        gd_box = ctk.CTkFrame(container, fg_color=Theme.BG_INPUT,
                              corner_radius=Theme.RADIUS_CARD)
        gd_box.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(gd_box, text="通道二 · Google Drive",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=14, pady=(10, 2))
        self.gd_status = ctk.CTkLabel(gd_box, text="检查中…",
                                      font=Theme.font_caption(),
                                      text_color=Theme.TEXT_SECONDARY,
                                      justify="left")
        self.gd_status.pack(anchor="w", padx=14)
        gd_btns = ctk.CTkFrame(gd_box, fg_color="transparent")
        gd_btns.pack(fill="x", padx=14, pady=(6, 12))
        self.gd_config_btn = ctk.CTkButton(
            gd_btns, text="🔑 配置并授权", font=Theme.font_body(),
            fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER, height=34,
            corner_radius=Theme.RADIUS_BUTTON, command=self._gd_config)
        self.gd_config_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.gd_backup_btn = ctk.CTkButton(
            gd_btns, text="☁️ 立即备份", font=Theme.font_bold(),
            fg_color=Theme.ACCENT, text_color="#FFFFFF",
            hover_color=Theme.ACCENT_HOVER, height=34,
            corner_radius=Theme.RADIUS_BUTTON, command=self._gd_backup)
        self.gd_backup_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.gd_restore_btn = ctk.CTkButton(
            gd_btns, text="📥 恢复备份…", font=Theme.font_body(),
            fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
            hover_color=Theme.BORDER, height=34,
            corner_radius=Theme.RADIUS_BUTTON, command=self._gd_restore_pick)
        self.gd_restore_btn.pack(side="left", expand=True, fill="x")

        # -- 底部 --
        # (「从 1.x 版本导入数据」按钮已移除:合并版与 1.x 同用 %APPDATA%\KaoyanNotes
        #  一份数据,该按钮实为自导入,无意义且误操作会整库覆盖,2026-09-25 移除)

        # -- 底部 --
        self.info = ctk.CTkLabel(container, text="", font=Theme.font_caption(),
                                 text_color=Theme.SUCCESS, justify="left",
                                 wraplength=500)
        self.info.pack(anchor="w", pady=(0, 6))

        btn_row = ctk.CTkFrame(container, fg_color="transparent")
        btn_row.pack(fill="x", pady=(0, 8))
        ctk.CTkButton(btn_row, text="💾 强制落盘保存", font=Theme.font_body(),
                      fg_color=Theme.BG_PILL, text_color=Theme.TEXT_PRIMARY,
                      hover_color=Theme.BORDER, height=34,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self._force_save).pack(side="left", expand=True,
                                                     fill="x", padx=(0, 6))
        ctk.CTkButton(btn_row, text="关闭", font=Theme.font_body(),
                      fg_color=Theme.BG_PILL, text_color=Theme.TEXT_SECONDARY,
                      hover_color=Theme.BORDER, height=34,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self.destroy).pack(side="left", expand=True, fill="x")

    # ---------- 状态刷新 ----------

    def _refresh_status(self):
        if not self.winfo_exists():
            return
        od = cloud.onedrive_status()
        if od["linked"]:
            j = "junction ✓" if od["junction"] else "独立目录"
            self.od_status.configure(
                text=(f"✅ 已连接  {od['sync_dir']}\n"
                      f"快照备份 {od['backup_count']} 份 · 最新 {od['latest'] or '—'} · 数据目录 {j}"),
                text_color=Theme.SUCCESS)
        else:
            self.od_status.configure(
                text="⚠️ 未找到 OneDrive 目录(未登录 OneDrive 或未安装客户端)",
                text_color=Theme.WARNING)
        self.od_backup_btn.configure(
            state="normal" if od["linked"] else "disabled")
        self.od_restore_btn.configure(
            state="normal" if od["backup_count"] else "disabled")

        creds = gdrive.load_creds()
        if gdrive.is_configured(creds):
            self.gd_status.configure(
                text="✅ 已授权登录(备份存 Google Drive 应用专属隐藏区)",
                text_color=Theme.SUCCESS)
            self.gd_backup_btn.configure(state="normal")
            self.gd_restore_btn.configure(state="normal")
            self.gd_config_btn.configure(text="🔑 重新授权")
        else:
            self.gd_status.configure(
                text="未配置 — 需要在 Google Cloud Console 自建 OAuth 客户端\n(点「配置并授权」按引导操作,一次配置长期有效)",
                text_color=Theme.TEXT_MUTED)
            self.gd_backup_btn.configure(state="disabled")
            self.gd_restore_btn.configure(state="disabled")
            self.gd_config_btn.configure(text="🔑 配置并授权")

    def _say(self, text, ok=True):
        if not self.winfo_exists():
            return  # 对话框已关:后台回调不得触碰已销毁控件
        self.info.configure(text=text,
                            text_color=Theme.SUCCESS if ok else Theme.DANGER)

    # ---------- 后台线程样板 ----------

    def _run_bg(self, work, on_done):
        """work() 在后台线程执行,返回结果;异常转文案;on_done 主线程回调。"""
        def job():
            try:
                result = work()
            except Exception as exc:  # 网络错/云错统一文案
                traceback.print_exc()
                result = exc
            try:
                self.after(0, lambda: self._bg_done(result, on_done))
            except (RuntimeError, tkinter.TclError):
                pass
        threading.Thread(target=job, daemon=True).start()
        self._busy = True

    def _bg_done(self, result, on_done):
        self._busy = False
        if not self.winfo_exists():
            return
        if isinstance(result, Exception):
            on_done(False, str(result))
        else:
            on_done(True, result)

    # ---------- OneDrive 动作 ----------

    def _od_backup(self):
        if self._busy:
            return
        self._say("正在写入 OneDrive 快照…")
        data = json.loads(json.dumps(self.data_store))  # 主线程快照

        def work():
            return cloud.onedrive_backup(data)

        def done(ok, result):
            if ok:
                self._say(f"✅ 已备份到 OneDrive:\n{result}")
            else:
                self._say(f"❌ {result}", ok=False)
            self._refresh_status()
        self._run_bg(work, done)

    def _od_restore_pick(self):
        if self._busy:
            return
        self._say("正在读取 OneDrive 备份列表…")

        def work():
            return cloud.onedrive_backups()

        def done(ok, result):
            if not ok:
                self._say(f"❌ {result}", ok=False)
                return
            if not result:
                self._say("❌ OneDrive 里还没有快照备份", ok=False)
                return
            RestorePicker(self, result, on_pick=self._od_restore)
        self._run_bg(work, done)

    def _od_restore(self, meta):
        """读取+恢复快照走后台线程:按需文件会触发 OneDrive 真实下载,
        主线程同步读会把整个界面冻结;损坏快照经 _bg_done 转为可见报错,
        不再静默失败(2026-09-25 修复)。meta 是 onedrive_backups 的条目,
        取其 path 字符串(此前整 dict 误传给 onedrive_restore,点击即崩)。"""
        if self._busy:
            return
        path = meta.get("path") if isinstance(meta, dict) else meta
        name = meta.get("name", "") if isinstance(meta, dict) else str(meta)
        if not isinstance(path, str) or not path:
            self._say("❌ 备份条目缺少文件路径", ok=False)
            return
        self._say(f"正在读取 {name} …(按需文件需等待下载,请稍候)")

        def work():
            return cloud.onedrive_restore(path)

        def done(ok, result):
            if not ok:
                self._say(f"❌ 恢复失败: {result}", ok=False)
                return
            self._apply_restore(result, source="OneDrive")
        self._run_bg(work, done)

    # ---------- Google Drive 动作 ----------

    def _gd_config(self):
        GDriveSetupDialog(self, on_done=self._gd_config_done)

    def _gd_config_done(self, ok, msg):
        if ok:
            self._say(f"✅ {msg}")
        else:
            self._say(f"❌ {msg}", ok=False)
        self._refresh_status()

    def _gd_backup(self):
        if self._busy:
            return
        creds = gdrive.load_creds()
        if not gdrive.is_configured(creds):
            self._say("❌ 请先配置并授权 Google 账号", ok=False)
            return
        self._say("正在上传到 Google Drive…")
        data = json.loads(json.dumps(self.data_store))  # 主线程快照
        payload = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")

        def work():
            return gdrive.upload_backup(creds, payload)

        def done(ok, result):
            if ok:
                self._say(f"✅ 已备份到 Google Drive(文件 id {result})")
            else:
                self._say(f"❌ {result}", ok=False)
            self._refresh_status()
        self._run_bg(work, done)

    def _gd_restore_pick(self):
        if self._busy:
            return
        creds = gdrive.load_creds()
        if not gdrive.is_configured(creds):
            self._say("❌ 请先配置并授权 Google 账号", ok=False)
            return
        self._say("正在获取 Google Drive 备份列表…")

        def work():
            return gdrive.list_backups(creds)

        def done(ok, result):
            if not ok:
                self._say(f"❌ {result}", ok=False)
                return
            if not result:
                self._say("❌ Google Drive 里还没有备份", ok=False)
                return
            RestorePicker(self, result,
                          on_pick=lambda meta: self._gd_restore(meta, creds))
        self._run_bg(work, done)

    def _gd_restore(self, meta, creds):
        self._say(f"正在下载 {meta.get('name', '')} …")

        def work():
            payload = gdrive.download_backup(creds, meta["id"])
            return json.loads(payload.decode("utf-8"))

        def done(ok, result):
            if not ok:
                self._say(f"❌ {result}", ok=False)
                return
            self._apply_restore(result, source="Google Drive")
        self._run_bg(work, done)

    # ---------- 恢复与导入共用 ----------

    def _apply_restore(self, remote, source="", apply_settings=False):
        """云端数据 → 消毒 → 快照当前 → 落盘 → 刷新。

        apply_settings=True 时采用来源数据的 settings(用于 1.x 本机可信数据;
        云恢复一律不采用,防云端恶意/过期配置覆盖本机)。"""
        try:
            clean = data_api.sanitize_remote(remote)
            before=getattr(getattr(self,'master',None),'_before_data_restore',None)
            if before:
                before()
            if apply_settings and isinstance(remote.get("settings"), dict):
                legacy_settings = dict(remote["settings"])
                legacy_settings.pop("cloud", None)  # 旧服务器通道凭据,2.0 已弃用
                clean["settings"] = legacy_settings
            else:
                clean["settings"] = dict(self.data_store.get("settings") or {})
            cloud.onedrive_backup(self.data_store)  # 恢复前快照,可回退
        except Exception as exc:
            self._say(f"❌ 恢复失败: {exc}", ok=False)
            return
        data_api.save_data(clean)
        self.data_store.clear()
        self.data_store.update(clean)
        # 主窗刷新必须先于触碰自身控件:对话框若已关闭,_say 抛 TclError 会让
        # on_imported 永不执行 → 磁盘已换新数据而主窗仍显示旧列表,按旧视图
        # 操作会错改条目(子代理审查发现4)
        if self.on_imported:
            try:
                self.on_imported()
            except Exception:
                pass
        self._say(f"✅ 已从 {source} 恢复 {len(clean.get('days', {}))} 天数据。\n"
                  "恢复前的数据已自动快照,可在 OneDrive 备份列表找回。")

    def _force_save(self):
        data_api.save_data(self.data_store)
        self._say("✅ 数据已强制安全落盘。")


class RestorePicker(ctk.CTkToplevel):
    """备份选择小窗(列表 + 恢复按钮)。items: [{'name':...,...}] 新→旧。"""

    def __init__(self, master, items, on_pick, **kwargs):
        super().__init__(master, **kwargs)
        self.on_pick = on_pick
        self.title("选择要恢复的备份")
        self.geometry("470x430")
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)

        ctk.CTkLabel(self, text="📥 选择备份(新→旧,最多显示 30 份)",
                     font=Theme.font_headline(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w", padx=18, pady=(14, 6))
        listbox = ctk.CTkScrollableFrame(self, fg_color=Theme.BG_INPUT,
                                         corner_radius=Theme.RADIUS_CARD)
        listbox.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        for it in items[:30]:
            name = it.get("name", "")
            size_kb = ""
            if it.get("size"):
                try:
                    size_kb = f" · {int(it['size']) // 1024} KB"
                except (TypeError, ValueError):
                    pass
            row = ctk.CTkFrame(listbox, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkButton(row, text="恢复", width=64, height=28,
                          font=Theme.font_caption(),
                          fg_color=Theme.ACCENT, text_color="#FFFFFF",
                          hover_color=Theme.ACCENT_HOVER,
                          corner_radius=Theme.RADIUS_BUTTON,
                          command=lambda m=it: self._pick(m)
                          ).pack(side="right", padx=(8, 0))
            ctk.CTkLabel(row, text=f"{name}{size_kb}",
                         font=Theme.font_caption(),
                         text_color=Theme.TEXT_PRIMARY, anchor="w"
                         ).pack(side="left", fill="x", expand=True)
        ctk.CTkButton(self, text="取消", font=Theme.font_body(),
                      fg_color=Theme.BG_PILL, text_color=Theme.TEXT_SECONDARY,
                      hover_color=Theme.BORDER, height=34,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self.destroy).pack(pady=(0, 14))

    def _pick(self, meta):
        self.destroy()
        self.on_pick(meta)


class GDriveSetupDialog(ctk.CTkToplevel):
    """Google OAuth 配置向导:填 client_id/secret → 打浏览器授权 → 自动捕获。

    引导用户在 Google Cloud Console 建桌面 OAuth 客户端,并把
    http://127.0.0.1:8765 登记为重定向 URI(固定端口,少一步配置)。"""

    PORT = 8765

    def __init__(self, master, on_done, **kwargs):
        super().__init__(master, **kwargs)
        self.on_done = on_done
        self.title("配置 Google Drive 备份")
        self.geometry("580x540")
        self.attributes("-topmost", True)
        self.configure(fg_color=Theme.BG_CARD)

        box = ctk.CTkFrame(self, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=22, pady=14)

        ctk.CTkLabel(box, text="🔑 三步接入 Google Drive", font=Theme.font_title(),
                     text_color=Theme.TEXT_PRIMARY).pack(anchor="w")
        guide = (
            "① 打开 console.cloud.google.com → API和服务 → 库,启用「Google Drive API」;\n"
            "② 「OAuth 同意屏幕」配置为外部+添加自己为测试用户;再在「凭据」里\n"
            "     新建 OAuth 客户端 ID(应用类型:桌面应用),并在其「已获授权的重定向\n"
            "     URI」中添加:  http://127.0.0.1:8765 ;\n"
            "③ 把下方 客户端 ID 和 客户端密钥 粘贴进来,点「打开浏览器授权」。\n"
            "授权只申请最小权限 drive.appdata(仅管理本应用创建的隐藏备份文件)。")
        ctk.CTkLabel(box, text=guide, font=Theme.font_caption(),
                     text_color=Theme.TEXT_SECONDARY, justify="left",
                     wraplength=520).pack(anchor="w", pady=(4, 10))

        ctk.CTkLabel(box, text="客户端 ID (Client ID)", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.id_entry = ctk.CTkEntry(box, height=34,
                                     corner_radius=Theme.RADIUS_BUTTON,
                                     fg_color=Theme.BG_INPUT,
                                     text_color=Theme.TEXT_PRIMARY)
        self.id_entry.pack(fill="x", pady=(2, 8))

        ctk.CTkLabel(box, text="客户端密钥 (Client Secret)", font=Theme.font_caption(),
                     text_color=Theme.TEXT_MUTED).pack(anchor="w")
        self.secret_entry = ctk.CTkEntry(box, height=34, show="•",
                                         corner_radius=Theme.RADIUS_BUTTON,
                                         fg_color=Theme.BG_INPUT,
                                         text_color=Theme.TEXT_PRIMARY)
        self.secret_entry.pack(fill="x", pady=(2, 10))

        self.state_lbl = ctk.CTkLabel(box, text="", font=Theme.font_caption(),
                                      text_color=Theme.INFO, justify="left",
                                      wraplength=520)
        self.state_lbl.pack(anchor="w", pady=(0, 8))

        btns = ctk.CTkFrame(box, fg_color="transparent")
        btns.pack(fill="x", side="bottom")
        ctk.CTkButton(btns, text="🌐 打开浏览器授权", font=Theme.font_bold(),
                      fg_color=Theme.ACCENT, text_color="#FFFFFF",
                      hover_color=Theme.ACCENT_HOVER, height=38,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self._start).pack(side="left", expand=True,
                                                fill="x", padx=(0, 6))
        ctk.CTkButton(btns, text="取消", font=Theme.font_body(),
                      fg_color=Theme.BG_PILL, text_color=Theme.TEXT_SECONDARY,
                      hover_color=Theme.BORDER, height=38,
                      corner_radius=Theme.RADIUS_BUTTON,
                      command=self.destroy).pack(side="left", expand=True, fill="x")

        creds = gdrive.load_creds()
        if creds.get("client_id"):
            self.id_entry.insert(0, creds["client_id"])
        if creds.get("client_secret"):
            self.secret_entry.insert(0, creds["client_secret"])

    def _start(self):
        cid = self.id_entry.get().strip()
        secret = self.secret_entry.get().strip()
        if not cid or not secret:
            self.state_lbl.configure(text="❌ 请先填写客户端 ID 与密钥",
                                     text_color=Theme.DANGER)
            return
        self.state_lbl.configure(
            text="正在等待 Google 授权回调…请在浏览器完成登录并点「允许」。",
            text_color=Theme.INFO)
        url = gdrive.build_auth_url(cid, self.PORT)
        threading.Thread(target=self._auth_flow,
                         args=(cid, secret, url), daemon=True).start()

    def _to_ui(self, fn):
        """后台线程 → UI 线程投递;窗口已销毁时 after() 会抛 TclError,
        吞掉即可(回调无处安放,凭据已另行落盘,不留 traceback)。"""
        try:
            self.after(0, fn)
        except Exception:
            pass

    def _auth_flow(self, cid, secret, url):
        holder = _Holder()
        try:
            server = gdrive._make_loopback_server(self.PORT, holder)
        except OSError as exc:
            self._to_ui(lambda: self._fail(f"本地端口 {self.PORT} 被占用: {exc}"))
            return
        webbrowser.open(url)
        server.timeout = 1  # handle_request 无限期阻塞会让 300s 超时失效(同 gdrive.wait_for_code)
        deadline = time.time() + 300
        while time.time() < deadline:
            server.handle_request()
            if holder.code or holder.error:
                break
        server.server_close()
        if not holder.code:
            msg = holder.error or "等待授权超时"
            self._to_ui(lambda: self._fail(f"授权失败: {msg}"))
            return
        try:
            tok = gdrive.exchange_code(cid, secret, holder.code,
                                       f"http://127.0.0.1:{self.PORT}")
        except Exception as exc:
            self._to_ui(lambda: self._fail(str(exc)))
            return
        creds = {"client_id": cid, "client_secret": secret}
        creds.update(tok)
        gdrive.save_creds(creds)
        self._to_ui(self._ok)

    def _ok(self):
        if self.winfo_exists():
            self.destroy()
        # 向导自身销毁后仍要通知云中心刷新(凭据已落盘);云中心若也已
        # 销毁,_say/_refresh_status 各自有 winfo_exists 守卫,这里再兜一层
        cb = self.on_done
        if cb:
            try:
                cb(True, "Google Drive 已连接,可以「立即备份」了")
            except Exception:
                pass

    def _fail(self, msg):
        if self.winfo_exists():
            self.state_lbl.configure(text=f"❌ {msg}", text_color=Theme.DANGER)


class _Holder:
    """回调参数容器(线程→Tk 线程间传递授权结果)。"""
    code = None
    error = None


# 供经典界面(modern_final)等外部调用的别名(避免与其本地 CloudDialog 重名)
CloudBackupDialog = CloudDialog
