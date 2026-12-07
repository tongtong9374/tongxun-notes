"""Prepare a suggested task in the shared focus page without starting any timer."""
import datetime as dt


def prepare_focus(host, candidate, date):
    if date != dt.date.today().isoformat():
        return False, "历史和未来计划可查看；专注入口仅用于今天。"
    if not candidate or candidate.get('done'):
        return False, "当前没有可准备的待办任务。"
    panel = getattr(host, '_workspace_panel', None)
    owner = panel if panel is not None and panel.winfo_exists() else host
    view = getattr(owner, 'active_view', None)
    # Never overwrite a paused/running session's activity or accounting subject.
    if view is not None and hasattr(view, 'act_entry') and (
            view.is_running or view.seconds > 0 or getattr(view, '_save_pending', False)):
        return False, "已有专注会话，请先结清后再准备新任务。"
    sections = (getattr(host, 'data_store', None) or getattr(host, 'data', {})).get('sections') or []
    section = next((s for s in sections if s.get('key') == candidate.get('key')), None)
    if section is None:
        return False, "任务所属分类已变化，请刷新后重试。"
    if hasattr(host, '_on_navigate'):
        host._on_navigate('focus')
        view = host.active_view
    elif hasattr(host, 'navigate'):
        host.navigate('focus')
        view = host.active_view
    elif hasattr(host, '_open_workspace_page'):
        host._open_workspace_page('focus')
        view = host._workspace_panel.active_view
    else:
        return False, "请从专注工作台准备这项任务。"
    view.subject_dropdown.set(section['name'])
    view._remember_subject(section['name'])
    view.act_entry.delete(0, 'end')
    view.act_entry.insert(0, candidate['text'])
    view.act_entry.focus_set()
    return True, "已带入任务和学科，点击开始即可专注。"
