"""Compact dashboard and one native canvas for the monthly timeline."""
from datetime import date
import tkinter as tk
from tkinter import ttk
import tkinter.font as tkfont
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from app.theme import COLORS as C,FONT
from app.services.atestados import TIPOS,MOTIVOS,format_date,status
from app.services.overview import overview,calendar_records,calendar_weeks
from app.views.report_widgets import DataTable

MONTHS=("Janeiro","Fevereiro","Março","Abril","Maio","Junho","Julho","Agosto","Setembro","Outubro","Novembro","Dezembro")
WEEKDAYS=("Seg","Ter","Qua","Qui","Sex","Sáb","Dom")
PALETTE={"Em afastamento":("#118B38","#FFFFFF"),"Programado":("#F59C00","#2C303B"),
         "Finalizado":("#426B87","#FFFFFF"),"Sem afastamento":("#68706B","#FFFFFF")}

class CalendarView(NativeFrame):
    def __init__(self,master,path):
        super().__init__(master,fg_color=C["surface"],border_width=1,border_color=C["border"])
        self.path=path
        self.month=date.today().replace(day=1)
        self.weeks=[]
        self.hits={}
        self.hovered=None
        self.pending=None
        self.drawn_width=None
        self.grid_columnconfigure(0,weight=1)
        header=NativeFrame(self,fg_color="transparent")
        header.grid(row=0,column=0,columnspan=2,sticky="ew",padx=12,pady=(10,4))
        NativeLabel(header,text="Calendário de atestados",font=(FONT,18,"bold")).pack(side="left")
        NativeButton(header,text="Hoje",width=60,command=self.today,fg_color=C["primary"]).pack(side="right",padx=(6,0))
        NativeButton(header,text=">",width=35,command=lambda:self.shift(1),fg_color=C["primary"]).pack(side="right")
        self.month_label=NativeLabel(header,text="",width=145,font=(FONT,14,"bold"))
        self.month_label.pack(side="right",padx=4)
        NativeButton(header,text="<",width=35,command=lambda:self.shift(-1),fg_color=C["primary"]).pack(side="right")
        legend=NativeFrame(self,fg_color="transparent")
        legend.grid(row=1,column=0,columnspan=2,sticky="w",padx=12,pady=(0,5))
        for label,(color,_) in PALETTE.items():
            NativeLabel(legend,text="■ "+label,text_color=color,font=(FONT,11,"bold")).pack(side="left",padx=(0,12))
        self.canvas=tk.Canvas(self,bg=C["surface"],highlightthickness=0,height=395)
        self.canvas.grid(row=2,column=0,sticky="ew",padx=(12,0))
        scrollbar=ttk.Scrollbar(self,orient="vertical",command=self.scroll)
        scrollbar.grid(row=2,column=1,sticky="ns",padx=(0,12))
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.bind("<Configure>",self.resize)
        self.canvas.bind("<Motion>",self.motion)
        self.canvas.bind("<Leave>",lambda _:self.hide_tip())
        for seq in ("<MouseWheel>","<Button-4>","<Button-5>"):
            self.canvas.bind(seq,self.wheel)
        self.detail=NativeLabel(self,text="Passe o mouse sobre uma faixa para consultar o atestado.",
                                anchor="w",justify="left",wraplength=700,text_color=C["muted"])
        self.detail.grid(row=3,column=0,columnspan=2,sticky="ew",padx=12,pady=(5,10))
        self.label_font=tkfont.Font(root=self.canvas,family=FONT,size=10)
        self.tip_font=tkfont.Font(root=self.canvas,family=FONT,size=11)
        self.header_font=tkfont.Font(root=self.canvas,family=FONT,size=10,weight="bold")

    def refresh(self):
        self.weeks=calendar_weeks(self.month.year,self.month.month,
                                   calendar_records(self.path,self.month.year,self.month.month))
        self.month_label.configure(text=f"{MONTHS[self.month.month-1]} {self.month.year}")
        self.canvas.yview_moveto(0)
        self.draw()

    def today(self):
        self.month=date.today().replace(day=1)
        self.refresh()

    def shift(self,delta):
        year,month=divmod(self.month.year*12+self.month.month-1+delta,12)
        if 1<=year<=9999:
            self.month=date(year,month+1,1)
            self.refresh()

    def resize(self,event=None):
        if event is not None and event.width==self.drawn_width:
            return
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending=None
        if self.drawn_width is None:
            self.draw()
        else:
            self.pending=self.after_idle(self.draw)

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending=None
        super().destroy()

    def scroll(self,*args):
        self.hide_tip()
        self.canvas.yview(*args)

    def wheel(self,event):
        step=-1 if getattr(event,"num",None)==4 or getattr(event,"delta",0)>0 else 1
        self.scroll("scroll",step,"units")
        return "break"

    def fit(self,text,width):
        if self.label_font.measure(text)<=width:
            return text
        while text and self.label_font.measure(text+"…")>width:
            text=text[:-1]
        return text+"…" if text else ""

    def draw(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending=None
        self.hide_tip()
        canvas=self.canvas
        canvas.delete("all")
        self.hits={}
        width=max(canvas.winfo_width(),1)
        if width<50:
            self.drawn_width=None
            return
        self.drawn_width=width
        cell=width/7
        for i,label in enumerate(WEEKDAYS):
            canvas.create_text((i+.5)*cell,13,text=label,font=self.header_font,fill=C["muted"])
        y=26
        current=date.today()
        for week in self.weeks:
            height=max(62,28+week["lanes"]*25)
            for col,day in enumerate(week["days"]):
                x=col*cell
                is_today=bool(day and date(self.month.year,self.month.month,day)==current)
                canvas.create_rectangle(x,y,x+cell,y+height,fill="#E8F3E9" if is_today else
                                        "#F4F5F4" if not day or col>=5 else "#FFFFFF",outline=C["border"])
                if day:
                    canvas.create_text(x+7,y+12,text=str(day),anchor="w",font=self.header_font,
                                       fill=C["primary"] if is_today else C["text"])
            for bar in week["bars"]:
                row=bar["record"]
                x1=bar["first"]*cell+2
                x2=(bar["last"]+1)*cell-2
                top=y+25+bar["lane"]*25
                state=status(row,current)
                color,fg=PALETTE[state]
                tag=canvas.create_rectangle(x1,top,x2,top+21,fill=color,outline=color)
                self.hits[tag]=row
                label=("‹ " if bar["before"] else "")+row["nome"]+(" ›" if bar["after"] else "")
                txt=canvas.create_text(x1+5,top+10,text=self.fit(label,x2-x1-10),anchor="w",font=self.label_font,fill=fg)
                self.hits[txt]=row
            y+=height
        canvas.configure(scrollregion=(0,0,width,y),yscrollincrement=24)

    def hide_tip(self):
        self.canvas.delete("tooltip")
        self.hovered=None
        self.canvas.configure(cursor="")
        hint="Passe o mouse sobre uma faixa para consultar o atestado."
        if self.detail.cget("text")!=hint:
            self.detail.configure(text=hint)

    def motion(self,event):
        x=self.canvas.canvasx(event.x)
        y=self.canvas.canvasy(event.y)
        row=next((self.hits[i] for i in reversed(self.canvas.find_overlapping(x,y,x,y)) if i in self.hits),None)
        if row is None:
            if self.hovered is not None:
                self.hide_tip()
            return
        if self.hovered==row["id"]:
            return
        self.hide_tip()
        self.hovered=row["id"]
        self.canvas.configure(cursor="arrow")
        days=(date.fromisoformat(row["termino"])-date.fromisoformat(row["inicio"])).days+1 if row["afastamento"] else 0
        duration=f"{days} dia(s) corrido(s)" if row["afastamento"] else (
            f'Sem afastamento em dias • {row["minutos"]} min' if row["minutos"] else "Sem afastamento em dias")
        text=(f'{row["nome"]} • {status(row)}\n'
              f'{row["unidade_historica"]} | {row["cargo_historico"]}\n'
              f'{TIPOS[row["tipo"]]} • {MOTIVOS[row["motivo"]]}\n'
              f'{format_date(row["inicio"])} a {format_date(row["termino"])} • {duration}')
        self.detail.configure(text=text.replace("\n","  •  "))
        c=self.canvas
        max_width=max(100,min(420,c.winfo_width()-24))
        item=c.create_text(0,0,text=text,anchor="nw",width=max_width,font=self.tip_font,
                           fill=C["text"],tags=("tooltip",))
        box=c.bbox(item)
        tw,th=box[2]-box[0]+16,box[3]-box[1]+16
        left=max(4,min(x+14,c.winfo_width()-tw-4))
        top_visible=c.canvasy(0)
        bottom_visible=c.canvasy(c.winfo_height())
        top=y+15 if y+15+th<=bottom_visible else max(top_visible+3,y-th-8)
        c.coords(item,left+8,top+8)
        rect=c.create_rectangle(left,top,left+tw,top+th,fill="#FFFFFF",outline=C["notes_border"],tags=("tooltip",))
        c.tag_lower(rect,item)

class OverviewView(NativeFrame):
    CARDS=(("Atestados iniciados no mês","atestados_mes","primary"),
           ("Funcionários afastados hoje","afastados","accent"),
           ("Funcionários ativos","funcionarios","text"),
           ("CATs emitidas no mês","cats_mes","danger"),
           ("Dias de afastamento no mês","dias_mes","primary"),
           ("Retornos até 7 dias","retornos","primary"),
           ("CATs pendentes","cats_pendentes","danger"),
           ("Atestados sem anexo","sem_anexo","accent"))

    def __init__(self,master,path):
        super().__init__(master,fg_color=C["background"])
        self.path=path
        self.grid_columnconfigure(0,weight=1)
        toolbar=NativeFrame(self,fg_color="transparent")
        toolbar.grid(row=0,column=0,sticky="ew",pady=(0,5))
        self.period=NativeLabel(toolbar,text="",text_color=C["muted"],font=(FONT,12))
        self.period.pack(side="left")
        NativeButton(toolbar,text="Atualizar painel",command=self.refresh,fg_color=C["primary"]).pack(side="right")
        self.card_area=tk.Frame(self,bg=C["background"],bd=0,highlightthickness=0)
        self.card_area.grid(row=1,column=0,sticky="ew",pady=(0,10))
        self.cards=[]
        self.labels={}
        self.columns=None
        for label,key,color in self.CARDS:
            card=tk.Frame(self.card_area,bg=C["surface"],bd=0,highlightthickness=1,highlightbackground=C["border"])
            caption=tk.Label(card,text=label,bg=C["surface"],fg=C["muted"],font=self._apply_font_scaling((FONT,12)),wraplength=175,justify="left",anchor="w",height=2)
            caption.pack(anchor="w",padx=10,pady=(7,0))
            value=tk.Label(card,text="—",bg=C["surface"],fg=C[color],font=self._apply_font_scaling((FONT,26,"bold")),anchor="w",bd=0)
            value.pack(anchor="w",padx=10,pady=(0,7))
            self.labels[key]=value
            self.cards.append(card)
        self.layout(4)
        self.card_area.bind("<Configure>",self.resize_cards,add="+")
        self.calendar=CalendarView(self,path)
        self.calendar.grid(row=2,column=0,sticky="ew",pady=(0,10))
        frame=NativeFrame(self,fg_color=C["surface"],border_width=1,border_color=C["border"])
        frame.grid(row=3,column=0,sticky="ew")
        frame.grid_columnconfigure(0,weight=1)
        NativeLabel(frame,text="Retornos previstos — hoje e próximos 7 dias",font=(FONT,16,"bold")).grid(row=0,column=0,sticky="w",padx=12,pady=(10,2))
        self.return_info=NativeLabel(frame,text="",text_color=C["muted"],anchor="w")
        self.return_info.grid(row=1,column=0,sticky="ew",padx=12,pady=4)
        self.returns=DataTable(frame,["Retorno previsto","Funcionário","Unidade"],[130,310,280],height=5)
        self.returns.grid(row=2,column=0,sticky="ew",padx=12,pady=(0,10))
        NativeLabel(self,text="Dias corridos distintos por funcionário. Retornos são estimativas pelos documentos registrados; ausência de anexo não significa irregularidade.",
                     text_color=C["muted"],wraplength=720,justify="left").grid(row=4,column=0,sticky="w",pady=8)
        self.refresh()

    def layout(self,cols):
        if cols==self.columns:
            return
        self.columns=cols
        for i in range(4):
            self.card_area.grid_columnconfigure(i,weight=1 if i<cols else 0,uniform="metrics" if i<cols else "")
        for i,card in enumerate(self.cards):
            card.grid(row=i//cols,column=i%cols,sticky="nsew",padx=3,pady=3)

    def resize_cards(self,event):
        if event.width>100:
            self.layout(4 if event.width>=790 else 3 if event.width>=580 else 2)

    def refresh(self):
        today=date.today()
        data=overview(self.path,today)
        self.period.configure(text=f"Indicadores de {MONTHS[today.month-1]} {today.year} • {today:%d/%m/%Y}")
        for key,label in self.labels.items():
            value=str(len(data[key]) if key=="retornos" else data[key])
            if label.cget("text")!=value:
                label.configure(text=value)
        returns=data["retornos"]
        count_today=sum(r["retorno"]==today.isoformat() for r in returns)
        self.return_info.configure(text=f"{count_today} retorno(s) hoje • {len(returns)} no período" if returns else "Nenhum retorno previsto no período.")
        self.returns.populate((f'{r["funcionario_id"]}-{r["retorno"]}',(format_date(r["retorno"]),r["nome"],r["unidade"])) for r in returns)
        self.calendar.refresh()

    def resume(self):
        self.refresh()
