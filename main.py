import sys

TITLE = "Gaúcha - Controle de Atestados"
_instance_mutex = None  # mantido até o processo terminar

def _show_error(text):
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,text,TITLE,0x10)
    else:
        print(text,file=sys.stderr)

def _announce_instance():
    """Mutex que o instalador consulta (AppMutex) para não atualizar o programa em uso."""
    global _instance_mutex
    from app.paths import build_info
    info = build_info()
    if info and sys.platform == "win32":
        import ctypes
        _instance_mutex = ctypes.windll.kernel32.CreateMutexW(
            None,False,"GauchaControleV2-" + info["ambiente"])

def main():
    from time import perf_counter
    started=perf_counter()
    from app.services.startup_log import log_event, log_path
    log_event("inicio_executavel")
    try:
        _announce_instance()
        from app.client.errors import ClientConfigError
        from app.views.main_window import MainWindow
        log_event(f"importacoes_iniciais | {round((perf_counter()-started)*1000)}ms")
        try:
            app = MainWindow()
        except ClientConfigError as exc:
            log_event("configuracao_invalida",exc)
            _show_error(f"{exc}\n\nPeça à administração técnica para revisar a configuração.")
            return 2
        app.mainloop()
        log_event("fim_executavel")
        return 0
    except Exception as exc:
        log_event("falha_inicializacao",exc)
        _show_error("Não foi possível iniciar o Gaúcha Controle. Consulte:\n" + str(log_path()))
        return 1

def self_test(destination, server_config=None):
    from pathlib import Path
    import traceback
    result = Path(destination)
    try:
        from app.client.selftest import run
        run(server_config)
        result.write_text("OK\n",encoding="utf-8")
        return 0
    except Exception:
        result.write_text(traceback.format_exc(),encoding="utf-8")
        return 1

if __name__ == "__main__":
    if len(sys.argv) in (3,4) and sys.argv[1]=="--self-test":
        raise SystemExit(self_test(*sys.argv[2:]))
    if sys.argv[1:] in (["--limpar-dados-v1"],["--limpar-dados-v2"]):
        from app.client.local_cleanup import run_dialog  # usado pelo instalador
        raise SystemExit(run_dialog(sys.argv[1][-2:]))
    raise SystemExit(main())
