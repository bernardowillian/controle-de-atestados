"""Read-only image viewer. Writes nothing; `on_open` is the caller's own action."""
from io import BytesIO
from tkinter import Canvas,ttk
from PIL import Image,ImageOps,ImageTk
import customtkinter as ctk
from app.theme import COLORS as C
from app.views.native_widgets import Frame,Label,Button

MAX_PREVIEW_PIXELS=40_000_000
MAX_RENDER_PIXELS=16_000_000

def decode_image(data):
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in ("PNG","JPEG"):
                raise ValueError("Formato de imagem não suportado.")
            if source.width*source.height>MAX_PREVIEW_PIXELS:
                raise ValueError("Imagem muito grande para visualização interna. Use Salvar no PC.")
            return ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError,Image.DecompressionBombError) as exc:
        raise ValueError("Não foi possível decodificar a imagem.") from exc

class ImagePreview(ctk.CTkToplevel):
    def __init__(self,master,name,image,*,on_open=None):
        super().__init__(master)
        self.image=image
        self.photo=None
        self.zoom=1.0
        self.fitted=True
        self._resize_job=None
        self.parent_grab=master.grab_current()
        self.title("Gaúcha | Visualizar imagem")
        self.geometry(f"{min(950,max(600,self.winfo_screenwidth()-100))}x{min(700,max(420,self.winfo_screenheight()-100))}")
        self.minsize(550,380)
        self.transient(master)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(1,weight=1)
        Label(self,text=name,wraplength=550,justify="left").grid(row=0,column=0,sticky="w",padx=12,pady=6)
        area=Frame(self)
        area.grid(row=1,column=0,sticky="nsew",padx=12)
        area.grid_columnconfigure(0,weight=1)
        area.grid_rowconfigure(0,weight=1)
        self.canvas=Canvas(area,bg="#35383D",highlightthickness=0)
        self.canvas.grid(row=0,column=0,sticky="nsew")
        y=ttk.Scrollbar(area,orient="vertical",command=self.canvas.yview)
        x=ttk.Scrollbar(area,orient="horizontal",command=self.canvas.xview)
        y.grid(row=0,column=1,sticky="ns")
        x.grid(row=1,column=0,sticky="ew")
        self.canvas.configure(xscrollcommand=x.set,yscrollcommand=y.set)
        self.canvas.bind("<Configure>",self.resized)
        self.canvas.bind("<ButtonPress-1>",lambda e:self.canvas.scan_mark(e.x,e.y))
        self.canvas.bind("<B1-Motion>",lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1))
        footer=Frame(self)
        footer.grid(row=2,column=0,sticky="ew",padx=12,pady=8)
        for name,action in (("Ajustar à janela",self.fit),("−",lambda:self.change_zoom(1/1.25)),("+",lambda:self.change_zoom(1.25)),("100%",lambda:self.set_zoom(1))):
            Button(footer,text=name,command=action,fg_color=C["primary"]).pack(side="left",padx=(0,6))
        self.percent=Label(footer,text="")
        self.percent.pack(side="left",padx=8)
        Button(footer,text="Fechar",command=self.close,fg_color=C["muted"]).pack(side="right")
        if on_open is not None:
            Button(footer,text="Abrir no aplicativo",command=on_open,
                   fg_color=C["blue"]).pack(side="right",padx=(0,6))
        self.bind("<Escape>",lambda _:self.close())
        self.update_idletasks()
        self.fit()
        self.lift()
        if not self.winfo_viewable():
            self.wait_visibility()
        self.grab_set()

    def resized(self,_event):
        if self.fitted:
            if self._resize_job is not None:
                self.after_cancel(self._resize_job)
            self._resize_job=self.after(100,self.fit)

    def fit(self):
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
            self._resize_job=None
        self.fitted=True
        w,h=max(1,self.canvas.winfo_width()-12),max(1,self.canvas.winfo_height()-12)
        self.zoom=min(w/self.image.width,h/self.image.height,1.0)
        self.render()

    def set_zoom(self,zoom):
        self.fitted=False
        self.zoom=max(0.01,min(zoom,4.0))
        self.render()

    def change_zoom(self,factor):
        self.set_zoom(self.zoom*factor)

    def render(self):
        # Bound rendered raster size independently of original file size.
        cap=(MAX_RENDER_PIXELS/(self.image.width*self.image.height))**0.5
        self.zoom=min(self.zoom,cap)
        width=max(1,round(self.image.width*self.zoom))
        height=max(1,round(self.image.height*self.zoom))
        resized=self.image.resize((width,height),Image.Resampling.LANCZOS)
        self.photo=ImageTk.PhotoImage(resized,master=self.canvas)
        self.canvas.delete("all")
        self.canvas.create_image(0,0,anchor="nw",image=self.photo)
        self.canvas.configure(scrollregion=(0,0,width,height))
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)
        self.percent.configure(text=f"{self.zoom*100:.0f}%")

    def close(self):
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
            self._resize_job=None
        previous=self.parent_grab
        self.destroy()
        if previous is not None and previous.winfo_exists():
            previous.grab_set()
