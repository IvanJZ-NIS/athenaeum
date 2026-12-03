"""Exercise study routes and transactional writes on the disposable test schema."""
import io
import json
import re

from mysql.connector import IntegrityError
import pytest

from app.database import get_db
from app.repositories import flashcard_repository, quiz_repository
from test_archive_workflows import folder, pdf_bytes
from test_mysql_workflows import app, login, register, rows, submit


def value(response, field):
    match = re.search(rb'name="' + field.encode() + rb'" value="([^"]+)"', response.data)
    assert match is not None, (response.status_code, response.data[:800])
    return match[1].decode()


def signed_submission(response, token):
    return {"csrf_token": value(response, "csrf_token"), token: value(response, token)}


def accounts(app):
    owner, other = app.test_client(), app.test_client()
    for client in (owner, other):
        assert login(client, register(client)).status_code == 302
    return owner, other


def create_collection(client, archive, quiz=False):
    archive_id = archive.rsplit("/", 1)[1]
    name = "Ethics quiz" if quiz else "Ethics deck"
    collection = "quizzes" if quiz else "flashcards"
    response = submit(client, f"/{collection}/archives/{archive_id}/create",
                      {("title" if quiz else "name"): name, "description": "Review practice"})
    assert response.status_code == 302
    return response.location


def test_database_rejects_cross_learner_study_relationships(app):
    owner, other = accounts(app)
    archive = folder(owner, "Owner archive")
    stranger = folder(other, "Other archive")
    archive_id, stranger_id = [int(path.rsplit("/", 1)[1]) for path in (archive, stranger)]
    deck_id = int(create_collection(owner, archive).rsplit("/", 1)[1])
    quiz_id = int(create_collection(owner, archive, quiz=True).rsplit("/", 1)[1])
    outsider, = rows(app, "SELECT user_id FROM archives WHERE archive_id=%s", (stranger_id,))
    user_id = outsider["user_id"]
    invalid_writes = [
        ("INSERT INTO flashcard_decks (user_id,archive_id,name) VALUES (%s,%s,'Foreign deck')", archive_id),
        ("INSERT INTO quizzes (user_id,archive_id,title) VALUES (%s,%s,'Foreign quiz')", archive_id),
        ("INSERT INTO flashcards (user_id,deck_id,question,answer) VALUES (%s,%s,'Prompt','Answer')", deck_id),
        ("""INSERT INTO quiz_questions (user_id,quiz_id,question,choices,correct_choice_index)
            VALUES (%s,%s,'Prompt',JSON_ARRAY('First','Second'),0)""", quiz_id),
    ]
    with app.app_context(), get_db().cursor() as cursor:
        for sql, parent_id in invalid_writes:
            with pytest.raises(IntegrityError) as error:
                cursor.execute(sql, (user_id, parent_id))
            assert error.value.errno in {1216, 1452}
            get_db().rollback()


