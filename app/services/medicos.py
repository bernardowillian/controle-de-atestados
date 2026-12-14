"""Cadastro local de médicos; CRM identificado por UF e número."""
import re
from app.database.connection import connect
from app.services.text_rules import normalize_name

UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()

def list_doctors(path):
    with connect(path) as db:
        return [dict(r) for r in db.execute("SELECT * FROM medicos ORDER BY nome,uf,crm")]

def doctor_label(row):
    return f'{row["nome"]} | CRM-{row["uf"]} {row["crm"]}'+(" (INATIVO)" if not row["ativo"] else "")

def save_doctor(path,name,crm,uf,specialty="",active=True,doctor_id=None):
    name=normalize_name(name)
    crm=crm.strip()
    uf=normalize_name(uf)
    specialty=normalize_name(specialty) or None
    if not name:
        raise ValueError("Informe o nome do médico.")
    if not re.fullmatch(r"[0-9]{1,12}",crm) or int(crm)==0:
        raise ValueError("Informe o número do CRM, somente dígitos.")
    crm=str(int(crm))
    if uf not in UFS:
        raise ValueError("Selecione a UF do CRM.")
    with connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        duplicate=db.execute("SELECT id FROM medicos WHERE uf=? AND crm=?",(uf,crm)).fetchone()
        if duplicate and duplicate["id"]!=doctor_id:
            raise ValueError("Este CRM já está cadastrado para a UF selecionada.")
        values=(name,crm,uf,specialty,int(active))
        if doctor_id is None:
            return db.execute("INSERT INTO medicos(nome,crm,uf,especialidade,ativo) VALUES (?,?,?,?,?)",values).lastrowid
        if db.execute("UPDATE medicos SET nome=?,crm=?,uf=?,especialidade=?,ativo=? WHERE id=?",(*values,doctor_id)).rowcount!=1:
            raise ValueError("Médico não encontrado.")
        return doctor_id
