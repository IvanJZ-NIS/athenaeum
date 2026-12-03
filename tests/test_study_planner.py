from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier

import pytest
from mysql.connector import DatabaseError, IntegrityError

from app import create_app
from app.database import get_db
from app.repositories import study_repositories
from app.routes import calendar as calendar_routes, study as study_routes
from app.services import study_service
from app.services.planner_time import parse_local, zone_for
from app.services.study_analytics_service import StudyAnalyticsService
from test_active_recall_workflows import value
from test_archive_workflows import folder
from test_mysql_workflows import app, csrf, login, register, rows, submit


def signed_form(client, path):
    page = client.get(path)
    return {"csrf_token": value(page, "csrf_token"), "submission": value(page, "submission")}


def clock(monkeypatch, now):
    instant = [now]
    for module in (study_service, study_routes, calendar_routes):
        monkeypatch.setattr(module, "clock_now", lambda: instant[0])
    return instant


def learner(app):
    client = app.test_client()
    account = register(client)
    assert login(client, account).status_code == 302
    return client, account


def test_timer_rollback_recovery_and_midnight_allocation(app, monkeypatch):
    start = datetime(2026, 11, 29, 15, 40)  # Manila 23:40
    instant = clock(monkeypatch, start)
    client, account = learner(app)
    other, _ = learner(app)
    assert client.post("/study/start", data={"title": "Missing CSRF"}).status_code == 400
    fields = signed_form(client, "/study/") | {"title": "Read slowly"}
    assert client.post("/study/start", data=fields).status_code == 302
    assert client.post("/study/start", data=fields).status_code == 302
    user_id = rows(app, "SELECT user_id FROM users WHERE username=%s", (account["username"],))[0]["user_id"]
    original = rows(app, "SELECT * FROM study_sessions WHERE user_id=%s", (user_id,))
    assert len(original) == 1
    item = original[-1]
    sid = item["session_id"]
    path = f"/study/{sid}"
    user_id = item["user_id"]
    assert other.get(path).status_code == 404
    assert submit(other, path + "/pause", {"revision": 0}, form="/study/").status_code == 404
    assert b'data-running="yes"' in client.get("/study/").data

    instant[0] += timedelta(minutes=30)
    real_write = study_repositories.write

    def fail_state(sql, params):
        if "UPDATE study_sessions SET status" in sql:
            raise DatabaseError("Simulated failure after segment update")
        return real_write(sql, params)

    with monkeypatch.context() as patch:
        patch.setattr(study_repositories, "write", fail_state)
        with pytest.raises(DatabaseError):
            submit(client, path + "/pause", {"revision": 0}, form="/study/")
    segments = rows(app, "SELECT ended_at FROM study_session_segments WHERE session_id=%s", (sid,))
    assert segments == [{"ended_at": None}]
    assert submit(client, path + "/pause", {"revision": 0}, form="/study/").status_code == 302
    assert b'data-study-seconds="1800" data-running="no"' in client.get("/study/").data
    assert submit(client, path + "/pause", {"revision": 0}, form="/study/").status_code == 302
    assert b"out of date" in client.get("/study/").data
    assert client.get("/calendar/").status_code == 200
    recreated = create_app(dict(app.config)).test_client()
    assert login(recreated, account).status_code == 302
    instant[0] += timedelta(minutes=10)
    assert b'data-study-seconds="1800" data-running="no"' in recreated.get("/study/").data
    assert submit(recreated, path + "/resume", {"revision": 1}, form="/study/").status_code == 302
    assert submit(recreated, path + "/resume", {"revision": 1}, form="/study/").status_code == 302
    instant[0] += timedelta(minutes=20)
    assert b'data-study-seconds="3000" data-running="yes"' in recreated.get("/study/").data
    finish = submit(recreated, path + "/finish", {"revision": 2, "reflection": "x" * 4001}, form="/study/")
    assert finish.location == path
    assert b"00:50:00" in recreated.get(path).data
    assert submit(recreated, path + "/reflection", {"revision": 3, "reflection": "Pay attention to the premise."},
                  form=path).location == path + "#session-reflection"
    assert b"Pay attention to the premise." in recreated.get(path).data
    assert submit(recreated, path + "/finish", {"revision": 2}, form="/study/").status_code == 302
    assert submit(recreated, path + "/resume", {"revision": 4}, form="/study/").status_code == 302
    assert len(rows(app, "SELECT * FROM study_session_segments WHERE session_id=%s", (sid,))) == 2
    with app.app_context():
        days = StudyAnalyticsService.daily(user_id, date(2026, 11, 29), date(2026, 11, 30), zone_for())
    assert [item.active_seconds for item in days.values()] == [1200, 1800]
    assert [item.completed_count for item in days.values()] == [0, 1]
    assert all(b"Read slowly" in recreated.get(f"/calendar/?date=2026-11-{day}").data for day in (29, 30))

    correction = {"revision": 4, "timezone": "Asia/Manila", "title": "Read slowly",
                  "trim_at": "2026-11-30T00:30:00", "reflection": "Corrected reflection"}
    assert submit(recreated, path + "/edit", correction).location == path
    assert b"00:40:00" in recreated.get(path).data
    assert submit(recreated, path + "/delete", {"revision": 5, "confirm": "yes"}, form=path).status_code == 302
    assert recreated.get(path).status_code == 404
    assert not rows(app, "SELECT * FROM study_session_segments WHERE session_id=%s", (sid,))


