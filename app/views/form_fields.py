"""Required labels and CPF input."""
import customtkinter as ctk
from app.views.native_widgets import Label as NativeLabel
from tkinter import StringVar
from app.theme import COLORS as C
from app.services.text_rules import mask_cpf

def field_label(master,text,required=False):
    widget = NativeLabel(master,text=text)
    set_required(widget,text,required)
    return widget

def set_required(widget,text,required=True):
    widget.configure(text=text+(" *" if required else ""),text_color=C["danger"] if required else C["text"])

def required_hint(master):
    return NativeLabel(master,text="* Campos obrigatórios",text_color=C["danger"])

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


class FullClickComboBox(ctk.CTkComboBox):
    """Open readonly selectors from the text, arrow or surrounding field.

    CustomTkinter 5.2.2 binds only the arrow-side canvas tags by default.
    Keep its dropdown and selection callbacks, replacing only mouse opening.
    Editable entries retain their normal text-editing behavior.
    """
    def __init__(self,master,**kwargs):
        super().__init__(master,**kwargs)
        self._menu_values=tuple(self.cget("values"))
        # The pinned CTk version exposes no public canvas binding API.
        # Remove both native tag click handlers so one click opens only once.
        for tag in ("right_parts","dropdown_arrow"):
            self._canvas.tag_unbind(tag,"<Button-1>")
        self._canvas.bind("<Button-1>",self._open_from_canvas,add="+")
        self.bind("<Button-1>",self._open_from_entry,add="+")
        self.bind("<space>",self._open_from_entry,add="+")
        self.bind("<Return>",self._open_from_entry,add="+")
        self.bind("<Alt-Down>",self._open_from_entry,add="+")
        self._update_entry_cursor()

    def _update_entry_cursor(self):
        self._entry.configure(cursor="hand2" if self.cget("state")=="readonly" else
                              "arrow" if self.cget("state")=="disabled" else "xterm")

    def configure(self,require_redraw=False,**kwargs):
        # CTk 5.2.2 eagerly rebuilds one native menu command per value.
        # Search results may contain thousands of employees/records. Store the
        # choices immediately, but construct the native menu only on opening.
        if "values" in kwargs and hasattr(self,"_menu_values"):
            self._values=list(kwargs.pop("values"))
        super().configure(require_redraw=require_redraw,**kwargs)
        if "state" in kwargs and hasattr(self,"_entry"):
            self._update_entry_cursor()

    def _open_dropdown_menu(self):
        values=tuple(self.cget("values"))
        if values!=self._menu_values:
            self._dropdown_menu.configure(values=list(values))
            self._menu_values=values
        super()._open_dropdown_menu()

    def _open_from_canvas(self,event=None):
        if self.cget("state")!="disabled" and self.cget("values"):
            self.focus_set()
            self._open_dropdown_menu()
        return "break"

    def _open_from_entry(self,event=None):
        state=self.cget("state")
        if state=="readonly":
            return self._open_from_canvas(event)
        if state=="disabled":
            return "break"
        return None
