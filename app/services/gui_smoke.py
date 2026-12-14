"""Exercise real first access and returning-user login with temporary data."""
from app.services.session import actor

def run_login_flow(path):
    from tkinter import StringVar
    from app.views import main_window
    original_path,original_login = main_window.database_path,main_window.login
    original_error = main_window.messagebox.showerror
    main_window.database_path = lambda: path
    errors = []

    def unexpected_dialog(*args,**kwargs):
        raise AssertionError("Unexpected error dialog during login flow")

    def login_driver(root,db):
        def interact():
            panel = root.login_panel
            try:
                assert root.state()=="normal" and root.winfo_viewable(), "Login window not visible"
                panel.user_field.insert(0,"operador teste")
                if panel.confirmation_field is None:
                    panel.password_field.insert(0,"000000")
                    panel.submit()
                    assert panel.login_state.get()=="pending"
                    assert "incorreto" in panel.info_label.cget("text")
                    panel.password_field.delete(0,"end")
                panel.password_field.insert(0,"083619")
                if panel.confirmation_field is not None:
                    panel.confirmation_field.insert(0,"083619")
                panel.submit()
                assert panel.login_state.get()=="accepted", "Login did not complete"
            except Exception as exc:
                errors.append(exc)
                panel.cancel()
        def timeout():
            errors.append(AssertionError("Login timed out"))
            if hasattr(root,"login_panel"):
                root.login_panel.cancel()
        job = root.after(700,interact)
        watchdog = root.after(10000,timeout)
        try:
            return original_login(root,db)
        finally:
            for callback in (job,watchdog):
                try:
                    root.after_cancel(callback)
                except Exception:
                    pass

    try:
        main_window.messagebox.showerror = unexpected_dialog
        main_window.login = login_driver
        for _ in range(2):
            window = main_window.MainWindow()
            try:
                if errors:
                    raise errors[0]
                assert window.authenticated, "Authentication failed"
                settled = StringVar(master=window,value="pending")
                window.after(700,lambda: settled.set("done"))
                window.wait_variable(settled)
                assert window.state()=="normal" and window.winfo_viewable(), "Dashboard window not visible"
                assert window.content.winfo_viewable(), "Dashboard content not visible"
                assert "Visão geral" in window.buttons
            finally:
                if window.authenticated:
                    window.destroy()
                actor.set("sistema")
    finally:
        main_window.database_path,main_window.login = original_path,original_login
        main_window.messagebox.showerror = original_error
