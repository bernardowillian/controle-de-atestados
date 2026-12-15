import sys

def main():
    from time import perf_counter
    started=perf_counter()
    from app.services.startup_log import log_event, log_path
    log_event("inicio_executavel")
    try:
        from app.views.main_window import MainWindow
        log_event(f"importacoes_iniciais | {round((perf_counter()-started)*1000)}ms")
        app = MainWindow()
        if app.authenticated:
            app.mainloop()
        log_event("fim_executavel")
        return 0
    except Exception as exc:
        log_event("falha_inicializacao",exc)
        text = "Não foi possível iniciar o Gaúcha Controle. Consulte:\n" + str(log_path())
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,text,"Gaúcha - Controle de Atestados",0x10)
        else:
            print(text,file=sys.stderr)
        return 1

def self_test(destination):
    from pathlib import Path
    import traceback
    result = Path(destination)
    try:
        from app.services.selftest import run
        run()
        result.write_text("OK\n",encoding="utf-8")
        return 0
    except Exception:
        result.write_text(traceback.format_exc(),encoding="utf-8")
        return 1

if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--self-test":
        raise SystemExit(self_test(sys.argv[2]))
    raise SystemExit(main())
