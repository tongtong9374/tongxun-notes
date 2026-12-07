"""One owner-bound hint layer per Tk interpreter; never creates a desktop popup.

Hints are ordinary child widgets in their host's client area. Lifecycle and
pending callbacks are centralized so classic notes and other UI hints cannot
leave separate topmost windows behind dialogs or unrelated applications.
"""
import tkinter as tk
import weakref


def tooltip_widget_visible(widget):
    try:
        host=widget.winfo_toplevel()
        if not (widget.winfo_exists() and widget.winfo_ismapped()
                and host.winfo_viewable() and host.state() not in ('iconic','withdrawn')):
            return False
        grab=host.grab_current()
        return grab is None or grab.winfo_toplevel() is host
    except tk.TclError:
        return False


def _color(value):
    if isinstance(value,(tuple,list)):
        import customtkinter as ctk
        return value[1 if ctk.get_appearance_mode()=='Dark' else 0]
    return value


class HoverHintManager:
    WATCH_MS=100

    @classmethod
    def for_widget(cls,widget):
        root=widget._root()
        manager=getattr(root,'_hover_hint_manager',None)
        if manager is None:
            manager=cls(root)
            root._hover_hint_manager=manager
        manager.register_host(widget.winfo_toplevel())
        return manager

    def __init__(self,root):
        self.root=root
        self.hosts=weakref.WeakSet()
        self.pending=None
        self.pending_job=None
        self.current=None
        self.popup=None
        self.watch_job=None
        self.generation=0

    def register_host(self,host):
        if host in self.hosts:
            return
        self.hosts.add(host)
        for sequence in ('<ButtonPress>','<KeyPress>','<MouseWheel>','<FocusOut>'):
            host.bind(sequence,lambda event,h=host:self.dismiss_host(h),add='+')
        for sequence in ('<Unmap>','<Configure>','<Destroy>'):
            host.bind(sequence,lambda event,h=host:self._host_event(event,h),add='+')

    def _host_event(self,event,host):
        if event.widget is host:
            self.dismiss_host(host)
            if event.type==tk.EventType.Destroy:
                self.hosts.discard(host)

    def _cancel(self,name):
        job=getattr(self,name)
        setattr(self,name,None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass

    def dismiss(self):
        self.generation+=1
        self._cancel('pending_job')
        self._cancel('watch_job')
        self.pending=None
        owner,popup=self.current,self.popup
        self.current=self.popup=None
        if popup is not None:
            try:
                popup.destroy()
            except tk.TclError:
                pass
        if owner is not None:
            owner._visibility_changed(None)

    def dismiss_host(self,host):
        if ((self.pending is not None and self.pending.host is host)
                or (self.current is not None and self.current.host is host)):
            self.dismiss()

    def cancel_owner(self,owner):
        if self.pending is owner or self.current is owner:
            self.dismiss()

    def cancel_pending(self,owner):
        if self.pending is owner:
            self.generation+=1
            self._cancel('pending_job')
            self.pending=None

    def request(self,owner,delay):
        self.dismiss()
        if not tooltip_widget_visible(owner.widget):
            return
        self.pending=owner
        token=self.generation
        if delay:
            self.pending_job=self.root.after(delay,lambda:self._show(owner,token))
        else:
            self._show(owner,token)

    def show_now(self,owner):
        self.request(owner,0)

    def _show(self,owner,token):
        if token!=self.generation or self.pending is not owner:
            return
        self.pending_job=None
        self.pending=None
        if not tooltip_widget_visible(owner.widget):
            return
        text=owner._text().strip()
        if not text:
            return
        host=owner.host
        popup=None
        try:
            options=owner._options()
            background=_color(options.get('background','#FFFFE0'))
            foreground=_color(options.get('foreground','#202020'))
            font=options.get('font',('Microsoft YaHei',11))
            try:
                font=owner.widget._apply_font_scaling(font)
                scale=owner.widget._get_widget_scaling()
            except (AttributeError,ValueError):
                scale=1
            available_w=host.winfo_width()-16
            anchor_top=owner.widget.winfo_rooty()-host.winfo_rooty()
            anchor_bottom=anchor_top+owner.widget.winfo_height()
            anchor_left=owner.widget.winfo_rootx()-host.winfo_rootx()
            if (anchor_bottom<=0 or anchor_top>=host.winfo_height()
                    or anchor_left+owner.widget.winfo_width()<=0
                    or anchor_left>=host.winfo_width()):
                return
            # Keep the hint above or below the trigger, never covering it and
            # producing a Leave/Enter loop when a long note fills the window.
            available_h=min(host.winfo_height()-16,
                max(anchor_top-12,host.winfo_height()-anchor_bottom-12))
            if available_w<40 or available_h<24:
                return
            wrap=max(24,min(round(options.get('wraplength',280)*scale),available_w-24))
            # Deliberately a child Frame, not a Toplevel/transient/topmost window.
            popup=tk.Frame(host,background=background,borderwidth=1,relief='solid')
            label=tk.Label(popup,text=text,background=background,foreground=foreground,
                           font=font,wraplength=wrap,justify='left',anchor='w',
                           padx=round(10*scale),pady=round(6*scale))
            label.pack()
            self.current,self.popup=owner,popup
            host.update_idletasks()
            if self.current is not owner or self.popup is not popup:
                return
            if not tooltip_widget_visible(owner.widget):
                self.dismiss()
                return
            # An unusually long note remains bounded by the client area.
            if popup.winfo_reqheight()>available_h:
                lo,hi,best=0,len(text),0
                while lo<=hi:
                    mid=(lo+hi)//2
                    label.configure(text=text[:mid].rstrip()+'…')
                    host.update_idletasks()
                    if popup.winfo_reqheight()<=available_h:
                        best=mid;lo=mid+1
                    else:
                        hi=mid-1
                label.configure(text=text[:best].rstrip()+'…')
                host.update_idletasks()
            w,h=popup.winfo_reqwidth(),popup.winfo_reqheight()
            left=anchor_left+12
            below=anchor_bottom+4
            if below+h>host.winfo_height()-8:
                below=anchor_top-h-4
            x=max(8,min(left,host.winfo_width()-w-8))
            y=max(8,min(below,host.winfo_height()-h-8))
            # Plain Tk coordinates are physical pixels; avoid applying CTk DPI
            # scaling a second time to winfo measurements.
            popup.place(x=x,y=y)
            popup.lift()
            owner._visibility_changed(popup)
            self.watch_job=self.root.after(self.WATCH_MS,self._watch)
        except tk.TclError:
            if self.current is owner:
                self.dismiss()
            elif popup is not None:
                popup.destroy()

    def _watch(self):
        self.watch_job=None
        owner=self.current
        if owner is None:
            return
        if not tooltip_widget_visible(owner.widget):
            self.dismiss()
        else:
            self.watch_job=self.root.after(self.WATCH_MS,self._watch)


def hide_tooltips(widget):
    """Dismiss visible and queued hints before opening a modal UI."""
    try:
        manager=getattr(widget._root(),'_hover_hint_manager',None)
        if manager is not None:
            manager.dismiss()
    except tk.TclError:
        pass
