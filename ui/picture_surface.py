"""保持控件可交互的底图层；按实际尺寸和图片修改时间缓存。"""
from pathlib import Path
import tkinter as tk


def apply_surface(widget, path, fade, color):
    from ui.modern_final import _cover_blend
    if not widget.winfo_exists():
        return
    shade=widget._apply_appearance_mode(color)
    size=(max(widget.winfo_width(),120),max(widget.winfo_height(),90))
    old=getattr(widget,'_surface_label',None)
    if not path or not Path(path).is_file():
        if old and old.winfo_exists():
            old.destroy()
        widget._surface_label=None
        return
    signature=(path,size,fade,shade,Path(path).stat().st_mtime)
    if getattr(widget,'_surface_signature',None)==signature and old and old.winfo_exists():
        return
    try:
        photo=_cover_blend(path,size,shade,float(fade)/100,master=widget)
    except (OSError,ValueError):
        return
    if not old or not old.winfo_exists():
        old=tk.Label(widget,bd=0,highlightthickness=0)
        old.place(x=0,y=0,relwidth=1,relheight=1)
        widget._surface_label=old
    old.configure(image=photo)
    old.image=photo
    # Label.lower 会调用 Canvas.lower：直接使用窗口堆叠命令。
    widget.tk.call('lower',old._w)
    widget._surface_signature=signature
