"""Compare native and CTk rendering with identical synthetic widgets; no real data."""
import sys
from pathlib import Path
from statistics import median
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import customtkinter as ctk
from app.views import native_widgets as native

def run(root,frame,label,button):
    build=perf_counter()
    page=frame(root,fg_color="#F5F7F5")
    page.pack(fill="both",expand=True)
    for i in range(24):
        card=frame(page,fg_color="#FFFFFF",border_width=1,border_color="#E0E7E1")
        card.grid(row=i//4,column=i%4,sticky="ew",padx=3,pady=3)
        label(card,text="Indicador fictício",font=("Segoe UI",12)).pack()
        button(card,text="Consultar",width=110,fg_color="#118B38").pack()
    build_ms=(perf_counter()-build)*1000
    display=perf_counter()
    root.update_idletasks()
    root.update()
    display_ms=(perf_counter()-display)*1000
    page.destroy()
    root.update_idletasks()
    return build_ms,display_ms

def main():
    ctk.set_appearance_mode("light")
    root=ctk.CTk()
    root.geometry("1000x700")
    root.update()
    variants=(("CustomTkinter",ctk.CTkFrame,ctk.CTkLabel,ctk.CTkButton),
              ("Tk nativo",native.Frame,native.Label,native.Button))
    values={v[0]:[] for v in variants}
    try:
        for round_ in range(3):
            for name,*widgets in variants[::1 if round_%2==0 else -1]:
                values[name].append(run(root,*widgets))
        for name,rows in values.items():
            print(f"{name}: construção {median(r[0] for r in rows):.1f} ms | "
                  f"layout/eventos {median(r[1] for r in rows):.1f} ms | "
                  f"total {median(sum(r) for r in rows):.1f} ms (mediana de 3)")
    finally:
        root.destroy()

if __name__=="__main__":
    main()
