"""End-to-end tests with real commits in a dedicated, disposable MySQL database."""

import os
import re
from datetime import date, timedelta
from uuid import uuid4

import pytest
from mysql.connector import IntegrityError
from werkzeug.security import check_password_hash

from app import create_app
from app.database import get_db
from scripts import create_admin
from scripts.check_database import inspect_schema


@pytest.fixture(scope="module")
def app():
    user = os.getenv("ATHENAEUM_TEST_DB_USER")
    password = os.getenv("ATHENAEUM_TEST_DB_PASSWORD")
    if not user or not password:
        pytest.skip("Configure a dedicated athenaeum_test schema and set ATHENAEUM_TEST_DB_USER/PASSWORD.")
    return create_app({
        "TESTING": True,
        "SECRET_KEY": uuid4().hex,
        "SESSION_COOKIE_SECURE": False,
        "DB_HOST": os.getenv("ATHENAEUM_TEST_DB_HOST", "127.0.0.1"),
        "DB_PORT": int(os.getenv("ATHENAEUM_TEST_DB_PORT", "3306")),
        "DB_NAME": "athenaeum_test",
        "DB_USER": user,
        "DB_PASSWORD": password,
    })


def rows(app, statement, params=()):
    """Read committed data from an independent connection."""
    with app.app_context(), get_db().cursor(dictionary=True) as cursor:
        cursor.execute(statement, params)
        return cursor.fetchall()


def csrf(client, path):
    response = client.get(path, follow_redirects=True)
    assert response.status_code == 200
    match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', response.data)
    assert match is not None, f"No form token on {path}"
    return match[1].decode()


def submit(client, path, data=None, *, form=None):
    return client.post(path, data={"csrf_token": csrf(client, form or path), **(data or {})})


def register(client):
    username = f"learner_{uuid4().hex}"
    password = uuid4().hex
    data = {
        "username": username,
        "display_name": "Test Learner",
        "email": f"{username}@example.com",
        "password": password,
        "confirm_password": password,
        "role": "admin",
    }
    assert submit(client, "/auth/register", data).location == "/auth/login"
    return data


def login(client, credentials, *, use_email=False):
    return submit(client, "/auth/login", {
        "identifier": credentials["email" if use_email else "username"],
        "password": credentials["password"],
    })


def test_profile_updates_and_revokes_old_sessions(app):
    client, other, remembered, outsider = (app.test_client() for _ in range(4))
    account = register(client)
    unrelated = register(outsider)
    login(client, account)
    login(other, account)
    submit(remembered, "/auth/login", {
        "identifier": account["username"], "password": account["password"], "remember": "yes"
    })
    user_id = rows(app, "SELECT user_id FROM users WHERE username=%s", (account["username"],))[0]["user_id"]
    unrelated_id = rows(app, "SELECT user_id FROM users WHERE username=%s", (unrelated["username"],))[0]["user_id"]

    profile = client.get("/auth/profile")
    assert profile.status_code == 200
    assert profile.headers["Cache-Control"] == "private, no-store"
    assert b"Athenaeum home" in profile.data and b"sanctuary-bookmark" not in profile.data
    assert b'"/auth/logout"' in profile.data
    assert b"sanctuary-bookmark" not in client.get("/support/").data
    assert b"sanctuary-bookmark" in client.get("/archives/").data
    details = {
        "full_name": "Ada Scholar", "display_name": "<Ada>", "username": account["username"],
        "email": account["email"], "user_id": unrelated_id,
    }
    assert client.post("/auth/profile", data=details).status_code == 400
    assert submit(client, "/auth/profile", details).location == "/auth/profile"
    assert b"&lt;Ada&gt;" in client.get("/auth/profile").data
    assert rows(app, "SELECT full_name,display_name FROM users WHERE user_id=%s", (user_id,)) == [
        {"full_name": "Ada Scholar", "display_name": "<Ada>"}
    ]
    assert rows(app, "SELECT full_name,display_name FROM users WHERE user_id=%s", (unrelated_id,)) == [
        {"full_name": None, "display_name": "Test Learner"}
    ]
    assert other.get("/auth/profile").status_code == 200

    edited = {**details, "username": f"updated_{uuid4().hex}", "email": f"{uuid4().hex}@example.com"}
    assert submit(client, "/auth/profile", edited).status_code == 400
    for duplicate in ({"email": unrelated["email"]}, {"username": unrelated["username"]}):
        response = submit(client, "/auth/profile", {**edited, **duplicate, "current_password": account["password"]})
        assert response.status_code == 400 and b"already registered" in response.data
    assert submit(client, "/auth/profile", {**edited, "current_password": account["password"]}).location == "/auth/login"
    assert other.get("/auth/profile").location == "/auth/login"
    assert remembered.get("/auth/profile").location == "/auth/login"

    updated_account = {**edited, "password": account["password"]}
    assert login(client, updated_account, use_email=True).location == "/dashboard"
    login(other, updated_account)
    submit(remembered, "/auth/login", {
        "identifier": edited["username"], "password": account["password"], "remember": "yes"
    })
    remembered.delete_cookie(app.config["SESSION_COOKIE_NAME"])
    assert remembered.get("/auth/profile").status_code == 200
    new_password = uuid4().hex
    passwords = {"new_password": new_password, "confirm_password": new_password}
    failed = submit(client, "/auth/profile/password", passwords, form="/auth/profile")
    assert failed.status_code == 400 and new_password.encode() not in failed.data
    assert submit(client, "/auth/profile/password", {
        **passwords, "current_password": account["password"]
    }, form="/auth/profile").location == "/auth/login"
    assert other.get("/auth/profile").location == "/auth/login"
    assert remembered.get("/auth/profile").location == "/auth/login"
    assert not rows(app, "SELECT token_hash FROM remember_tokens WHERE user_id=%s", (user_id,))
    hashed, = rows(app, "SELECT password_hash FROM users WHERE user_id=%s", (user_id,))
    assert check_password_hash(hashed["password_hash"], new_password)
    assert login(client, updated_account).status_code == 401
    assert login(client, {**updated_account, "password": new_password}).location == "/dashboard"


