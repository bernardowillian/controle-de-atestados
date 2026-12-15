from datetime import date
from io import BytesIO
import pytest
from PIL import Image
from app.database.connection import initialize,connect
from app.services.cadastros import save_catalog,save_employee
from app.services.atestados import save_record
from app.services.cats import save_cat,list_cats
from app.services.anexos import add_attachment_bytes,list_attachments,attachment_data,save_attachment_copy,remove_attachment
from app.services.clipboard import clipboard_png,image_to_png
from app.services.backups import create_backup,restore_backup,verify_backup
from app.services.diagnostics import diagnose
from app.services.audit import recent

@pytest.fixture
def sample(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    u=save_catalog(p,"unidades","Unidade fictícia")
    c=save_catalog(p,"cargos","Cargo fictício")
    f=save_employee(p,"Pessoa fictícia","00000000191",u,c)
    day=date(2025,1,2)
    a=save_record(p,f,day,day,"medico","acidente_tipico")
    cat=save_cat(p,a,"inicial","pendente",notes="Observação de teste")
    return p,a,cat

def test_clipboard_png(monkeypatch):
    from app.services import clipboard
    image=Image.new("RGBA",(20,30),(1,2,3,4))
    image.info["comment"]="fixture metadata"
    monkeypatch.setattr(clipboard.ImageGrab,"grabclipboard",lambda:image)
    data=clipboard_png()
    with Image.open(BytesIO(data)) as decoded:
        assert decoded.format=="PNG"
        assert decoded.size==(20,30)
        assert decoded.getpixel((0,0))==(1,2,3,4)
        assert "comment" not in decoded.info
    monkeypatch.setattr(clipboard.ImageGrab,"grabclipboard",lambda:None)
    with pytest.raises(ValueError,match="Nenhuma imagem"):
        clipboard_png()
    with pytest.raises(ValueError):
        image_to_png(["file.png"])
    monkeypatch.setattr(clipboard,"MAX_PIXELS",10)
    with pytest.raises(ValueError,match="muito grande"):
        image_to_png(image)

def test_cat_notes_and_attachments(sample,tmp_path):
    p,a,cat=sample
    assert list_cats(p)[0]["observacoes"]=="OBSERVACAO DE TESTE"
    save_cat(p,a,"inicial","pendente",cat_id=cat)
    assert list_cats(p)[0]["observacoes"]=="OBSERVACAO DE TESTE"
    data=image_to_png(Image.new("RGB",(30,30),"white"))
    at_key=add_attachment_bytes(p,a,"atestado.png",data)
    cat_key=add_attachment_bytes(p,cat,"cat.png",data,owner="cat")
    assert list_attachments(p,a)[0]["nome_original"]=="atestado.png"
    assert list_attachments(p,cat,owner="cat")[0]["nome_original"]=="cat.png"
    with pytest.raises(ValueError):
        add_attachment_bytes(p,cat,"duplicate.png",data,owner="cat")
    with pytest.raises(ValueError):
        add_attachment_bytes(p,999,"missing.png",data,owner="cat")
    with pytest.raises(ValueError):
        add_attachment_bytes(p,cat,"bad.png",data,owner="unknown")
    out=tmp_path/"copia.png"
    save_attachment_copy(p,cat,cat_key,out,owner="cat")
    assert out.read_bytes()==data
    assert diagnose(p)["attachments"]==2
    dest=tmp_path/"copia.sstbackup"
    create_backup(p,dest,"Ab12xy")
    assert verify_backup(p,dest,"Ab12xy")=={"version":8,"attachments":2}
    remove_attachment(p,cat,cat_key,owner="cat")
    assert attachment_data(p,a,at_key)[1]==data
    save_cat(p,a,"inicial","pendente",cat_id=cat,notes="")
    assert list_cats(p)[0]["observacoes"] is None
    restore_backup(p,dest,"Ab12xy")
    assert list_cats(p)[0]["observacoes"]=="OBSERVACAO DE TESTE"
    assert attachment_data(p,cat,cat_key,owner="cat")[1]==data
    assert any(r["entidade"]=="cat_anexos" and r["acao"]=="anexo_copia" for r in recent(p))

def test_shared_attachment_limit(sample,monkeypatch):
    from app.services import anexos
    p,a,cat=sample
    data=image_to_png(Image.new("RGB",(10,10)))
    add_attachment_bytes(p,a,"a.png",data)
    monkeypatch.setattr(anexos,"MAX_TOTAL",len(data)*2-1)
    with pytest.raises(ValueError,match="Limite"):
        add_attachment_bytes(p,cat,"b.png",data,owner="cat")

def test_migrate_v6_backup(sample,tmp_path):
    p,a,cat=sample
    with connect(p) as db:
        for table in ("unidades","cargos","medicos"):
            db.execute(f"ALTER TABLE {table} DROP COLUMN excluido")
        db.execute("DROP TABLE cat_anexos")
        db.execute("ALTER TABLE cats DROP COLUMN observacoes")
        db.execute("PRAGMA user_version=6")
    dest=tmp_path/"legado.sstbackup"
    create_backup(p,dest)
    initialize(p)
    restore_backup(p,dest)
    assert list_cats(p)[0]["id"]==cat
    assert list_cats(p)[0]["observacoes"] is None
    assert list_attachments(p,cat,owner="cat")==[]
