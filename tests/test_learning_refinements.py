from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from test_active_recall_workflows import accounts, create_collection, signed_submission
from test_archive_workflows import folder
from test_mysql_workflows import app, csrf, rows, submit


DIALOG = {"X-Athenaeum-Dialog": "1"}
WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
DRAW = "http://schemas.openxmlformats.org/drawingml/2006/main"
PRES = "http://schemas.openxmlformats.org/presentationml/2006/main"
OD_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"


def office_bytes(kind, *, unsafe=False):
    stream = BytesIO()
    part = "word/document.xml" if kind == "docx" else "ppt/presentation.xml"
    content_type = "wordprocessingml.document" if kind == "docx" else "presentationml.presentation"
    with ZipFile(stream, "w") as archive:
        archive.writestr("[Content_Types].xml", f'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.{content_type}.main+xml"/></Types>')
        if kind == "docx":
            archive.writestr(part, f'<w:document xmlns:w="{WORD}"><w:body><w:p><w:r><w:t>Word paragraph</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Table value</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>')
        else:
            archive.writestr(part, f'<p:presentation xmlns:p="{PRES}" xmlns:r="{OD_REL}"><p:sldIdLst><p:sldId r:id="rId1"/></p:sldIdLst></p:presentation>')
            archive.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships xmlns="{PACKAGE}"><Relationship Id="rId1" Type="{OD_REL}/slide" Target="slides/slide1.xml"/></Relationships>')
            archive.writestr("ppt/slides/slide1.xml", f'<p:sld xmlns:p="{PRES}" xmlns:a="{DRAW}"><a:p><a:r><a:t>Slides contain content.</a:t></a:r></a:p></p:sld>')
            archive.writestr("ppt/slides/_rels/slide1.xml.rels", f'<Relationships xmlns="{PACKAGE}"><Relationship Id="rId1" Type="{OD_REL}/notesSlide" Target="../notesSlides/notesSlide1.xml"/></Relationships>')
            archive.writestr("ppt/notesSlides/notesSlide1.xml", f'<p:notes xmlns:p="{PRES}" xmlns:a="{DRAW}"><p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><a:p><a:r><a:t>Speaker context</a:t></a:r></a:p></p:sp></p:notes>')
        if unsafe:
            archive.writestr("../outside.txt", "Invalid archive path")
    return stream.getvalue()


