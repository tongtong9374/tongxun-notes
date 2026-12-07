# -*- coding: utf-8 -*-
"""完成音效:合成轻快双音"叮"(880→1760Hz),winsound 异步播放,仅 Windows。"""
import math
import os
import sys
import wave

from core import data as data_api

RATE = 44100


def ding_path(force=False):
    """合成"叮"声 wav 缓存到数据目录,返回路径。"""
    p = os.path.join(data_api.DATA_DIR, "ding.wav")
    if os.path.exists(p) and not force:
        return p
    os.makedirs(data_api.DATA_DIR, exist_ok=True)
    frames = bytearray()
    for freq, secs in ((880, 0.12), (1760, 0.22)):
        n = int(RATE * secs)
        for i in range(n):
            v = math.sin(2 * math.pi * freq * i / RATE) * math.exp(-5 * i / n) * 0.5
            frames += int(max(-1.0, min(1.0, v)) * 32767).to_bytes(
                2, "little", signed=True)
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))
    return p


def play_done(data):
    """任务完成提示音;settings.sound_on=False 或非 Windows 时静默。"""
    if os.environ.get('TXNOTE_QUIET_TEST')=='1' or data.get("settings", {}).get("sound_on") is False:
        return False
    if sys.platform != "win32":
        return False
    try:
        import winsound
        winsound.PlaySound(ding_path(), winsound.SND_FILENAME | winsound.SND_ASYNC)
        return True
    except Exception:
        return False