def test_concurrent_start_database_backstops_and_terminal_states(app, monkeypatch):
    client, account = learner(app)
    now = datetime(2026, 11, 30, 3)
    instant = clock(monkeypatch, now)
    user_id = rows(app, "SELECT user_id FROM users WHERE username=%s", (account["username"],))[0]["user_id"]
    barrier = Barrier(2)

    def start():
        with app.app_context():
            form = {"title": "Concurrent reading", "submission": study_service.StudyService.start_token(user_id)}
            barrier.wait(timeout=10)
            try:
                return study_service.StudyService.create(user_id, form)
            except ValueError as error:
                return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: start(), range(2)))
    session_id, = [result for result in results if type(result) is int]
    assert sum("Finish or cancel" in item for item in results if isinstance(item, str)) == 1
    with app.app_context(), get_db().cursor() as cursor:
        with pytest.raises(IntegrityError):
            cursor.execute("INSERT INTO study_sessions (user_id,title,started_at) VALUES (%s,'Second active',%s)",
                           (user_id, now))
        get_db().rollback()
        with pytest.raises(IntegrityError):
            cursor.execute("INSERT INTO study_session_segments (session_id,started_at) VALUES (%s,%s)",
                           (session_id, now))
        get_db().rollback()
    path = f"/study/{session_id}"
    instant[0] += timedelta(seconds=40)
    assert submit(client, path + "/pause", {"revision": 0}, form="/study/").status_code == 302
    instant[0] += timedelta(minutes=5)
    assert submit(client, path + "/finish", {"revision": 1}, form="/study/").location == path
    assert b"00:00:40" in client.get(path).data
    fields = signed_form(client, "/study/") | {"title": "Cancelled reading"}
    assert client.post("/study/start", data=fields).status_code == 302
    active, = rows(app, "SELECT session_id FROM study_sessions WHERE user_id=%s AND active_slot=%s", (user_id, user_id))
    path = f"/study/{active['session_id']}"
    instant[0] += timedelta(seconds=30)
    assert submit(client, path + "/cancel", {"revision": 0}, form="/study/").status_code == 400
    assert submit(client, path + "/cancel", {"revision": 0, "confirm": "yes"}, form="/study/").location == path
    assert b"Cancelled" in client.get("/study/history").data
    assert b"Cancelled reading" not in client.get("/calendar/?date=2026-11-30").data
    with app.app_context():
        totals = StudyAnalyticsService.daily(user_id, date(2026, 11, 30), date(2026, 11, 30), zone_for())
    assert totals[date(2026, 11, 30)].active_seconds == 40


