"""Regression: SQL search preserves the original matching/order for normalized data."""
from app.database.connection import initialize,connect
from app.services.cid import search_cid
from app.services.text_rules import search_key

def test_sql_search_matches_reference(tmp_path):
    p=tmp_path/"dados"/"controle.db"
    initialize(p)
    entries=[("A00","EXEMPLO UM","importado"),("A00.0","EXEMPLO DOIS","importado"),
             ("B01","OUTRO EXEMPLO UM","manual"),("QD85","CONDICAO FICTICIA","manual")]
    with connect(p) as db:
        db.executemany("INSERT INTO cid_catalogo(codigo,descricao,origem) VALUES (?,?,?)",entries)
    for q in ("","a00","a000","exemplo um","condição",".","ausente"):
        normalized=search_key(q)
        code=normalized.replace(".","")
        for origin in ("","manual","importado"):
            expected=[{"codigo":c,"descricao":d,"origem":o} for c,d,o in entries
                      if (not origin or o==origin) and
                      (not normalized or c.replace(".","").startswith(code) or
                       all(t in search_key(d) for t in normalized.split()))]
            expected.sort(key=lambda r:(r["codigo"].replace(".","")!=code,
                          not r["codigo"].replace(".","").startswith(code),r["codigo"]))
            rows,total=search_cid(p,q,limit=2,origin=origin)
            assert total==len(expected) and rows==expected[:2]
