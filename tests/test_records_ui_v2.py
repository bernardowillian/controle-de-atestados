"""Entrega 3 na interface: cliques reais, API real por HTTPS e dois clientes."""
import threading

import pytest

ctk = pytest.importorskip("customtkinter")

from app.client.errors import ServerTimeoutError, TransferCancelled
from app.database.connection import connect
from app.views import attachments_v2, main_window
from app.views.cid_picker_v2 import CidPicker
from app.views.doctor_dialog_v2 import DoctorDialog
import catalog_support  # noqa: F401  (inclui scripts/ no caminho)
from dialog_support import install
from test_catalog_ui_v2 import _idle, _open, _person, _query, _seed, _type, other, quiet_dialogs, window  # noqa: F401
from test_client_ui_v2 import _login, _pump, cert_set, pytestmark, ui_backend  # noqa: F401

PDF = b"%PDF-1.4\nficticio\n%%EOF\n"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
       b"\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef"
       b"\x00\x00\x00\x00IEND\xaeB`\x82")


def _people(other, total=1):
    unit, role = _seed(other)
    return [_person(other, unit, role, n) for n in range(1, total + 1)]


def _atestado(other, person, key="a1", **changes):
    data = {"funcionario_id": person, "inicio": "2026-09-01", "termino": "2026-09-03",
            "tipo": "medico", "motivo": "doenca_comum", "afastamento": True, "minutos": None,
            "observacoes": "do outro", "cids": [], "medico_id": None}
    data.update(changes)
    return other.create_document("atestados", data, idempotency_key=key)["id"]


def _count(ui_backend, table="atestados"):
    return _query(ui_backend, f"SELECT count(*) FROM {table}")[0][0]


def _pick(view, index=0):
    """Abre o seletor pelo botão, escolhe a linha e confirma."""
    button = getattr(view, "employee_button", None) or view.target_button
    button.invoke()
    selector = view.selector
    selector.table.selection_set(selector.table.get_children()[index])
    selector.update()
    selector.confirm_button.invoke()
    assert not selector.winfo_exists()


def _select(window, view, record_id):
    view.table.selection_set(str(record_id))
    view.update()
    view.edit_button.invoke()
    _pump(window, lambda: not view.fetching and view.selected == record_id, description="detalhe")


def _notes(view, text):
    view.notes.delete("1.0", "end")
    view.notes.insert("1.0", text)
    view.sync_save()


def _new(window, view):
    view.new_record_button.invoke()
    _pump(window, lambda: view.editor.winfo_viewable(), description="formulário")


def _state(button):
    return str(button.cget("state"))


def test_create_edit_and_repeated_clicks(window, ui_backend, other, quiet_dialogs):
    _people(other)
    view = _open(window, "Atestados")
    _new(window, view)
    assert _state(view.save_button) == "disabled" and _state(view.delete_button) == "disabled"
    _pick(view)
    _type(view.start, "01/09/2026")
    _type(view.value, "3")
    view._changed()
    assert "03/09/2026" in view.calculation.cget("text")
    assert _state(view.save_button) == "normal"
    view.save_button.invoke()
    view.save_button.invoke()  # botão já desabilitado
    _idle(window, view)
    _pump(window, lambda: "Cadastro salvo com sucesso!" in quiet_dialogs.titles())
    assert _count(ui_backend) == 1 and view.version == 1
    assert _state(view.save_button) == "disabled"  # nada a salvar
    for number, text in enumerate(("primeira", "segunda"), start=2):  # salvamentos seguidos
        _notes(view, text)
        view.save_button.invoke()
        _idle(window, view)
        _pump(window, lambda: view.version == number)
    assert _query(ui_backend, "SELECT observacoes,versao FROM atestados") == [("SEGUNDA", 3)]
    assert view.rows[0]["versao"] == 3


def test_conflict_between_two_users_keeps_typed_input(window, ui_backend, other, quiet_dialogs):
    person, = _people(other)
    record = _atestado(other, person)
    view = _open(window, "Atestados")
    _select(window, view, record)
    assert view.notes.get("1.0", "end-1c") == "DO OUTRO"
    _notes(view, "texto do segundo usuario")
    data = other.document("atestados", record)
    other.update_document("atestados", record, {
        "funcionario_id": person, "inicio": data["inicio"], "termino": data["termino"],
        "tipo": "medico", "motivo": "doenca_comum", "afastamento": True, "minutos": None,
        "observacoes": "do primeiro", "cids": [], "medico_id": None, "versao": 1},
        idempotency_key="primeiro")
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: "Conflito de edição" in quiet_dialogs.titles())
    assert view.notes.get("1.0", "end-1c") == "texto do segundo usuario"
    assert "Outra pessoa alterou" in view.form_status.cget("text")
    assert _query(ui_backend, "SELECT observacoes FROM atestados") == [("DO PRIMEIRO",)]
    view.reload_button.invoke()
    _pump(window, lambda: not view.fetching and view.version == 2)
    assert view.notes.get("1.0", "end-1c") == "DO PRIMEIRO"


