"""Lightweight native Tk widgets for the application's fixed light theme."""
import tkinter as tk
import tkinter.font as tkfont
import sys
from app.theme import COLORS as C, FONT

def background(master):
    while master is not None:
        for key in ("fg_color","bg"):
            try:
                value=master.cget(key)
            except (tk.TclError,ValueError,AttributeError):
                continue
            if isinstance(value,(tuple,list)):
                value=value[0]
            if value and value!="transparent":
                return value
        master=getattr(master,"master",None)
    return C["background"]

def color(value,master):
    return background(master) if value in (None,"transparent") else value

def scale(master):
    root=master._root()
    if not hasattr(root,"_sst_native_scale"):
        root._sst_native_scale=max(.75,min(3.0,root.winfo_fpixels("1i")/96))
    return root._sst_native_scale

def pixels(master,value):
    return max(1,round(value*scale(master))) if value else 0

def font_spec(master,font=None):
    family,size,*style=font or (FONT,13)
    if sys.platform.startswith("linux") and family==FONT:
        family="DejaVu Sans"
    return (family,-pixels(master,abs(size)),*style)

def metrics(master,font):
    root=master._root()
    cache=getattr(root,"_sst_native_metrics",None)
    if cache is None:
        cache=root._sst_native_metrics={}
    if font not in cache:
        f=tkfont.Font(root=root,font=font)
        cache[font]=(max(1,f.measure("0")),max(1,f.metrics("linespace")))
    return cache[font]

def dimensions(master,font,width,height):
    char,line=metrics(master,font)
    result={}
    if width is not None:
        result["width"]=max(1,round(pixels(master,width)/char))
    if height is not None:
        result["height"]=max(1,round(pixels(master,height)/line))
    return result

class Frame(tk.Frame):
    def __init__(self,master,fg_color="transparent",border_width=0,border_color=C["border"],
                 corner_radius=0,width=None,height=None,**kwargs):
        self._fg_color=fg_color
        if width is not None: kwargs["width"]=pixels(master,width)
        if height is not None: kwargs["height"]=pixels(master,height)
        super().__init__(master,bg=color(fg_color,master),bd=0,highlightthickness=pixels(master,border_width),
                         highlightbackground=border_color,highlightcolor=border_color,**kwargs)

    def cget(self,key):
        if key=="fg_color":
            return self._fg_color
        return super().cget(key)

    def _apply_font_scaling(self,font):
        return font_spec(self,font)

class Label(tk.Label):
    def __init__(self,master,text="",text_color=C["text"],fg_color="transparent",font=None,
                 width=None,height=None,wraplength=0,**kwargs):
        spec=font_spec(master,font)
        size=dimensions(master,spec,width,height) if width is not None or height is not None else {}
        super().__init__(master,text=text,fg=text_color,bg=color(fg_color,master),font=spec,
                         bd=0,highlightthickness=0,padx=0,pady=0,
                         wraplength=pixels(master,wraplength),**size,**kwargs)

    def configure(self,cnf=None,**kwargs):
        if "text_color" in kwargs: kwargs["fg"]=kwargs.pop("text_color")
        if "fg_color" in kwargs: kwargs["bg"]=color(kwargs.pop("fg_color"),self.master)
        if "wraplength" in kwargs: kwargs["wraplength"]=pixels(self.master,kwargs["wraplength"])
        if "font" in kwargs: kwargs["font"]=font_spec(self.master,kwargs["font"])
        return super().configure(cnf,**kwargs)

    config=configure

    def cget(self,key):
        return super().cget({"text_color":"fg","fg_color":"bg"}.get(key,key))

class Button(tk.Button):
    def __init__(self,master,text="",command=None,fg_color=C["primary"],hover_color=C["primary_hover"],
                 text_color="#FFFFFF",font=None,width=140,height=28,border_width=0,
                 border_color=C["border"],corner_radius=0,**kwargs):
        self._fg_color=fg_color
        self._hover_color=hover_color
        self._text_color=text_color
        spec=font_spec(master,font)
        self._minimum_width=dimensions(master,spec,width,None)["width"]
        # Leave room for long labels, including dynamically updated attachment counts.
        self._font_spec=spec
        padding=max(2,(pixels(master,height)-metrics(master,spec)[1])//2)
        super().__init__(master,text=text,command=command,bg=color(fg_color,master),fg=text_color,
                         activebackground=color(hover_color,master),activeforeground=text_color,
                         disabledforeground="#A2AAA5",font=spec,relief="flat",overrelief="flat",
                         bd=0,highlightthickness=pixels(master,border_width),
                         highlightbackground=border_color,highlightcolor=border_color,
                         padx=pixels(master,3),pady=padding,
                         cursor="arrow" if kwargs.get("state")=="disabled" else "hand2",
                         width=max(self._minimum_width,len(text)+1),**kwargs)
        self.bind("<Enter>",self._enter,add="+")
        self.bind("<Leave>",self._leave,add="+")
        self.bind("<Return>",self._keyboard,add="+")

    def _keyboard(self,_event):
        self.invoke()
        return "break"

    def _enter(self,_event):
        if str(self.cget("state"))!="disabled":
            super().configure(bg=color(self._hover_color,self.master))

    def _leave(self,_event):
        super().configure(bg=color(self._fg_color,self.master))

    def configure(self,cnf=None,**kwargs):
        if "fg_color" in kwargs:
            self._fg_color=kwargs.pop("fg_color")
            kwargs["bg"]=color(self._fg_color,self.master)
        if "hover_color" in kwargs:
            self._hover_color=kwargs.pop("hover_color")
            kwargs["activebackground"]=color(self._hover_color,self.master)
        if "text_color" in kwargs:
            self._text_color=kwargs.pop("text_color")
            kwargs.update(fg=self._text_color,activeforeground=self._text_color)
        if "state" in kwargs:
            kwargs["cursor"]="arrow" if kwargs["state"]=="disabled" else "hand2"
        if "text" in kwargs:
            kwargs["width"]=max(self._minimum_width,len(str(kwargs["text"]))+1)
        return super().configure(cnf,**kwargs)

    config=configure

    def cget(self,key):
        if key=="fg_color": return self._fg_color
        if key=="hover_color": return self._hover_color
        if key=="text_color": return self._text_color
        return super().cget(key)