def test_manual_study_associations_overlap_and_calendar_sources(app, monkeypatch):
    clock(monkeypatch, datetime(2026, 11, 30, 5, 0))
    owner, credentials = learner(app)
    other, _ = learner(app)
    user_id = rows(app, "SELECT user_id FROM users WHERE username=%s", (credentials["username"],))[0]["user_id"]
    for name in ("Ethics subject", "Logic subject"):
        assert submit(owner, "/subjects/create", {"name": name, "color": "#5C6146"}).status_code == 302
    subjects = rows(app, "SELECT subject_id FROM subjects WHERE user_id=%s ORDER BY subject_id", (user_id,))
    ethics, logic = [row["subject_id"] for row in subjects]
    archive = folder(owner, "Ethics sources", subject_id=ethics).rsplit("/", 1)[1]
    forbidden = folder(other, "Someone else's archive").rsplit("/", 1)[1]
    path = "/study/manual"
    fields = signed_form(owner, path) | {
        "timezone": "Asia/Manila", "title": "Manual ethics reading", "archive_id": archive,
        "started_at": "2026-11-29T23:50", "ended_at": "2026-11-30T00:10", "reflection": "Read chapter two.",
    }
    assert owner.post(path, data=fields | {"subject_id": logic}).status_code == 400
    assert owner.post(path, data=fields | {"archive_id": forbidden}).status_code == 400
    assert owner.post(path, data=fields | {"ended_at": "2026-12-01T00:00"}).status_code == 400
    saved = owner.post(path, data=fields).location
    assert saved and owner.post(path, data=fields).location == saved
    assert owner.post(path, data=fields | signed_form(owner, path)).status_code == 400
    assert b"Ethics subject" in owner.get(saved).data
    assert b"Read chapter two." in owner.get(saved).data
    edit = {k: v for k, v in fields.items() if k not in {"submission", "csrf_token"}}
    assert submit(owner, saved + "/edit", edit | {"revision": 0, "ended_at": "2026-11-30T00:20"}).location == saved
    with app.app_context():
        days = StudyAnalyticsService.daily(user_id, date(2026, 11, 29), date(2026, 11, 30), zone_for())
    assert StudyAnalyticsService.summarize(days)["subjects"][ethics]["seconds"] == 1800
    assert days[date(2026, 11, 30)].archives[int(archive)]["seconds"] == 1200

    task_data = {"title": "Submit ethics assignment", "priority": "High", "status": "Pending", "due_date": "2026-11-30"}
    assert submit(owner, "/tasks/create", task_data).status_code == 302
    task, = rows(app, "SELECT task_id FROM tasks WHERE user_id=%s", (user_id,))
    task_id = task["task_id"]
    nov = "/calendar/?date=2026-11-30"
    assert b"Submit ethics assignment" in owner.get(nov).data
    assert submit(owner, f"/tasks/{task_id}/edit", task_data | {"due_date": "2026-12-01"}).status_code == 302
    assert submit(owner, f"/tasks/{task_id}/status", {"status": "Completed"}, form="/tasks/").status_code == 302
    def agenda(path):
        return owner.get(path).data.split(b'aria-label="Selected date agenda"', 1)[1].split(b'</section>', 1)[0]

    assert b"Submit ethics assignment" not in agenda(nov)
    dec = "/calendar/?date=2026-12-01"
    assert b"High priority" in agenda(dec) and b"Completed" in agenda(dec)
    assert b"Next month" in owner.get(nov).data
    assert b"Manual ethics reading" not in other.get(nov).data

    create_event = "/calendar/create"
    event_data = {"timezone": "Asia/Manila", "event_type": "Reminder", "title": "Plan next reading",
                  "is_all_day": "yes", "start_date": "2026-11-30", "end_date": "2026-12-01",
                  "reminder_at": "2026-11-30T10:00", "color": "#674a13", "task_id": task_id}
    assert submit(owner, create_event, event_data | {"end_date": "2026-11-29"}).status_code == 400
    event = submit(owner, create_event, event_data).location
    assert event is not None and other.get(event).status_code == 404
    assert b"Related task" in owner.get(event).data
    assert b"Plan next reading" in owner.get(nov).data and b"Plan next reading" in owner.get(dec).data
    assert b"Dismiss reminder" in owner.get(nov).data
    assert submit(other, event + "/dismiss", form="/calendar/create").status_code == 404
    assert submit(owner, event + "/dismiss", form=event).location == event
    assert b"Dismiss reminder" not in owner.get(nov).data
    assert submit(owner, event + "/complete", form=event).location == event
    assert b"Completed" in owner.get(event).data
    assert submit(owner, event + "/edit", event_data | {"title": "Updated reminder"}).location == event
    assert b"Updated reminder" in owner.get(event).data

    timed_data = {"timezone": "Asia/Manila", "event_type": "Appointment", "title": "Early lecture",
                  "start_at": "2026-11-30T01:00", "end_at": "2026-11-30T02:00", "color": "#674a13"}
    timed = submit(owner, create_event, timed_data).location
    assert timed and b"Early lecture" in owner.get(nov).data
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("UPDATE users SET study_timezone='America/New_York' WHERE user_id=%s",
                       (rows(app, "SELECT user_id FROM calendar_events WHERE title='Early lecture'")[0]["user_id"],))
        get_db().commit()
    assert owner.get("/study/").data.find(b"Save timezone") == -1
    assert b"Early lecture" in agenda(nov)
    assert b"Early lecture" not in agenda("/calendar/?view=day&date=2026-11-29")
    assert b"Updated reminder" in owner.get(nov).data
    assert submit(owner, f"/tasks/{task_id}/delete", form=f"/tasks/{task_id}/edit").status_code == 302
    assert b"Related task" not in owner.get(event).data
    assert submit(owner, event + "/delete", {"confirm": "yes"}, form=event).status_code == 302
    assert owner.get(event).status_code == 404


def test_dst_local_parser_rejects_skipped_and_ambiguous_times():
    zone = zone_for("America/New_York")
    assert parse_local("2026-07-01T12:00", zone) == datetime(2026, 7, 1, 16)
    for local in ("2026-03-08T02:30", "2026-11-01T01:30"):
        with pytest.raises(ValueError, match="clock change"):
            parse_local(local, zone)