def test_overlap_asks_and_lost_response_does_not_duplicate(window, ui_backend, other,
                                                           quiet_dialogs, monkeypatch):
    person, = _people(other)
    _atestado(other, person)
    view = _open(window, "Atestados")
    _new(window, view)
    _pick(view)
    _type(view.start, "02/09/2026")
    view._changed()
    quiet_dialogs.answers["Período sobreposto"] = None
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: "Período sobreposto" in quiet_dialogs.titles())
    assert _count(ui_backend) == 1

    real, keys = window.api.create_document, []

    def lost(*args, **kwargs):
        result = real(*args, **kwargs)
        keys.append(kwargs["idempotency_key"])
        if len(keys) == 1:
            raise ServerTimeoutError("Resposta perdida")
        return result

    monkeypatch.setattr(window.api, "create_document", lost)
    quiet_dialogs.answers["Período sobreposto"] = True
    view.save_button.invoke()
    _pump(window, lambda: keys and not view.busy and view.unknown, description="sem resposta")
    assert _count(ui_backend) == 2 and view.start.get() == "02/09/2026"
    quiet_dialogs.answers.pop("Período sobreposto")
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: view.selected is not None and not view.unknown)
    assert _count(ui_backend) == 2 and keys[0] == keys[-1]


def test_delete_and_cat_flow(window, ui_backend, other, quiet_dialogs):
    person, = _people(other)
    record = _atestado(other, person)
    cats = _open(window, "Controle de CAT")
    _new(window, cats)
    assert cats.delete_button is None and _state(cats.save_button) == "disabled"
    _pick(cats)
    cats.save_button.invoke()
    _idle(window, cats)
    _pump(window, lambda: len(cats.rows) == 1 and cats.selected is not None)
    assert str(cats.number.cget("state")) == "disabled"
    cats.state_field.set("Emitida")
    cats._status_changed()
    assert _state(cats.save_button) == "disabled"
    _type(cats.number, "CAT-1")
    _type(cats.issued, "02/09/2026")
    cats.sync_save()
    cats.save_button.invoke()
    _idle(window, cats)
    _pump(window, lambda: cats.version == 2)
    assert _query(ui_backend, "SELECT status,numero FROM cats") == [("emitida", "CAT-1")]
    cats.editor.hide()

    view = _open(window, "Atestados")
    _select(window, view, record)
    view.delete_button.invoke()
    _idle(window, view)
    assert _count(ui_backend) == 1 and "CAT" in view.form_status.cget("text")
    view.editor.hide()
    with connect(ui_backend.settings.database_path) as db:
        db.execute("DELETE FROM cats")
        db.commit()
    _select(window, view, record)
    view.delete_button.invoke()
    _pump(window, lambda: _count(ui_backend) == 0 and not view.busy and not view.rows)


def _row(panel, name):
    tree = panel.table.tree
    index = [str(c) for c in tree["columns"]].index("arquivo")
    return next(k for k in tree.get_children() if tree.item(k, "values")[index] == name)


def _highlight(panel, name):
    panel.table.tree.selection_set(_row(panel, name))
    panel.update()


def _find_button(widget, text):
    for child in widget.winfo_children():
        try:
            if child.cget("text") == text:
                return child
        except Exception:
            pass
        found = _find_button(child, text)
        if found is not None:
            return found
    return None


