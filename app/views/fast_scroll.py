"""Native scrolling without global bindings for every hidden editor."""
import tkinter as tk
from tkinter import ttk

class FastScrollFrame(tk.Frame):
    def __init__(self,master,*,fg_color):
        self._parent_frame=tk.Frame(master,bg=fg_color,bd=0,highlightthickness=0)
        self._parent_frame.grid_columnconfigure(0,weight=1)
        self._parent_frame.grid_rowconfigure(0,weight=1)
        self._parent_canvas=tk.Canvas(self._parent_frame,bg=fg_color,highlightthickness=0,
                                      width=200,height=200,yscrollincrement=24)
        self._parent_canvas.grid(row=0,column=0,sticky="nsew")
        scrollbar=ttk.Scrollbar(self._parent_frame,orient="vertical",command=self._parent_canvas.yview)
        scrollbar.grid(row=0,column=1,sticky="ns")
        self._parent_canvas.configure(yscrollcommand=scrollbar.set)
        super().__init__(self._parent_canvas,bg=fg_color,bd=0,highlightthickness=0)
        self._window=self._parent_canvas.create_window(0,0,window=self,anchor="nw")
        self._last_width=0
        self._last_region=None
        self.bind("<Configure>",self._region,add="+")
        self._parent_canvas.bind("<Configure>",self._fit,add="+")

    def _fit(self,event):
        if event.width!=self._last_width:
            self._last_width=event.width
            self._parent_canvas.itemconfigure(self._window,width=event.width)

    def _region(self,_event=None):
        region=self._parent_canvas.bbox(self._window)
        if region is not None and region!=self._last_region:
            self._last_region=region
            self._parent_canvas.configure(scrollregion=region)

    def grid(self,**kwargs):
        return self._parent_frame.grid(**kwargs)

    def grid_remove(self):
        return self._parent_frame.grid_remove()

    def grid_info(self):
        return self._parent_frame.grid_info()

    def winfo_manager(self):
        return self._parent_frame.winfo_manager()

    def wheel(self,event):
        widget=event.widget
        if widget is not self._parent_canvas and widget is not self and not str(widget).startswith(str(self)+"."):
            return None
        if widget is not self._parent_canvas and widget.winfo_class() in ("Treeview","Listbox","Text"):
            return None
        # The calendar handles its own wheel, and returns break on its widget binding.
        if getattr(event,"num",None) in (4,5):
            step=-1 if event.num==4 else 1
        else:
            delta=getattr(event,"delta",0)
            if not delta:
                return None
            step=-1 if delta>0 else 1
            if abs(delta)>=120:
                step*=max(1,abs(delta)//120)
        self._parent_canvas.yview_scroll(step,"units")
        return "break"
