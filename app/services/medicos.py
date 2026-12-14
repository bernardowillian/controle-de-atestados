"""Name-only physicians; homonyms require explicit confirmation."""
from app.database.connection import connect
from app.services.text_rules import normalize_name

class HomonymError(ValueError):
    def __init__(self,rows):
        self.rows=rows
        super().__init__("Já existe médico com esse nome.")

def list_doctors(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("SELECT * FROM medicos ORDER BY nome,id")]

def doctor_label(row):
    return f'{row["nome"]} [#{row["id"]}]'+(" (INATIVO)" if not row["ativo"] else "")

def save_doctor(path,name,active=True,doctor_id=None,*,allow_homonym=False):
    name=normalize_name(name)
    if not name or len(name)>255:
        raise ValueError("Informe o nome do médico (até 255 caracteres).")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT * FROM medicos WHERE id=?",(doctor_id,)).fetchone() if doctor_id is not None else None
        if doctor_id is not None and old is None:
            raise ValueError("Médico não encontrado.")
        matches=[dict(r) for r in db.execute("SELECT * FROM medicos") if r["id"]!=doctor_id and normalize_name(r["nome"])==name]
        if matches and not allow_homonym and (old is None or normalize_name(old["nome"])!=name):
            raise HomonymError(matches)
        if doctor_id is None:
            return db.execute("INSERT INTO medicos(nome,ativo) VALUES (?,?)",(name,int(active))).lastrowid
        db.execute("UPDATE medicos SET nome=?,ativo=? WHERE id=?",(name,int(active),doctor_id))
        return doctor_id
