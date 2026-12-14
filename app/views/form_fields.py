"""Required labels and CPF input."""
import customtkinter as ctk
from tkinter import StringVar
from app.theme import COLORS as C
from app.services.text_rules import mask_cpf

def field_label(master,text,required=False):
    widget = ctk.CTkLabel(master,text=text)
    set_required(widget,text,required)
    return widget

def set_required(widget,text,required=True):
    widget.configure(text=text+(" *" if required else ""),text_color=C["danger"] if required else C["text"])

def required_hint(master):
    return ctk.CTkLabel(master,text="* Campos obrigatórios",text_color=C["danger"])

class CPFEntry(ctk.CTkEntry):
    def __init__(self,master,**kwargs):
        self.cpf_var = StringVar(master=master)
        self.mask_job = None
        self.previous = ""
        super().__init__(master,textvariable=self.cpf_var,**kwargs)
        self.mask_trace = self.cpf_var.trace_add("write",self.schedule_mask)

    def schedule_mask(self,*_):
        if self.mask_job is None:
            self.mask_job = self.after_idle(self.apply_mask)

    def apply_mask(self):
        self.mask_job = None
        raw = self.cpf_var.get()
        digits = "".join(c for c in raw if c in "0123456789")
        formatted = self.previous if len(digits)>11 else mask_cpf(raw)
        if formatted == raw:
            self.previous = formatted
            return
        cursor = self._entry.index("insert")
        left = sum(c in "0123456789" for c in raw[:cursor])
        self.cpf_var.set(formatted)
        position = 0
        for i,char in enumerate(formatted):
            if left<=0:
                break
            if char in "0123456789":
                left -= 1
            position = i+1
        self._entry.icursor(position)
        self.previous = formatted

    def destroy(self):
        self.cpf_var.trace_remove("write",self.mask_trace)
        if self.mask_job is not None:
            self.after_cancel(self.mask_job)
            self.mask_job = None
        super().destroy()
