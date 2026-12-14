"""Tabela compartilhada pelos módulos CAT e relatórios."""
from tkinter import ttk
import customtkinter as ctk
from app.theme import COLORS as C

class DataTable(ctk.CTkFrame):
    def __init__(self, master, columns, widths, height=10):
        super().__init__(master,fg_color=C["surface"])
        self.grid_columnconfigure(0,weight=1)
        self.grid_rowconfigure(0,weight=1)
        ids = tuple(f"c{i}" for i in range(len(columns)))
        self.tree = ttk.Treeview(self,columns=ids,show="headings",height=height,selectmode="browse")
        for key,title,width in zip(ids,columns,widths):
            self.tree.heading(key,text=title)
            self.tree.column(key,width=width,minwidth=55,stretch=False)
        self.tree.grid(row=0,column=0,sticky="nsew")
        y = ttk.Scrollbar(self,orient="vertical",command=self.tree.yview)
        x = ttk.Scrollbar(self,orient="horizontal",command=self.tree.xview)
        y.grid(row=0,column=1,sticky="ns")
        x.grid(row=1,column=0,sticky="ew")
        self.tree.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        for seq in ("<Button-4>","<Button-5>","<MouseWheel>"):
            self.tree.bind(seq,self.wheel)
        for seq in ("<Shift-Button-4>","<Shift-Button-5>","<Shift-MouseWheel>"):
            self.tree.bind(seq,lambda event:self.wheel(event,True))

    def wheel(self,event,horizontal=False):
        step = -1 if getattr(event,"num",None)==4 or getattr(event,"delta",0)>0 else 1
        (self.tree.xview_scroll if horizontal else self.tree.yview_scroll)(step,"units")
        return "break"

    def populate(self,rows):
        items = self.tree.get_children()
        if items:
            self.tree.delete(*items)
        for key,values in rows:
            self.tree.insert("","end",iid=str(key),values=values)