def test_document_formats_privacy_and_inline_summary(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", tmp_path)
    owner, stranger = accounts(app)
    archive = folder(owner, "Document format examples")
    page = "/materials/upload?archive_id=" + archive.rsplit("/", 1)[1]
    for name, content, expected in (
        ("outline.md", b"# Course overview\nRetrieval practice improves memory across repeated study sessions.\n\n- First bullet\n- Second bullet\n\n<b>Plain HTML</b>", b"&lt;b&gt;Plain HTML&lt;/b&gt;"),
        ("notes.docx", office_bytes("docx"), b"Table value"),
        ("lesson.pptx", office_bytes("pptx"), b"Speaker context"),
    ):
        uploaded = submit(owner, page, {"title": name, "document": (BytesIO(content), name)})
        assert uploaded.status_code == 302
        url = uploaded.location
        preview = owner.get(url, headers=DIALOG)
        assert preview.status_code == 200 and expected in preview.data and b"data-entry-wide" in preview.data
        if name.endswith(".md"):
            assert b"<li>First bullet</li>" in preview.data
            route = f"/study-generation/{archive.rsplit('/', 1)[1]}/flashcards?source=document:0"
            draft = owner.post(route, headers=DIALOG, data={
                "csrf_token": csrf(owner, route), "action": "preview",
                "source": f"document:{url.rsplit('/', 1)[1]}", "count": 1,
            })
            assert draft.status_code == 200 and b"Which term completes this statement" in draft.data
        assert stranger.get(url, headers=DIALOG).status_code == 404
        assert owner.get(url + "/inline").status_code == 404
        with owner.get(url + "/download") as download:
            assert download.data == content and "attachment" in download.headers["Content-Disposition"]
        summary = url + "/summary"
        assert submit(owner, summary, {"title": "Approved " + name, "overview": "Reviewed text."}).status_code == 302
        assert ("Approved " + name).encode() in owner.get(archive + "/documents").data
    for name, content in (("bad.docm", b"abc"), ("bad.docx", office_bytes("docx", unsafe=True)),
                          ("bad.pptx", b"invalid structure"), ("bad.md", b"\x00not text")):
        assert submit(owner, page, {"title": name, "document": (BytesIO(content), name)}).status_code == 400
    assert len(list(tmp_path.iterdir())) == 3


def test_practice_combines_decks_and_enrollment_changes_only_chosen_card(app):
    owner, stranger = accounts(app)
    archive = folder(owner, "Practice " + uuid4().hex[:8])
    deck_ids = []
    for name in ("Terms", "Examples"):
        deck = create_collection(owner, archive)
        submit(owner, deck + "/edit", {"name": name})
        deck_ids.append(int(deck.rsplit("/", 1)[1]))
        assert submit(owner, deck + "/cards/create", {"question": name + " prompt", "answer": "Recall answer"}).status_code == 302
    first, second = rows(app, "SELECT * FROM flashcards WHERE deck_id IN (%s,%s) ORDER BY card_id", deck_ids)
    path = submit(owner, "/dialectics/review/start",
                  {"mode":"practice","deck_ids":deck_ids + deck_ids[:1],"shuffle":"yes"},
                  form="/dialectics/review/setup").location
    page = owner.get(path)
    assert b"Card 1 of 2" in page.data
    assert owner.get(path).data == page.data
    assert stranger.get(path).status_code == 400
    assert b"Card 2 of 2" in owner.get(path + "&position=1").data
    assert rows(app, "SELECT * FROM flashcards WHERE deck_id IN (%s,%s) ORDER BY card_id", deck_ids) == [first, second]
    assert not rows(app, "SELECT review_id FROM flashcard_review_logs WHERE card_id IN (%s,%s)",
                    (first["card_id"], second["card_id"]))
    complete = path + "&position=2"
    assert b"Choose cards to add to spaced repetition" in owner.get(complete).data
    assert submit(owner, complete, {"card_ids": first["card_id"]}).status_code == 302
    after = rows(app, "SELECT * FROM flashcards WHERE deck_id IN (%s,%s) ORDER BY card_id", deck_ids)
    assert after == [first | {"is_scheduled": 1}, second]
    assert not second["is_scheduled"]


def test_quiz_modal_order_and_scoring_use_private_snapshots(app):
    owner, _ = accounts(app)
    archive = folder(owner, "Quiz with topics")
    quiz = create_collection(owner, archive, quiz=True)
    assert submit(owner, quiz + "/edit", {"title": "Quiz threshold", "threshold": 85}).status_code == 302
    for label in ("One", "Two", "Three"):
        assert submit(owner, quiz + "/questions/create", {
            "question": "Question " + label, "choices": "First\nSecond",
            "correct_choice_index": "0", "explanation": "Keep this explanation private", "topic": "Logic",
        }).status_code == 302
    quiz_id = int(quiz.rsplit("/", 1)[1])
    question_ids = [row["question_id"] for row in rows(app, "SELECT question_id FROM quiz_questions WHERE quiz_id=%s ORDER BY question_id", (quiz_id,))]
    start = owner.get(quiz + "/take?shuffle=yes", headers=DIALOG)
    assert b"Keep this explanation private" not in start.data
    fields = signed_submission(start, "attempt_token")
    choices = fields | {f"answer_{key}": "0" for key in question_ids}
    assert owner.post(quiz + "/take", headers=DIALOG, data=fields).status_code == 400
    result = owner.post(quiz + "/take", headers=DIALOG, data=choices)
    assert result.status_code == 200 and b"3 of 3 correct" in result.data and b"Results by topic" in result.data
    assert b"Threshold 85%" in result.data and b"Keep this explanation private" in result.data
    assert owner.post(quiz + "/take", headers=DIALOG, data=choices).status_code == 200
    attempt, = rows(app, "SELECT attempt_id FROM quiz_attempts WHERE quiz_id=%s", (quiz_id,))
    snapshots = rows(app, "SELECT position,question_snapshot FROM quiz_attempt_answers WHERE attempt_id=%s",
                     (attempt["attempt_id"],))
    move = owner.post(f"{quiz}/questions/{question_ids[2]}/move", headers=DIALOG,
                      data={"csrf_token": fields["csrf_token"], "direction": "up"})
    assert move.status_code == 200
    assert move.data.index(b"Question Three") < move.data.index(b"Question Two")
    assert rows(app, "SELECT position,question_snapshot FROM quiz_attempt_answers WHERE attempt_id=%s",
                (attempt["attempt_id"],)) == snapshots


def test_calendar_modal_and_following_cold_feed(app, monkeypatch):
    from app.services.feed_fetch_service import FeedFetchService, FeedResult, parse_entries

    owner, _ = accounts(app)
    agenda = owner.get("/calendar/agenda?date=2026-12-03", headers=DIALOG)
    assert agenda.status_code == 200 and b"New entry on this date" in agenda.data
    assert owner.get("/calendar/agenda?date=2026-12-03").status_code == 302
    fixture = b"<rss><channel><item><title>First follow headline</title><link>https://example.com/approved-source</link></item></channel></rss>"
    monkeypatch.setattr(FeedFetchService, "fetch", lambda source: FeedResult(parse_entries(fixture), None, None))
    from app.database import get_db
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("UPDATE news_sources SET last_fetched_at=NULL,last_successful_fetch_at=NULL WHERE source_key='nasa-news'")
        get_db().commit()
    source_id = rows(app, "SELECT source_id FROM news_sources WHERE source_key='nasa-news'")[0]["source_id"]
    response = submit(owner, f"/agora/source/{source_id}", {"enabled":"yes"}, form="/agora/")
    assert response.status_code == 302
    assert rows(app, "SELECT item_id FROM news_items WHERE url=%s", ("https://example.com/approved-source",))

