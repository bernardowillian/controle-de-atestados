"""Smoke test isolado do executável: nunca utiliza o banco do usuário."""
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
        assert authenticate(path,"operador teste","083619") == "operador teste"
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
        # Load the actual GUI toolkit and theme assets in the frozen runtime.
        import customtkinter as ctk
        from app.theme import COLORS
        ctk.set_appearance_mode("light")
        window = ctk.CTk(fg_color=COLORS["background"])
        try:
            window.withdraw()
            ctk.CTkButton(window,text="Teste fictício").pack()
            window.update_idletasks()
        finally:
            window.destroy()