def test_schema_and_registration_session_workflow(app):
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        assert cursor.fetchone() == ("athenaeum_test",)
        assert inspect_schema(cursor) == ([
            "archive_labels", "archives", "calendar_events", "document_summaries", "flashcard_decks", "flashcard_review_logs", "flashcards",
            "materials", "news_bookmarks", "news_items", "news_sources", "notes", "quiz_attempt_answers", "quiz_attempts",
            "quiz_questions", "quizzes", "remember_tokens", "study_session_labels", "study_session_segments",
            "study_sessions", "subjects", "support_requests", "tasks", "user_news_sources", "users",
        ], [])

    client = app.test_client()
    account = register(client)
    user, = rows(app, "SELECT user_id, role, password_hash FROM users WHERE username = %s", (account["username"],))
    assert user["role"] == "learner"
    assert user["password_hash"] != account["password"]
    assert check_password_hash(user["password_hash"], account["password"])

    duplicate = submit(client, "/auth/register", account)
    assert duplicate.status_code == 400 and b"already registered" in duplicate.data
    for changes, message in (
        ({"username": "!"}, b"Username must contain"),
        ({"email": "bad-email"}, b"Enter a valid email address"),
        ({"confirm_password": "different"}, b"Passwords do not match"),
    ):
        rejected = submit(client, "/auth/register", account | changes)
        assert rejected.status_code == 400 and message in rejected.data

    invalid = login(client, account | {"password": "incorrect"})
    assert invalid.status_code == 401 and b"Invalid username or password" in invalid.data
    assert login(client, account, use_email=True).location == "/dashboard"
    with client.session_transaction() as session:
        assert session["user_id"] == user["user_id"]
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/auth/logout").status_code == 405
    assert client.post("/auth/logout").status_code == 400
    assert submit(client, "/auth/logout", form="/auth/profile").location == "/auth/login"
    assert client.get("/subjects/").location == "/auth/login"
    assert login(client, account).location == "/dashboard"

    with app.app_context():
        db = get_db()
        with db.cursor() as cursor:
            cursor.execute("UPDATE users SET is_active = FALSE WHERE user_id = %s", (user["user_id"],))
        db.commit()
    assert client.get("/tasks/").location == "/auth/login"
    assert login(client, account).status_code == 401


