"""基米/modern2 共用的按日结算与显示；浏览日期不决定计时归属。"""
import datetime as dt
import time
from core import data as data_api


def store_for(window):
    return getattr(window, "data_store", None) or window.data


def checkpoint(window, now=None):
    """结清主窗计时已发生的部分；运行会话从结算点继续。"""
    if not window.study_running or window.study_start_timestamp is None:
        return
    now = time.time() if now is None else now
    last = getattr(window, "_last_tick_ts", None)
    gap = last is not None and now - last > data_api.STUDY_GAP_LIMIT
    if gap and hasattr(window, '_flush_seg'):
        window._flush_seg(last)
        window._seg_start=now
        window._seg_key=getattr(window, '_study_key', None) or ''
    end = last if gap else now
    delta = max(0, end - window.study_start_timestamp)
    if delta:
        start = getattr(window, "study_start_dt", None) or dt.datetime.fromtimestamp(window.study_start_timestamp)
        data_api.add_study_span(store_for(window), start, delta)
        key = getattr(window, '_study_key', None)
        if key:
            data_api.add_study_span_key(store_for(window), start, delta, key)
        window._study_save_pending = True
    # 数据层保留小数秒；暂停/切换归属也不能丢掉不足一秒的时长。
    window.study_start_timestamp = now if gap else window.study_start_timestamp + delta
    window.study_start_dt = dt.datetime.fromtimestamp(window.study_start_timestamp)
    # 先推进已记入内存的区间，再尝试落盘；磁盘临时被网盘/杀软占用时，
    # 下一拍重试保存同一份数据，不能把上一段再记一遍。
    if getattr(window, "_study_save_pending", False):
        data_api.save_data(store_for(window))
        window._study_save_pending = False


def seconds_for(window, date=None, now=None):
    date = date or window.current_date
    now = time.time() if now is None else now
    start = None
    elapsed = 0
    if window.study_running and window.study_start_timestamp is not None:
        end = now
        last = getattr(window, "_last_tick_ts", None)
        if last is not None and now - last > data_api.STUDY_GAP_LIMIT:
            end = last
        elapsed = max(0, end - window.study_start_timestamp)
        start = getattr(window, "study_start_dt", None) or dt.datetime.fromtimestamp(window.study_start_timestamp)
    value = data_api.study_view_seconds(store_for(window), date,
                                       now=dt.datetime.fromtimestamp(now),
                                       start_dt=start, elapsed=elapsed)
    view = getattr(window, "active_view", None)
    if hasattr(view, "pending_for_date"):
        value += view.pending_for_date(date, now=dt.datetime.fromtimestamp(now))
    return value


def paint(window):
    window.study_accumulated_seconds = data_api.study_view_seconds(store_for(window), window.current_date)
    window.header.update_timer_display(window.study_running, seconds_for(window))
    view = getattr(window, "active_view", None)
    if hasattr(view, "refresh_study_times"):
        view.refresh_study_times()


def tick(window):
    now = time.time()
    try:
        if window.study_running and window.study_start_timestamp is not None:
            last = getattr(window, "_last_tick_ts", None)
            start = getattr(window, "study_start_dt", None) or dt.datetime.fromtimestamp(window.study_start_timestamp)
            if (getattr(window, "_study_save_pending", False)
                    or (last is not None and now - last > data_api.STUDY_GAP_LIMIT)
                    or start.date() != dt.datetime.fromtimestamp(now).date()
                    or now - window.study_start_timestamp >= 30):
                checkpoint(window, now)
        window._update_timer_pill()
    finally:
        # 异常仍交给 Tk 的回调错误报告，但不能把计时节拍一起杀掉。
        window._last_tick_ts = now
        window.after(1000, window._schedule_study_tick)