def test_integrated_attachments_save_view_download_retry_remove(window, ui_backend, other,
                                                               quiet_dialogs, monkeypatch,
                                                               tmp_path):
    person, = _people(other)
    record = _atestado(other, person)
    view = _open(window, "Atestados")
    _select(window, view, record)
    panel = view.panel
    (tmp_path / "laudo.pdf").write_bytes(PDF)
    (tmp_path / "foto.png").write_bytes(PNG)
    (tmp_path / "falso.pdf").write_bytes(PNG)

    real, calls = window.api.upload_attachment, []

    def lost(*args, **kwargs):
        calls.append(kwargs["idempotency_key"])
        result = real(*args, **kwargs)
        if len(calls) == 1:
            raise ServerTimeoutError("Resposta perdida")
        return result

    monkeypatch.setattr(window.api, "upload_attachment", lost)
    assert _state(view.save_button) == "disabled"
    panel.add_files([tmp_path / "laudo.pdf", tmp_path / "falso.pdf"])
    assert "conteúdo não corresponde" in panel.message.cget("text")
    assert _count(ui_backend, "anexos") == 0  # nada sai antes do Salvar
    assert _state(view.save_button) == "normal" and view.has_unsaved()
    view.save_button.invoke()  # somente anexos mudaram
    _idle(window, view)
    _pump(window, lambda: "Salvamento parcial" in quiet_dialogs.titles(), description="parcial")
    assert panel.pending[0]["state"] == "Resultado desconhecido"
    assert "Alterações salvas com sucesso!" not in quiet_dialogs.titles()
    assert _query(ui_backend, "SELECT versao FROM atestados") == [(1,)]  # registro intocado
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: not panel.pending and len(panel.items) == 1)
    assert calls[0] == calls[1] and _count(ui_backend, "anexos") == 1
    panel.add_files([tmp_path / "foto.png"])
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: len(panel.items) == 2 and not panel.pending)

    opened = []
    monkeypatch.setattr(attachments_v2, "open_copy",
                        lambda name, data, environment: opened.append((name, data)))
    _highlight(panel, "foto.png")
    panel.buttons["view"].invoke()
    _pump(window, lambda: getattr(panel, "viewer", None) is not None, description="imagem")
    assert not opened  # a imagem continua no visualizador interno
    _find_button(panel.viewer, "Abrir no aplicativo").invoke()
    _pump(window, lambda: "Aberto no aplicativo" in panel.message.cget("text"))
    panel.viewer.destroy()
    _highlight(panel, "laudo.pdf")
    panel.buttons["view"].invoke()
    _pump(window, lambda: len(opened) == 2 and not panel.downloading, description="pdf externo")
    assert opened == [("foto.png", PNG), ("laudo.pdf", PDF)]
    pdf = next(a for a in panel.items if a["nome_original"] == "laudo.pdf")
    destination = tmp_path / "copia.pdf"
    panel.save_attachment("saved", pdf, destination)
    _pump(window, lambda: destination.exists() and not panel.downloading)
    assert destination.read_bytes() == PDF
    _highlight(panel, "laudo.pdf")
    panel.buttons["remove"].invoke()
    assert panel.removed == {pdf["id"]} and _count(ui_backend, "anexos") == 2
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: len(panel.items) == 1 and not panel.removed)
    assert _count(ui_backend, "anexos") == 1


def _expire(ui_backend, window):
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE sessoes SET expira_absoluta_em=1 WHERE revogada_em IS NULL")
        db.commit()


def _relogin(window, username="operadora teste", pin="083619"):
    panel = window.login_view
    panel.user_field.delete(0, "end")
    panel.user_field.insert(0, username)
    panel.password_field.insert(0, pin)
    panel.submit()
    _pump(window, lambda: window.authenticated, description="novo login")


def _draft_then_expire(window, ui_backend, other):
    person, = _people(other)
    record = _atestado(other, person)
    view = _open(window, "Atestados")
    _select(window, view, record)
    _notes(view, "rascunho sigiloso")
    _expire(ui_backend, window)
    view.save_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None,
          description="sessão expirada")
    assert "recuperar os rascunhos" in window.login_view.info_label.cget("text")
    assert _query(ui_backend, "SELECT observacoes FROM atestados") == [("DO OUTRO",)]
    return record


def test_reauthentication_restores_draft_for_the_same_user(window, ui_backend, other,
                                                           quiet_dialogs):
    record = _draft_then_expire(window, ui_backend, other)
    _relogin(window)
    _pump(window, lambda: "Rascunhos recuperados" in quiet_dialogs.titles())
    view = window.catalog_views["Atestados"]
    _idle(window, view)
    assert _query(ui_backend, "SELECT versao FROM atestados") == [(1,)]  # nada reenviado
    view.resume_button.invoke()
    _pump(window, lambda: view.selected == record and view.editor.winfo_viewable())
    assert view.notes.get("1.0", "end-1c") == "rascunho sigiloso"
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: view.version == 2)
    assert _query(ui_backend, "SELECT observacoes FROM atestados") == [("RASCUNHO SIGILOSO",)]