def test_owned_deck_review_session_and_rollback(app, monkeypatch):
    owner, other = accounts(app)
    archive, foreign = folder(owner, "Virtue practice"), folder(other, "Foreign materials")
    deck = create_collection(owner, archive)
    deck_id = int(deck.rsplit("/", 1)[1])
    assert other.get(deck).status_code == 404
    assert owner.get(f"/flashcards/archives/{foreign.rsplit('/', 1)[1]}/create").status_code == 404
    assert submit(owner, deck + "/edit", {"name": "Renamed ethics", "description": "Updated deck"}).location == deck
    assert b"Renamed ethics" in owner.get(archive + "/flashcards").data
    card_form = deck + "/cards/create"
    candidate = {"question": "First recall prompt", "answer": "First answer", "explanation": "First explanation"}
    assert submit(owner, card_form, candidate | {"question": ""}).status_code == 400
    assert submit(owner, card_form, candidate).location == deck
    assert submit(owner, card_form, candidate | {"question": "Second recall prompt"}).location == deck
    assert b"2 flashcards" in owner.get("/archives/").data
    first, second = rows(app, "SELECT * FROM flashcards WHERE deck_id=%s ORDER BY card_id", (deck_id,))
    if "is_scheduled" in first:
        setup = f"/dialectics/review/setup?archive_id={archive.rsplit('/', 1)[1]}"
        practice = submit(owner, "/dialectics/review/start", {"mode": "practice", "deck_ids": deck_id}, form=setup).location
        submit(owner, practice + "&position=2", {"card_ids": [first["card_id"], second["card_id"]]}, form=practice + "&position=2")
    started = submit(owner, "/dialectics/review/start/deck/" + str(deck_id), form=deck)
    assert b"0 of 2 reviewed" in owner.get(started.location).data
    start = "/dialectics/review/start"
    monkeypatch.setitem(app.config, "STUDY_NEW_CARD_LIMIT", 1)
    path = submit(owner, start, form="/dialectics/").location
    assert other.get(path).status_code == 400
    review = owner.get(path)
    assert b"First recall prompt" in review.data and b"1 of 2" not in review.data
    assert b"Reveal answer" in review.data and b"10 min" in review.data
    data = signed_submission(review, "card_token") | {"rating": "Good"}
    assert owner.post(path, data={"rating": "Good"}).status_code == 400

    original = flashcard_repository.write

    def reject_log(sql, params):
        if "INSERT INTO flashcard_review_logs" in sql:
            raise IntegrityError("Simulated persistence failure")
        return original(sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(flashcard_repository, "write", reject_log)
        with pytest.raises(IntegrityError):
            owner.post(path, data=data)
    assert rows(app, "SELECT revision FROM flashcards WHERE card_id=%s", (first["card_id"],)) == [{"revision": 0}]
    assert not rows(app, "SELECT review_id FROM flashcard_review_logs WHERE card_id=%s", (first["card_id"],))
    assert owner.post(path, data=data).status_code == 302
    assert owner.post(path, data=data).status_code == 302
    assert b"1 card reviewed in this session" in owner.get(path).data
    logs = rows(app, "SELECT * FROM flashcard_review_logs WHERE card_id=%s", (first["card_id"],))
    assert len(logs) == 1
    assert json.loads(logs[0]["previous_state"])["learning_state"] == "New"
    assert json.loads(logs[0]["updated_state"])["learning_state"] == "Review"
    assert json.loads(logs[0]["updated_state"])["last_reviewed_at"] is not None
    current, = rows(app, "SELECT * FROM flashcards WHERE card_id=%s", (first["card_id"],))
    assert current["interval_days"] == 3
    # Make it due in the disposable schema to verify due-before-new ordering.
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("UPDATE flashcards SET due_at=UTC_TIMESTAMP() - INTERVAL 1 MINUTE WHERE card_id=%s",
                       (first["card_id"],))
        get_db().commit()
    archive_id = archive.rsplit("/", 1)[1]
    combined = submit(owner, f"/dialectics/review/start/archive/{archive_id}", form=archive).location
    assert b"First recall prompt" in owner.get(combined).data
    assert submit(owner, archive + "/archive", form=archive).status_code == 302
    assert owner.get("/dialectics/").location == "/archives/#daily-recollection"
    assert b"Renamed ethics" not in owner.get("/dialectics/", follow_redirects=True).data
    assert b"Review session complete" in owner.get(combined).data
    assert owner.get(card_form).status_code == 409
    assert submit(owner, archive + "/restore", form="/archives/?view=archived").status_code == 302
    restored, = rows(app, "SELECT due_at FROM flashcards WHERE card_id=%s", (first["card_id"],))
    edit = f"{deck}/cards/{first['card_id']}/edit"
    assert submit(owner, edit, candidate | {"answer": "Edited answer"}).location == deck
    assert rows(app, "SELECT due_at FROM flashcards WHERE card_id=%s", (first["card_id"],)) == [restored]
    assert submit(owner, edit, candidate | {"answer": "Reset answer", "reset": "yes"}).location == deck
    assert rows(app, "SELECT learning_state FROM flashcards WHERE card_id=%s", (first["card_id"],)) == [
        {"learning_state": "New"}
    ]
    assert len(rows(app, "SELECT review_id FROM flashcard_review_logs WHERE card_id=%s", (first["card_id"],))) == 1
    delete = f"{deck}/cards/{second['card_id']}/delete"
    assert submit(owner, delete, form=deck).status_code == 400
    assert submit(owner, delete, {"confirm": "yes"}, form=deck).location == deck
    assert submit(owner, deck + "/delete", {"confirm": "yes"}, form=deck).status_code == 302
    assert owner.get(deck).status_code == 404


def test_quiz_attempt_is_private_atomic_and_historical(app, monkeypatch):
    owner, other = accounts(app)
    archive = folder(owner, "Assessments")
    quiz = create_collection(owner, archive, quiz=True)
    quiz_id = int(quiz.rsplit("/", 1)[1])
    create = quiz + "/questions/create"
    first = {"question": "How does practice help?", "choices": "Builds habits\nErases habits",
             "correct_choice_index": "0", "explanation": "Historical private explanation"}
    assert submit(owner, create, first | {"choices": "One\n\nThree"}).status_code == 400
    assert submit(owner, create, first | {"correct_choice_index": "2"}).status_code == 400
    assert submit(owner, create, first).location == quiz
    assert submit(owner, create, first | {"question": "Which builds skill?"}).location == quiz
    take = quiz + "/take"
    page = owner.get(take)
    assert b"Builds habits" in page.data
    assert b"Historical private explanation" not in page.data
    assert b"Historical private explanation" not in owner.get(quiz + "/preview").data
    assert other.get(take).status_code == 404
    assert b"Ethics quiz" in owner.get("/dialectics/", follow_redirects=True).data
    questions = rows(app, "SELECT question_id FROM quiz_questions WHERE quiz_id=%s ORDER BY question_id", (quiz_id,))
    fields = [f"answer_{q['question_id']}" for q in questions]
    data = signed_submission(page, "attempt_token") | dict(zip(fields, ["0", "1"]))
    assert owner.post(take, data=data | {"answer_99999": "0"}).status_code == 400
    assert owner.post(take, data={key: val for key, val in data.items() if key != fields[1]}).status_code == 400
    original = quiz_repository.write

    def reject_detail(sql, params):
        if "INSERT INTO quiz_attempt_answers" in sql:
            raise IntegrityError("Simulated answer write failure")
        return original(sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(quiz_repository, "write", reject_detail)
        with pytest.raises(IntegrityError):
            owner.post(take, data=data)
    assert not rows(app, "SELECT attempt_id FROM quiz_attempts WHERE quiz_id=%s", (quiz_id,))
    result = owner.post(take, data=data).location
    assert owner.post(take, data=data).location == result
    assert other.get(result).status_code == 404
    assert b"50.00%" in owner.get(result).data
    assert b"Historical private explanation" in owner.get(result).data
    assert b"Best score" in owner.get(quiz + "/history").data
    assert b"50.00%" in owner.get("/dashboard").data
    stale = signed_submission(owner.get(take), "attempt_token") | dict(zip(fields, ["0", "0"]))
    question = f"{quiz}/questions/{questions[0]['question_id']}"
    assert submit(owner, question + "/edit", first | {"explanation": "Changed explanation"}).location == quiz
    assert owner.post(take, data=stale).status_code == 400
    assert submit(owner, question + "/delete", {"confirm": "yes"}, form=quiz).status_code == 302
    saved = owner.get(result)
    assert b"Historical private explanation" in saved.data and b"Changed explanation" not in saved.data
    fresh = signed_submission(owner.get(take), "attempt_token") | {fields[1]: "0"}
    assert b"100.00%" in owner.get(owner.post(take, data=fresh).location).data


def test_generation_sources_and_explicit_approval(app, monkeypatch, tmp_path):
    monkeypatch.setitem(app.config, "UPLOAD_FOLDER", tmp_path)
    owner, other = accounts(app)
    archive, foreign = folder(owner, "Reading"), folder(other, "Private source")
    destination = folder(owner, "Review destination")
    archive_id = archive.rsplit("/", 1)[1]
    deck = create_collection(owner, destination)
    foreign_deck = create_collection(other, foreign)
    quiz = create_collection(owner, destination, quiz=True)
    content = "Virtue develops through repeated practice. Reflection helps learners remember their lessons."

    def folio(client, place):
        form = "/notes/create?archive_id=" + place.rsplit("/", 1)[1]
        response = submit(client, form, {"title": "Folio for review", "content": content})
        assert response.status_code == 302
        return response.location.rsplit("/", 1)[1]

    note, foreign_note = folio(owner, archive), folio(other, foreign)
    path = f"/study-generation/{archive_id}/flashcards"
    assert other.get(path).status_code == 404
    assert b"Generate flashcards" in owner.get(archive + "/notes").data
    assert submit(owner, path, {"source": f"note:{foreign_note}", "action": "preview"}).status_code == 400
    preview = submit(owner, path, {"source": f"note:{note}", "action": "preview", "count": "2"})
    assert preview.status_code == 200
    assert b"Which term completes this statement?" in preview.data or b"How does the source define" in preview.data
    deck_id = int(deck.rsplit("/", 1)[1])
    assert not rows(app, "SELECT card_id FROM flashcards WHERE deck_id=%s", (deck_id,))
    approval = signed_submission(preview, "draft_token") | {
        "action": "approve", "target_id": deck_id, "item0_question": "Learner-edited prompt",
        "item0_answer": "Learner-edited answer", "item1_remove": "yes",
    }
    assert owner.post(path, data=approval | {"target_id": foreign_deck.rsplit("/", 1)[1]}).status_code == 404
    assert owner.post(path, data=approval | {"draft_token": "tampered"}).status_code == 400
    assert owner.post(path, data=approval).location == deck
    assert owner.post(path, data=approval).location == deck
    record, = rows(app, "SELECT question, source_snapshot FROM flashcards WHERE deck_id=%s", (deck_id,))
    assert record["question"] == "Learner-edited prompt"
    assert json.loads(record["source_snapshot"])["page"] is None

    upload = "/materials/upload?archive_id=" + archive_id
    document = submit(owner, upload, {"title": "Source PDF", "document": (io.BytesIO(pdf_bytes()), "example.pdf")}).location
    assert document.startswith("/materials/")
    pdf_id = document.rsplit("/", 1)[1]
    pdf_preview = submit(owner, path, {"source": f"document:{pdf_id}", "action": "preview"})
    assert pdf_preview.status_code == 200 and b"PDF page 1" in pdf_preview.data
    assert submit(owner, document + "/summary", {"title": "Saved extract", "overview": content}).status_code == 302
    summary, = rows(app, "SELECT summary_id FROM document_summaries WHERE material_id=%s", (pdf_id,))
    quiz_path = f"/study-generation/{archive_id}/quizzes"
    quiz_preview = submit(owner, quiz_path, {"source": f"summary:{summary['summary_id']}", "action": "preview"})
    assert quiz_preview.status_code == 200 and b"Which term completes this statement?" in quiz_preview.data
    quiz_approval = signed_submission(quiz_preview, "draft_token") | {
        "action": "approve", "target_id": quiz.rsplit("/", 1)[1], "item0_question": "Approved quiz prompt",
        "item0_choices": "First option\nSecond option", "item0_correct_choice_index": "0",
    }
    assert owner.post(quiz_path, data=quiz_approval).location == quiz
    assert b"Approved quiz prompt" in owner.get(quiz + "/take").data
    with monkeypatch.context() as patch:
        patch.setitem(app.config, "LOCAL_STUDY_GENERATION_ENABLED", False)
        response = submit(owner, path, {"source": f"note:{note}", "action": "preview"}, form=archive)
        assert response.status_code == 400 and b"Local study generation is disabled" in response.data