def test_learning_workspace(app):
    client = app.test_client()
    other = app.test_client()
    account = register(client)
    stranger = register(other)
    assert login(client, account).status_code == 302
    assert login(other, stranger).status_code == 302
    user, = rows(app, "SELECT user_id FROM users WHERE username = %s", (account["username"],))
    other_user, = rows(app, "SELECT user_id FROM users WHERE username = %s", (stranger["username"],))
    user_id = user["user_id"]

    dashboard = client.get("/dashboard")
    assert b"Welcome back, Test Learner" in dashboard.data
    assert b"No outstanding deadlines" in dashboard.data
    for href in (b'"/archives/"', b'"/calendar/?date=', b'"/support/"', b'"/auth/profile"'):
        assert href in dashboard.data

    subject = {"name": "MySQL engineering", "description": "SQL and Flask", "color": "#5C6146"}
    assert client.post("/subjects/create", data=subject).status_code == 400
    assert submit(client, "/subjects/create", subject).location == "/subjects/"
    assert submit(client, "/subjects/create", subject).status_code == 400
    assert submit(client, "/subjects/create", subject | {"color": "#oops"}).status_code == 400
    record, = rows(app, "SELECT * FROM subjects WHERE user_id = %s", (user_id,))
    subject_id = record["subject_id"]
    assert record["description"] == subject["description"]
    assert b"MySQL engineering" in client.get("/subjects/", follow_redirects=True).data
    assert b"MySQL engineering" not in other.get("/subjects/", follow_redirects=True).data
    subject_path = f"/subjects/{subject_id}"
    assert other.get(f"{subject_path}/edit").status_code == 404
    assert submit(other, f"{subject_path}/archive", form="/subjects/create").status_code == 404
    assert submit(client, f"{subject_path}/edit", subject | {"name": "Backend engineering"}).status_code == 302

    today = date.today()
    task = {
        "title": "Review MySQL constraints", "description": "Study composite relationships",
        "priority": "High", "due_date": (today - timedelta(days=1)).isoformat(),
        "subject_id": str(subject_id),
    }
    assert submit(other, "/tasks/create", task).status_code == 400
    assert submit(client, "/tasks/create", task).location == "/tasks/"
    item, = rows(app, "SELECT * FROM tasks WHERE user_id = %s", (user_id,))
    assert item["subject_id"] == subject_id and item["due_date"] < today
    task_path = f"/tasks/{item['task_id']}"
    assert b"Overdue" in client.get("/tasks/", follow_redirects=True).data
    pending = client.get("/tasks/?status=Pending", follow_redirects=True).data
    assert b"Review MySQL constraints" in pending
    assert re.search(rb'href="/calendar/\?[^"]*status=Pending"\s+aria-current="page">Pending', pending)
    assert b"Review MySQL constraints" not in client.get("/tasks/?status=In+Progress", follow_redirects=True).data
    assert client.get("/tasks/?status=unknown").status_code == 400
    assert b"Review MySQL constraints" not in other.get("/tasks/", follow_redirects=True).data
    assert other.get(f"{task_path}/edit").status_code == 404
    assert submit(other, f"{task_path}/delete", form="/tasks/create").status_code == 404
    assert submit(other, f"{task_path}/status", {"status": "Completed"}, form="/tasks/create").status_code == 404

    with app.app_context(), get_db().cursor() as cursor:
        with pytest.raises(IntegrityError) as error:
            cursor.execute(
                "INSERT INTO tasks (user_id, subject_id, title) VALUES (%s, %s, %s)",
                (other_user["user_id"], subject_id, "Foreign-key check"),
            )
        assert error.value.errno in {1216, 1452}
        get_db().rollback()

    assert submit(client, f"{subject_path}/archive", form="/subjects/").status_code == 302
    assert b"Inactive" in client.get("/subjects/", follow_redirects=True).data
    assert submit(client, "/tasks/create", task | {"title": "Archived assignment"}).status_code == 400
    assert b"Review MySQL constraints" in client.get("/tasks/", follow_redirects=True).data
    updated = task | {"priority": "Low", "due_date": today.isoformat()}
    assert submit(client, f"{task_path}/edit", updated).status_code == 302
    edited, = rows(app, "SELECT priority, due_date, subject_id FROM tasks WHERE task_id = %s", (item["task_id"],))
    assert edited == {"priority": "Low", "due_date": today, "subject_id": subject_id}
    assert submit(client, f"{subject_path}/restore", form="/subjects/").status_code == 302

    personal = task | {
        "title": "Read a chapter", "subject_id": "", "priority": "Medium",
        "due_date": (today - timedelta(days=1)).isoformat(),
    }
    assert submit(client, "/tasks/create", personal).status_code == 302
    personal_id, = rows(app, "SELECT task_id, subject_id FROM tasks WHERE user_id = %s AND title = %s",
                        (user_id, personal["title"]))
    assert personal_id["subject_id"] is None

    def set_status(status):
        assert submit(client, f"{task_path}/status", {"status": status}, form="/tasks/").status_code == 302
        record, = rows(app, "SELECT status, completed_at FROM tasks WHERE task_id = %s", (item["task_id"],))
        assert record["status"] == status
        return record["completed_at"]

    completed_at = set_status("Completed")
    assert completed_at is not None
    assert set_status("Completed") == completed_at
    assert set_status("In Progress") is None
    assert b"Review MySQL constraints" in client.get("/tasks/?status=In+Progress", follow_redirects=True).data

    dashboard = client.get("/dashboard").data
    obligations = lambda html: html.split(b'aria-labelledby="upcoming-heading"', 1)[1].split(b"</section>", 1)[0]
    assert b"Review MySQL constraints" in obligations(dashboard)
    assert b"Read a chapter" in obligations(dashboard) and b"Overdue" in obligations(dashboard)
    set_status("Completed")
    assert b"Review MySQL constraints" not in obligations(client.get("/dashboard").data)
    assert client.post(f"{task_path}/delete").status_code == 400
    assert submit(client, f"{task_path}/delete", form="/tasks/").status_code == 302
    assert not rows(app, "SELECT task_id FROM tasks WHERE task_id = %s", (item["task_id"],))
    undated = personal | {"title": "Read when ready", "due_date": ""}
    assert submit(client, "/tasks/create", undated).status_code == 302
    saved, = rows(app, "SELECT due_date FROM tasks WHERE user_id = %s AND title = %s", (user_id, undated["title"]))
    assert saved["due_date"] is None


