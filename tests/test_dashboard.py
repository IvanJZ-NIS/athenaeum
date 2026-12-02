from datetime import datetime

from app.services import dashboard_service
from test_archive_workflows import folder
from test_mysql_workflows import app, login, register, rows, submit
from test_study_planner import signed_form


def test_desk_agenda_heatmap_and_timer_use_original_records(app, monkeypatch):
    monkeypatch.setattr(dashboard_service, "utc_now", lambda: datetime(2026, 12, 1, 5))
    client, other = app.test_client(), app.test_client()
    account = register(client)
    assert login(client, account).status_code == login(other, register(other)).status_code == 302
    desk = client.get("/dashboard").data
    for content in (b"Philosophy of the Day", b"Translated by", b"Upcoming obligations",
                    b"Study activity", b'The Agora', b'New entry'):
        assert content in desk
    assert b'data-stat="active-subjects"' not in desk
    assert b"No completed study recorded for this date" in desk
    assert b"/dashboard?date=2027-01-01#desk-planner" in desk
    assert b"January 2027" in client.get("/dashboard?date=2027-01-01").data
    with monkeypatch.context() as patch:
        patch.setattr(dashboard_service.NewsRepository, "ready", staticmethod(lambda: False))
        fallback = client.get("/dashboard")
        assert fallback.status_code == 200
        assert b"Apply migration 010" in fallback.data and b"New entry" in fallback.data
    archive = folder(client, "Reading archive")
    archive_id = int(archive.rsplit("/", 1)[1])
    for name in ("Classics", "Logic"):
        submit(client, "/subjects/create", {"name": name, "color": "#5C6146"})
    user, = rows(app, "SELECT user_id FROM users WHERE username=%s", (account["username"],))
    labels = rows(app, "SELECT subject_id FROM subjects WHERE user_id=%s ORDER BY subject_id", (user["user_id"],))
    primary, second = [row["subject_id"] for row in labels]
    submit(client, archive + "/edit", {"name": "Reading archive", "color": "#5E2819", "subject_id": primary,
           "edit_labels": "yes", "label_id": [primary, second]})
    manual = "/study/manual"
    data = signed_form(client, manual) | {"title": "Working through the text", "archive_id": archive_id,
            "timezone": "Asia/Manila", "started_at": "2026-11-30T23:45", "ended_at": "2026-12-01T00:30"}
    saved = client.post(manual, data=data)
    assert saved.status_code == 302
    chart_params = f"?period=30&heat_date=2026-11-30&heat_archive={archive_id}&heat_label={second}"
    desk = client.get("/dashboard" + chart_params).data
    assert b"Working through the text" in desk and b"Reading archive" in desk
    assert b"00:45:00 across 2 days" in desk and b"00:15:00 active" in desk
    day = client.get("/dashboard?date=2026-12-01").data
    assert b"Working through the text" not in day.split(b'id="desk-planner"')[1]
    assert b"Working through the text" in client.get("/calendar/?view=day&date=2026-12-01").data
    assert other.get("/dashboard" + chart_params).status_code == 400

    assert submit(client, "/tasks/create", {"title": "Annotated essay", "priority": "High",
                                           "due_date": "2026-11-30", "archive_id": archive_id}).status_code == 302
    task, = rows(app, "SELECT task_id FROM tasks WHERE user_id=%s", (user["user_id"],))
    desk = client.get("/dashboard").data
    assert b"Annotated essay" in desk and b"Overdue" in desk
    path = f"/tasks/{task['task_id']}/status"
    assert submit(client, path, {"status": "Completed", "return_desk": "yes"}, form="/dashboard").location == "/dashboard#upcoming-heading"
    assert b"Annotated essay" not in client.get("/dashboard").data
    submit(client, path, {"status": "Pending"}, form="/planner/")
    assert b"Annotated essay" in client.get("/dashboard").data
    assert client.post("/study/start", data=signed_form(client, "/study/") | {"title": "Current objective"}).status_code == 302
    assert b"Current objective" in client.get("/dashboard").data
    assert b"Current objective" in client.get("/study/").data
