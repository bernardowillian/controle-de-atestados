"""ZIP sintético no formato DATASUS: somente códigos e descrições fictícios."""
import base64
import io
import zipfile

LETTERS = "ABCDEFGHIJK"  # 11 letras x 1000 subcategorias passam do mínimo de 10.000 códigos


def cid_zip(overrides=None, extra_lines=(), *, encoding="latin-1", names=None) -> bytes:
    """`overrides` troca ou acrescenta descrições por código sem ponto (ex.: "A000")."""
    rows = {f"{letter}{number:03d}": f"Condição fictícia {letter}{number:03d} não clínica"
            for letter in LETTERS for number in range(1000)}
    rows.update(overrides or {})
    names = names or ("CID-10-CATEGORIAS.CSV", "CID-10-SUBCATEGORIAS.CSV")
    categories = "CAT;DESCRICAO\nA00;Categoria fictícia de exemplo\n"
    subcategories = "\n".join(["SUBCAT;DESCRICAO", *(f"{k};{v}" for k, v in rows.items()),
                               *extra_lines]) + "\n"
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(names[0], categories.encode(encoding))
        archive.writestr(names[1], subcategories.encode(encoding))
    return target.getvalue()


def cid_request(data: bytes, **changes) -> dict:
    body = {"arquivo": "CID10CSV.zip", "conteudo": base64.b64encode(data).decode("ascii"),
            "fonte": "Fonte fictícia", "versao": "teste-1"}
    body.update(changes)
    return body