def test_another_user_never_receives_the_draft(window, ui_backend, other, quiet_dialogs):
    other.create_user("Outra Pessoa", "outra", "741852", "083619")
    with connect(ui_backend.settings.database_path) as db:
        db.execute("UPDATE usuarios SET trocar_pin=0")
        db.commit()
    _draft_then_expire(window, ui_backend, other)
    _relogin(window, "outra", "741852")
    assert window._retained is None and "Rascunhos recuperados" not in quiet_dialogs.titles()
    view = _open(window, "Atestados")
    assert not view.drafts and _state(view.resume_button) == "disabled"


def test_explicit_logout_discards_drafts(window, ui_backend, other, quiet_dialogs):
    _people(other)
    view = _open(window, "Atestados")
    _new(window, view)
    _type(view.start, "05/09/2026")
    view.editor.hide()
    window.logout_button.invoke()
    _pump(window, lambda: not window.authenticated and window.login_view is not None)
    assert window._retained is None
    _relogin(window)
    view = _open(window, "Atestados")
    assert not view.drafts and _state(view.resume_button) == "disabled"


def test_cancelled_upload_stores_nothing(ui_backend, other):
    person, = _people(other)
    record = _atestado(other, person)
    cancel = threading.Event()

    def progress(done, total):
        cancel.set()  # cancela depois do primeiro bloco

    data = b"%PDF-" + b"0" * 1_000_000
    with pytest.raises(TransferCancelled):
        other.upload_attachment("atestados", record, "grande.pdf", data, idempotency_key="x",
                                progress=progress, cancel=cancel)
    assert other.list_attachments("atestados", record) == []
    # O mesmo arquivo pode ser enviado em seguida e volta íntegro.
    attachment = other.upload_attachment("atestados", record, "grande.pdf", data,
                                         idempotency_key="y")
    assert other.download_attachment("atestados", record, attachment) == data


def test_closing_application_during_upload_is_safe(window, ui_backend, other, monkeypatch):
    person, = _people(other)
    record = _atestado(other, person)
    view = _open(window, "Atestados")
    _select(window, view, record)
    real, release = window.api.upload_attachment, threading.Event()

    def slow(*args, **kwargs):
        release.wait(5)
        return real(*args, **kwargs)

    monkeypatch.setattr(window.api, "upload_attachment", slow)
    view.panel.enqueue("laudo.pdf", PDF)
    view.save_button.invoke()
    assert view.busy and view.has_unsaved()
    window.destroy()
    release.set()


def test_cid_picker_quick_doctor_paste_and_single_save(window, ui_backend, other,
                                                           quiet_dialogs, monkeypatch):
    _people(other)
    other.add_manual_cid("QD85", "Exemplo ficticio um", idempotency_key="cid-um")
    other.add_manual_cid("QD86", "Exemplo ficticio dois", idempotency_key="cid-dois")
    view = _open(window, "Atestados")
    _new(window, view)
    _pick(view)

    view.cid_button.invoke()
    picker = next(w for w in view.winfo_children() if isinstance(w, CidPicker))
    _pump(window, lambda: len(picker.table.tree.get_children()) == 2, description="dicionário")
    picker.toggle("QD85")
    picker.toggle("QD86")
    picker.toggle("QD85")  # desmarca
    picker.confirm()
    assert [c["codigo"] for c in view.cids] == ["QD86"] and "QD86" in view.cid_text.cget("text")

    view.doctor_button.invoke()
    modal = next(w for w in view.winfo_children() if isinstance(w, DoctorDialog))
    assert _state(modal.save_button) == "disabled"
    _type(modal.name, "Medico da tela")
    modal.sync_save()
    modal.save_button.invoke()
    modal.save_button.invoke()
    _pump(window, lambda: not modal.winfo_exists() and view.doctor_id is not None and
          not view.loading, description="médico selecionado")
    assert "MEDICO DA TELA" in view.doctor.get() and view.employee_id is not None
    assert _count(ui_backend, "medicos") == 1

    monkeypatch.setattr("app.services.clipboard.clipboard_png", lambda: PNG)
    view.panel.buttons["paste"].invoke()
    assert len(view.panel.pending) == 1 and _count(ui_backend) == 0
    view.save_button.invoke()
    _idle(window, view)
    _pump(window, lambda: len(view.panel.items) == 1 and not view.panel.pending,
          description="imagem colada")
    assert view.panel.items[0]["nome_original"].startswith("IMAGEM-")
    assert _query(ui_backend, "SELECT codigo FROM atestado_cids") == [("QD86",)]
    assert _count(ui_backend) == 1
