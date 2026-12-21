"""Smoke test isolado do executável: nunca utiliza o banco do usuário."""
import sys
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from app.database.connection import initialize
from app.services.auth import create_account, authenticate
from app.services.cadastros import save_catalog, save_employee
from app.services.atestados import save_record
from app.services.cats import save_cat
from app.services.relatorios import report, export_excel, export_pdf
from app.services.anexos import add_attachment, attachment_data, remove_attachment
from app.services.backups import create_backup, verify_backup, restore_backup
from app.services.diagnostics import diagnose

def run():
    with TemporaryDirectory(prefix="gaucha-smoke-") as folder:
        root = Path(folder)
        path = root / "dados" / "controle.db"
        initialize(path)
        create_account(path,"operador teste","083619")
        assert authenticate(path,"operador teste","083619") == "OPERADOR TESTE"
        unit = save_catalog(path,"unidades","Unidade ficticia")
        role = save_catalog(path,"cargos","Cargo ficticio")
        employee = save_employee(path,"Pessoa ficticia","00000000191",unit,role)
        day = date(2025,1,2)
        record = save_record(path,employee,day,day,"medico","acidente_tipico")
        save_cat(path,record,"inicial","emitida","CAT-FICTICIA",day)
        data = report(path,day,day)
        assert data["dias"] == 1
        pdf = root / "teste.pdf"
        xlsx = root / "teste.xlsx"
        export_pdf(data,pdf)
        export_excel(data,xlsx)
        assert pdf.read_bytes().startswith(b"%PDF-")
        assert xlsx.read_bytes().startswith(b"PK")
        attachment = add_attachment(path,record,pdf)
        backup = root / "teste.sstbackup"
        create_backup(path,backup,"Ab12xy")
        assert verify_backup(path,backup,"Ab12xy")["attachments"] == 1
        remove_attachment(path,record,attachment)
        restore_backup(path,backup,"Ab12xy")
        assert attachment_data(path,record,attachment)[1] == pdf.read_bytes()
        info = diagnose(path)
        assert info["integrity"] and info["foreign_keys"] and info["invalid_attachments"] == 0
        # Exercise the bundled importer without accessing operational records.
        import xlrd
        from openpyxl import Workbook
        from app.services.employee_import import read_employees,preview_import,apply_import
        book=Workbook()
        book.active.append(["Cód Emp","Nome","Descrição cargo","CPF"])
        book.active.append(["999","Pessoa nova","Cargo ficticio","00000000272"])
        sheet=root/"importacao.xlsx"
        book.save(sheet)
        book.close()
        rows=read_employees(sheet)
        plan=preview_import(path,rows,"Unidade ficticia")
        assert apply_import(path,rows,plan,"Unidade ficticia")==1
        assert attachment_data(path,record,attachment)[1]==pdf.read_bytes()
        if getattr(sys, "frozen", False):
            # O pacote desktop não distribui servidor nem credenciais de teste.
            from app.client.config import ClientConfig
            from app.views.main_window import MainWindow
            window = MainWindow(config=ClientConfig())
            window.after_cancel(window._health_after_id)
            window._health_after_id = None
            window.after_idle(window.close_session)
            assert window.login_view is not None
            window.mainloop()
            assert window._closing
            return
        from app.services.full_restore_smoke import run_full_restore
        run_full_restore(root/"recuperacao_integral","Ab12xy")
        from app.services.gui_smoke import run_login_flow
        run_login_flow(root/"interface"/"dados"/"controle.db")
