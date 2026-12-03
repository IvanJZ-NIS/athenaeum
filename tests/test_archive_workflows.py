import io
import re

from mysql.connector import IntegrityError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
import pytest

from app.database import get_db
from test_mysql_workflows import app, csrf, login, register, rows, submit


def pdf_bytes(with_text=True):
    writer = PdfWriter()
    page = writer.add_blank_page(width=640, height=480)
    if with_text:
        name = NameObject
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 72 360 Td (Virtue develops through practice. Repetition builds habits.) Tj ET")
        fonts = DictionaryObject({name("/F1"): DictionaryObject({
            name("/Type"): name("/Font"), name("/Subtype"): name("/Type1"),
            name("/BaseFont"): name("/Helvetica"),
        })})
        page[name("/Resources")] = DictionaryObject({name("/Font"): fonts})
        page[name("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def folder(client, name, *, subject_id=""):
    response = submit(client, "/archives/create", {
        "name": name, "color": "#5E2819", "description": "Private learner folder", "subject_id": subject_id,
    })
    assert response.status_code == 302
    return response.location


def test_folders_and_folios(app):
    owner, other = app.test_client(), app.test_client()
    assert login(owner, register(owner)).status_code == 302
    assert login(other, register(other)).status_code == 302
    assert b"Create an archive to start" in owner.get("/archives/").data
    assert b"No completed study recorded" in owner.get("/dashboard").data
    assert owner.post("/archives/create", data={"name": "Missing token"}).status_code == 400
    first, second, foreign = folder(owner, "Grecian Ethics"), folder(owner, "Reference"), folder(other, "Private")
    assert other.get(first).status_code == 404
    assert b"Grecian Ethics" in owner.get("/archives/?q=Grecian").data
    assert b"Reference" not in owner.get("/archives/?q=Grecian").data
    assert b"Private learner folder" in owner.get(first).data
    assert submit(owner, first + "/edit", {
        "name": "Moral Philosophy", "description": "Saved description", "custom_color": "#FFFFFF",
    }).status_code == 302
    assert b"--folder-color: #FFFFFF" in owner.get(first).data
    assert b"Saved description" in owner.get(first).data
    note = submit(owner, "/notes/create?archive_id=" + first.rsplit("/", 1)[1],
                  {"title": "On character", "content": "<b>Practice</b> forms character."})
    assert note.status_code == 302
    detail = note.location
    assert other.get(detail).status_code == 404
    assert b"&lt;b&gt;Practice&lt;/b&gt;" in owner.get(detail).data
    assert b"On character" in owner.get(first + "/notes?q=Practice").data
    assert submit(owner, detail + "/pin", form=first + "/notes").status_code == 302
    assert b"Pinned" in owner.get(first + "/notes").data
    assert submit(owner, detail + "/edit", {"archive_id": foreign.rsplit("/", 1)[1],
                        "title": "Forbidden", "content": "An update"}).status_code == 400
    assert submit(owner, detail + "/edit", {"archive_id": second.rsplit("/", 1)[1],
                        "title": "Moved folio", "content": "An update"}).status_code == 302
    assert b"Moved folio" in owner.get(second + "/notes").data
    assert b"Moved folio" not in owner.get(first + "/notes").data
    with owner.session_transaction() as session:
        user_id = session["user_id"]
    with app.app_context(), get_db().cursor() as cursor:
        with pytest.raises(IntegrityError):
            cursor.execute("UPDATE notes SET archive_id=%s WHERE user_id=%s AND note_id=%s",
                           (foreign.rsplit("/", 1)[1], user_id, detail.rsplit("/", 1)[1]))
        get_db().rollback()
    assert submit(owner, second + "/archive", form=second).status_code == 302
    assert b"Reference" not in owner.get("/archives/").data
    assert b"Reference" in owner.get("/archives/?view=archived").data
    assert b"0 folios" in owner.get("/archives/").data
    assert owner.get(detail + "/edit").status_code == 409
    assert submit(owner, second + "/restore", form=second).status_code == 302
    assert b"1 folios" in owner.get("/archives/").data
    assert submit(owner, detail + "/delete", form=detail).status_code == 302
    assert owner.get(detail).status_code == 404


def test_documents_and_approved_summaries(app, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", tmp_path)
    owner, other = app.test_client(), app.test_client()
    assert login(owner, register(owner)).status_code == 302
    assert login(other, register(other)).status_code == 302
    first, second, foreign = folder(owner, "PDF Studies"), folder(owner, "PDF Reading"), folder(other, "Others")
    upload = "/materials/upload?archive_id=" + first.rsplit("/", 1)[1]

    def add_pdf(data, title):
        return submit(owner, upload, {"title": title, "description": "Reference edition",
                                     "document": (io.BytesIO(data), "lesson.pdf")})

    assert add_pdf(b"%PDF-not a real document", "Invalid").status_code == 400
    assert list(tmp_path.iterdir()) == []
    source = pdf_bytes()
    response = add_pdf(source, "Virtue and practice")
    assert response.status_code == 302
    path = response.location
    assert b"Virtue develops through practice" in owner.get(path).data
    downloaded = owner.get(path + "/download")
    with downloaded:
        assert downloaded.data == source and "attachment" in downloaded.headers["Content-Disposition"]
    assert other.get(path).status_code == 404
    assert other.get(path + "/download").status_code == 404
    assert app.test_client().get(path + "/download").location == "/auth/login"
    stored_file, = tmp_path.iterdir()
    assert owner.get("/static/" + stored_file.name).status_code == 404

    summary = path + "/summary"
    preview = submit(owner, summary + "/preview", form=summary)
    assert preview.status_code == 200
    assert b"Virtue develops through practice" in preview.data
    assert b"Source pages: 1" in preview.data
    assert not rows(app, "SELECT summary_id FROM document_summaries WHERE material_id=%s", (path.rsplit("/", 1)[1],))
    token = re.search(rb'name="draft_token" value="([^"]+)"', preview.data)[1].decode()
    assert submit(owner, summary, {"title": "Approved extract", "overview": "Learner-checked overview",
                                   "draft_token": token}).status_code == 302
    assert b"Local extractive, learner-approved" in owner.get(summary).data
    assert submit(owner, summary, {"title": "Edited summary", "overview": "Edited overview"}).status_code == 302
    assert owner.get(first + "/summaries").location == first + "/documents"
    assert b"Edited summary" in owner.get(first + "/documents").data
    assert other.get(summary).status_code == 404

    assert submit(owner, path + "/edit", {"archive_id": foreign.rsplit("/", 1)[1],
                 "title": "Forbidden"}).status_code == 400
    assert submit(owner, path + "/edit", {"archive_id": second.rsplit("/", 1)[1],
                 "title": "Moved PDF", "description": "New description"}).status_code == 302
    assert b"Moved PDF" in owner.get(second + "/documents").data
    assert b"Edited summary" in owner.get(second + "/documents").data
    assert list(tmp_path.iterdir()) == [stored_file]
    assert b"1 summaries" in owner.get("/archives/").data

    blank = add_pdf(pdf_bytes(False), "Scanned example").location
    assert b"no extractable text" in owner.get(blank).data
    assert submit(owner, blank + "/summary/preview", form=blank + "/summary").status_code == 400
    assert owner.post(path + "/delete").status_code == 400
    assert submit(owner, summary + "/delete", form=summary).status_code == 302
    assert b"Edited summary" not in owner.get(second + "/documents").data
    assert submit(owner, path + "/delete", form=second + "/documents").status_code == 302
    assert owner.get(path + "/download").status_code == 404
    assert not stored_file.exists()
