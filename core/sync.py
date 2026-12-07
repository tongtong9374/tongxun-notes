# -*- coding: utf-8 -*-
"""云传输通道声明(2.0 起)。

潼讯便签 2.0 的云传输只走两条通道,均已内建:

1. OneDrive      —— core/cloud.py:数据实体经 junction 存 OneDrive 自动同步,
                    另提供时间戳快照备份(轮转保留)。
2. Google Drive  —— core/gdrive.py:OAuth 2.0(drive.appdata 最小权限)备份
                    到应用专属隐藏区,自动轮转。

1.x 的 WebDAV(坚果云等)与自建服务器 REST 通道已按用户要求移除,
本文件只保留异常类型别名,旧调用方(make_provider/upload_data/
download_data)不再提供——2.0 内无任何 UI 引用它们。
"""
from core.cloud import CloudError as SyncError  # noqa: F401 兼容旧 import

PROVIDERS = {}       # 旧通道已移除
PROVIDER_NAMES = {}  # 旧通道已移除
