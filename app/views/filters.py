"""Reusable exact-value filters combined with the existing text searches."""
import customtkinter as ctk
from app.views.native_widgets import Frame as NativeFrame, Label as NativeLabel, Button as NativeButton
from app.theme import COLORS as C
from app.services.text_rules import search_key
from app.views.form_fields import FullClickComboBox

ALL = "— Todos —"

def catalog_options(path,table,rows=(),key=None):
    from app.services.cadastros import list_catalog  # somente telas locais legadas
    values=[r["nome"] for r in list_catalog(path,table)]
    if key:
        values.extend(r.get(key) for r in rows)
    return sorted({search_key(v) for v in values if v})

class FilterBar(NativeFrame):
    def __init__(self,master,labels,command,inline=False):
        super().__init__(master,fg_color="transparent")
        self.command=command
        self.fields={}
        for i,label in enumerate(labels):
            group=NativeFrame(self,fg_color="transparent")
            group.grid(row=i//3,column=i%3,sticky="ew",padx=(0,6),pady=2)
            self.grid_columnconfigure(i%3,weight=1)
            NativeLabel(group,text=label,anchor="w",text_color=C["muted"]).pack(fill="x")
            field=FullClickComboBox(group,values=[ALL],state="readonly",width=120,
                                    command=lambda _:self.command())
            field.set(ALL)
            field.pack(fill="x")
            self.fields[label]=field
        if inline:  # cliente 2.0: botão padronizado na mesma linha dos campos
            from app.views.ui import ActionButton
            self.reset_button=ActionButton(self,"Limpar filtros",self.reset,kind="neutral",
                                           icon="clear_filter")
            self.reset_button.grid(row=(len(labels)-1)//3,column=min(len(labels),3),sticky="sw")
            return
        self.reset_button=NativeButton(self,text="Limpar filtros",width=115,
                                      fg_color=C["muted"],command=self.reset)
        self.reset_button.grid(row=(len(labels)+2)//3,column=0,columnspan=3,sticky="w",pady=(4,2))

    def options(self,label,values):
        field=self.fields[label]
        choices=[ALL]+list(dict.fromkeys(v for v in values if v and v!=ALL))
        current=field.get()
        if list(field.cget('values'))!=choices:
            field.configure(values=choices)
        if current not in choices:
            field.set(ALL)

    def value(self,label):
        v=self.fields[label].get()
        return "" if v==ALL else v

    def matcher(self):
        selected={k:search_key(self.value(k)) for k in self.fields}
        def matches(**values):
            return all(not selected[k] or search_key(str(v or ""))==selected[k] for k,v in values.items())
        return matches

    def matches(self,**values):
        return self.matcher()(**values)

    def reset(self,notify=True):
        for field in self.fields.values():
            field.set(ALL)
        if notify:
            self.command()

    def enabled(self,enabled):
        for field in self.fields.values():
            field.configure(state="readonly" if enabled else "disabled")
        self.reset_button.configure(state="normal" if enabled else "disabled")