def test_curator_and_correspondence(app, monkeypatch):
    client = app.test_client()
    other = app.test_client()
    curator = app.test_client()
    learner = register(client)
    stranger = register(other)
    assert login(client, learner).status_code == 302
    assert login(other, stranger).status_code == 302
    admin_name = f"curator_{uuid4().hex}"
    admin_password = uuid4().hex
    inputs = iter((admin_name, "Test Curator", f"{admin_name}@example.com"))
    monkeypatch.setattr(create_admin, "create_app", lambda: app)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(inputs))
    monkeypatch.setattr(create_admin, "getpass", lambda _prompt: admin_password)
    assert create_admin.create_admin() == 0
    assert login(curator, {"username": admin_name, "password": admin_password}).location == "/admin/dashboard"
    for path in ("/subjects/", "/tasks/", "/support/", "/archives/", "/notes/", "/materials/"):
        assert curator.get(path).status_code == 403
    assert curator.get("/dashboard").location == "/admin/dashboard"

    marker = f"Request {uuid4().hex}"
    for category in ("Technical Issue", "Feature Suggestion", "Account Assistance", "General Support"):
        response = submit(client, "/support/", {
            "category": category, "subject": f"{marker} {category}", "description": "A learner message",
        })
        assert response.location == "/support/"
    request_rows = rows(app, "SELECT request_id, status FROM support_requests WHERE subject LIKE %s", (marker + "%",))
    assert len(request_rows) == 4 and all(row["status"] == "Pending" for row in request_rows)
    assert marker.encode() in client.get("/support/").data
    assert marker.encode() not in other.get("/support/").data
    dashboard = curator.get("/admin/dashboard").data
    assert marker.encode() in dashboard
    count, = rows(app, "SELECT COUNT(*) AS total, COUNT(CASE WHEN status = 'Pending' THEN 1 END) AS pending FROM support_requests")
    assert f"Total Requests: {count['total']}".encode() in dashboard
    assert f"Pending: {count['pending']}".encode() in dashboard
    review = f"/admin/requests/{request_rows[0]['request_id']}/review"
    assert submit(client, review, {"status": "Resolved"}, form="/support/").status_code == 403
    assert curator.post(review, data={"status": "Resolved", "response": "missing CSRF"}).status_code == 400
    assert submit(curator, review, {"status": "Resolved"}, form="/admin/dashboard").status_code == 302
    assert b"Provide a response before resolving" in curator.get("/admin/dashboard").data
    assert submit(curator, review, {"status": "In Review", "response": "Looking into this"},
                  form="/admin/dashboard").status_code == 302
    assert b"Looking into this" in client.get("/support/").data
    assert submit(curator, review, {"status": "Resolved", "response": "Issue resolved"},
                  form="/admin/dashboard").status_code == 302
    checked, = rows(app, "SELECT status, reviewed_at, reviewed_by FROM support_requests WHERE request_id = %s",
                    (request_rows[0]["request_id"],))
    assert checked["status"] == "Resolved" and checked["reviewed_at"] and checked["reviewed_by"]
    assert b"Issue resolved" in client.get("/support/").data
    assert b"Issue resolved" not in other.get("/support/").data
    assert submit(curator, "/auth/logout", form="/admin/dashboard").location == "/auth/login"
    assert curator.get("/admin/dashboard").location == "/auth/login"
