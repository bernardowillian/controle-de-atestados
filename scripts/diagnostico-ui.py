"""Isolate graphics costs without importing the application or opening its database."""
import argparse
import os
import platform
import subprocess
import sys
from statistics import median
from time import perf_counter, process_time

MODES = ('tk-default', 'tk-segoe', 'tk-hidden', 'ctk-root-tk', 'ctk')


def timed(action):
    wall, cpu = perf_counter(), process_time()
    result = action()
    return result, ((perf_counter()-wall)*1000, (process_time()-cpu)*1000)


def child(mode, rounds):
    import tkinter as tk
    import tkinter.font as fonts
    ctk = None
    if mode.startswith('ctk'):
        import customtkinter as ctk
        ctk.set_appearance_mode('light')
    root, init = timed(ctk.CTk if ctk else tk.Tk)
    try:
        root.geometry('1000x700+20+20')
        root.title('Diagnóstico gráfico — componentes fictícios')
        _, initial_map = timed(root.update)
        print(f'\n{mode}: Tcl {root.tk.call("info", "patchlevel")} | '
              f'Tk {root.tk.call("package", "provide", "Tk")} | '
              f'sistema gráfico {root.tk.call("tk", "windowingsystem")} | '
              f'escala {float(root.tk.call("tk", "scaling")):.2f}', flush=True)
        requested = 'TkDefaultFont' if mode in ('tk-default','tk-hidden','ctk-root-tk') else ('Segoe UI',12)
        font = fonts.Font(root=root, font=requested)
        print(f'Fonte efetiva: {font.actual("family")} | raiz {init[0]:.1f} ms | '
              f'exibir janela vazia {initial_map[0]:.1f} ms', flush=True)
        rows = []
        for n in range(rounds):
            if mode == 'tk-hidden':
                root.withdraw()
                root.update()
            def build():
                if mode == 'ctk':
                    page = ctk.CTkFrame(root, fg_color='#F5F7F5')
                else:
                    page = tk.Frame(root, bg='#F5F7F5')
                page.pack(fill='both', expand=True)
                for i in range(24):
                    if mode == 'ctk':
                        card = ctk.CTkFrame(page,fg_color='#FFFFFF',border_width=1)
                        label = ctk.CTkLabel(card,text='Indicador fictício',font=('Segoe UI',12))
                        button = ctk.CTkButton(card,text='Consultar',width=110)
                    else:
                        card = tk.Frame(page,bg='#FFFFFF',highlightthickness=1,highlightbackground='#E0E7E1')
                        label = tk.Label(card,text='Indicador fictício',font=requested,bg='#FFFFFF')
                        button = tk.Button(card,text='Consultar',font=requested,bg='#118B38',fg='white')
                    card.grid(row=i//4,column=i%4,sticky='ew',padx=3,pady=3)
                    label.pack()
                    button.pack()
                return page
            page, build_time = timed(build)
            _, layout = timed(root.update_idletasks)
            if mode == 'tk-hidden':
                root.deiconify()
            _, events = timed(root.update)
            _, settle = timed(root.update_idletasks)
            rows.append((build_time,layout,events,settle))
            print(f'  rodada {n+1}: ' + ' | '.join(f'{name} {w:.1f}ms (CPU {c:.1f}ms)' for name,(w,c) in zip(('montagem','idle/layout','eventos/mapa','idle final'),rows[-1])),flush=True)
            page.destroy()
            root.update()
        print('  medianas (tempo real / CPU): ' + ' | '.join(f'{name} {median(r[i][0] for r in rows):.1f}/{median(r[i][1] for r in rows):.1f}ms' for i,name in enumerate(('montagem','idle/layout','eventos/mapa','idle final'))),flush=True)
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=MODES,help='Executar somente uma variante em processo independente')
    parser.add_argument('--rounds',type=int,choices=range(1,6),default=2)
    args=parser.parse_args()
    if args.mode:
        child(args.mode,args.rounds)
        return
    print(f'Python {platform.python_version()} | {platform.system()} {platform.release()} | sessão {os.getenv("XDG_SESSION_TYPE","não informada")}',flush=True)
    print('Cada variante usa outro processo. Nenhum banco ou dado pessoal é acessado.',flush=True)
    for mode in MODES:
        try:
            completed=subprocess.run([sys.executable,os.path.abspath(__file__),'--mode',mode,'--rounds',str(args.rounds)],timeout=120)
            if completed.returncode:
                print(f'{mode}: terminou com código {completed.returncode}',flush=True)
        except subprocess.TimeoutExpired:
            print(f'{mode}: excedeu 120s e foi interrompido.',flush=True)

if __name__=='__main__':
    main()
