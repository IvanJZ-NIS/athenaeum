import re

import pytest

from app import create_app
from app.services.subject_service import SubjectService
from app.services.task_service import TaskService


def test_app_routes_templates_and_cookie_settings(monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    app = create_app({
        "TESTING": True, "SECRET_KEY": "unit-test-only",
        "DB_USER": "unused", "DB_PASSWORD": "unused",
    })
    assert app.config["SESSION_COOKIE_HTTPONLY"]
    assert app.config["SESSION_COOKIE_SECURE"]
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert set(app.blueprints) == {
        "main", "auth", "admin", "subjects", "tasks", "archives", "notes", "materials", "support",
        "flashcards", "quizzes", "dialectics", "study_generation",
        "study", "calendar", "news",
    }
    for template in app.jinja_env.list_templates(extensions=["html"]):
        app.jinja_env.get_template(template)

    client = app.test_client()
    login = client.get("/auth/login")
    assert login.status_code == 200
    assert login.data.count(b'<form ') == 1
    assert len(re.findall(rb'<input [^>]*name="identifier"', login.data)) == 1
    assert len(re.findall(rb'<input [^>]*name="password"', login.data)) == 1
    assert b'href="/auth/register"' in login.data
    assert client.get("/auth/register").status_code == 200
    assert client.post("/auth/login", data={"identifier": "unused", "password": "unused"}).status_code == 400
    for path in ("/dashboard", "/admin/dashboard", "/subjects/", "/tasks/", "/archives/", "/notes/", "/materials/", "/support/"):
        assert client.get(path).location == "/auth/login"


@pytest.mark.parametrize("values", [
    (" ", "", "#5C6146"),
    ("Subject", "x" * 3001, "#5C6146"),
    ("Subject", "", "#123"),
])
def test_subject_validation(values):
    with pytest.raises(ValueError):
        SubjectService.validate(*values)


@pytest.mark.parametrize("due_date", ["2026-02-30", "20261201", "0001-01-01"])
def test_invalid_task_deadline(due_date):
    with pytest.raises(ValueError, match="Invalid due date"):
        TaskService.validate(1, "", "Task", "", "Medium", due_date)
