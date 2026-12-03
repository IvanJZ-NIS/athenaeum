from datetime import date, datetime, timedelta
from uuid import uuid4

from werkzeug.security import generate_password_hash

from app.database import get_db
from app.services.auth_service import AuthService
from app.services.planner_time import zone_for
from app.services.remember_service import COOKIE_NAME, RememberService
from app.services.study_analytics_service import StudyAnalyticsService
from test_archive_workflows import folder
from test_mysql_workflows import app, login, register, rows, submit
from test_study_planner import clock, signed_form


def setup_learner(app):
    client = app.test_client()
    account = register(client)
    assert login(client, account).status_code == 302
    user, = rows(app, "SELECT user_id FROM users WHERE username=%s", (account["username"],))
    return client, account, user["user_id"]


def update(app, statement, params):
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute(statement, params)
        get_db().commit()


def remembered(client, account, *, by_email=False):
    response = submit(client, "/auth/login", {"identifier": account["email" if by_email else "username"],
                      "password": account["password"], "remember": "yes"})
    assert response.location == "/dashboard"
    cookie = client.get_cookie(COOKIE_NAME)
    assert cookie and cookie.http_only and cookie.same_site == "Lax"
    assert cookie.max_age == client.application.config["REMEMBER_ME_DAYS"] * 86400
    return cookie.value


def test_remember_restore_rotation_expiry_and_logout(app):
    client, account, user_id = setup_learner(app)
    login_page = client.get("/auth/login")
    assert b'autocomplete="username"' in login_page.data
    assert b'autocomplete="current-password"' in login_page.data
    assert b"Remember me on this device" in login_page.data
    assert client.get("/auth/register").data.count(b'autocomplete="new-password"') == 2
    token = remembered(client, account, by_email=True)
    stored, = rows(app, "SELECT token_hash FROM remember_tokens WHERE user_id=%s", (user_id,))
    assert stored["token_hash"] == RememberService.digest(token)
    assert bytes(stored["token_hash"]) != token.encode("ascii")

    reopened = app.test_client()
    reopened.set_cookie(COOKIE_NAME, token)
    assert reopened.get("/dashboard").status_code == 200
    replacement = remembered(reopened, account)
    assert replacement != token
    stale = app.test_client()
    stale.set_cookie(COOKIE_NAME, token)
    assert stale.get("/dashboard").location == "/auth/login"
    token = remembered(client, account)
    assert submit(client, "/auth/forget-devices", form="/auth/settings").location == "/auth/settings"
    stale.set_cookie(COOKIE_NAME, token)
    assert stale.get("/dashboard").location == "/auth/login"

    assert submit(reopened, "/auth/logout", form="/auth/profile").location == "/auth/login"
    assert not rows(app, "SELECT token_hash FROM remember_tokens WHERE user_id=%s", (user_id,))
    reopened.set_cookie(COOKIE_NAME, replacement)
    assert reopened.get("/dashboard").location == "/auth/login"

    token = remembered(client, account)
    update(app, "UPDATE remember_tokens SET expires_at=UTC_TIMESTAMP() WHERE user_id=%s", (user_id,))
    stale.set_cookie(COOKIE_NAME, token)
    assert stale.get("/dashboard").location == "/auth/login"


def test_remember_rejects_account_changes_and_administrators(app):
    client, account, user_id = setup_learner(app)
    token = remembered(client, account)
    reopened = app.test_client()
    reopened.set_cookie(COOKIE_NAME, token)
    assert reopened.get("/auth/settings").location == "/auth/profile#preferences"
    assert reopened.get("/auth/profile").status_code == 200
    update(app, "UPDATE users SET is_active=FALSE WHERE user_id=%s", (user_id,))
    assert reopened.get("/auth/settings").location == "/auth/login"
    update(app, "UPDATE users SET is_active=TRUE WHERE user_id=%s", (user_id,))
    reopened.set_cookie(COOKIE_NAME, token)
    assert reopened.get("/auth/settings").location == "/auth/login"

    token = remembered(client, account)
    update(app, "UPDATE users SET password_hash=%s WHERE user_id=%s",
           (generate_password_hash("a different long test password"), user_id))
    reopened.set_cookie(COOKIE_NAME, token)
    assert reopened.get("/auth/settings").location == "/auth/login"

    admin = app.test_client()
    name = "admin_" + uuid4().hex
    password = "synthetic administrative password"
    with app.app_context():
        admin_id = AuthService.provision_admin(name, "Test admin", name + "@example.com", password, password)
    response = submit(admin, "/auth/login", {"identifier": name, "password": password, "remember": "yes"})
    assert response.location == "/admin/dashboard"
    assert admin.get_cookie(COOKIE_NAME) is None
    assert not rows(app, "SELECT token_hash FROM remember_tokens WHERE user_id=%s", (admin_id,))
    assert admin.get("/planner/").status_code == 403


def test_archive_classifications_timer_snapshot_and_planner(app, monkeypatch):
    instant = clock(monkeypatch, datetime(2026, 11, 30, 4))
    owner, _, user_id = setup_learner(app)
    other, _, foreign_user = setup_learner(app)
    assert owner.get("/subjects/").location == "/archives/labels"
    assert owner.get("/tasks/").location == "/calendar/?type=task"
    for name, color in (("Programming", "#674A13"), ("Philosophy", "#5C6146")):
        assert submit(owner, "/subjects/create", {"name": name, "color": color}).status_code == 302
    assert submit(other, "/subjects/create", {"name": "Private label", "color": "#5C6146"}).status_code == 302
    programming, philosophy = [item["subject_id"] for item in rows(
        app, "SELECT subject_id FROM subjects WHERE user_id=%s ORDER BY subject_id", (user_id,)
    )]
    foreign_label, = rows(app, "SELECT subject_id FROM subjects WHERE user_id=%s", (foreign_user,))
    foreign = folder(other, "Private archive")
    path = folder(owner, "Logic notebooks", subject_id=programming)
    archive_id = int(path.rsplit("/", 1)[1])
    form = {"name": "Logic notebooks", "color": "#5E2819", "subject_id": programming, "edit_labels": "yes"}
    assert submit(owner, path + "/edit", form | {"label_id": foreign_label["subject_id"]}).status_code == 400
    assert submit(owner, path + "/edit", form | {"label_id": [programming, philosophy]}).location == path
    reused = submit(owner, "/archives/create", {"name": "Other reading", "color": "#5C6146",
                    "edit_labels": "yes", "label_id": philosophy}).location
    assert reused
    assert b"Programming" in owner.get(path).data and b"Philosophy" in owner.get(path).data
    assert b"Logic notebooks" in owner.get(f"/archives/?label_id={philosophy}").data
    assert b"Other reading" in owner.get(f"/archives/?label_id={philosophy}").data
    assert b"Other reading" not in owner.get(f"/archives/?label_id={programming}").data
    assert other.get(f"/archives/?label_id={programming}").status_code == 404
    assert b"Private label" not in owner.get("/archives/labels").data
    assert b"Philosophy" not in owner.get("/archives/labels?q=Program").data

    study = path + "/study"
    forced = f"/study/archive/{archive_id}/start"
    data = signed_form(owner, study) | {"title": "Read logic notes"}
    assert owner.post(forced, data=data).location == study
    assert b'Read logic notes' in owner.get("/study/").data
    assert owner.get(path + "/notes").status_code == 200
    assert other.get(study).status_code == 404
    assert submit(other, forced, form="/study/").status_code == 404
    session, = rows(app, "SELECT session_id,archive_id FROM study_sessions WHERE user_id=%s", (user_id,))
    assert session["archive_id"] == archive_id
    timer = f"/study/{session['session_id']}"
    instant[0] += timedelta(minutes=45)
    assert submit(owner, timer + "/finish", {"revision": 0}, form=study).location == timer
    assert submit(owner, timer + "/reflection", {"revision": 1, "reflection": "Check argument validity."},
                  form=timer).location == timer + "#session-reflection"
    assert submit(owner, path + "/edit", form | {"label_id": programming}).location == path
    assert b"Recorded classifications" in owner.get(timer).data and b"Philosophy" in owner.get(timer).data
    with app.app_context():
        series = StudyAnalyticsService.daily(user_id, date(2026, 11, 30), date(2026, 11, 30), zone_for())
    day = series[date(2026, 11, 30)]
    assert day.active_seconds == day.labels[philosophy]["seconds"] == day.labels[programming]["seconds"] == 2700
    assert b"Read logic notes" in owner.get(f"/planner/?date=2026-11-30&label_id={philosophy}").data

    scope = path + "/planner?date=2026-11-30"
    assert b"Read logic notes" in owner.get(scope).data
    assert b"Scheduled Study" in owner.get(f"/calendar/new?archive_id={archive_id}").data
    assert owner.get(f"/calendar/new?archive_id={foreign.rsplit('/', 1)[1]}").status_code == 404
    assert submit(owner, "/tasks/create", {"title": "Undated reading assignment", "priority": "Medium",
                  "archive_id": archive_id}).status_code == 302
    event = submit(owner, "/calendar/create", {"timezone": "Asia/Manila", "event_type": "Scheduled Study",
                   "title": "Logic workshop", "start_at": "2026-11-30T16:00", "color": "#5C6146",
                   "archive_id": archive_id})
    assert event.status_code == 302 and other.get(event.location).status_code == 404
    assert b"Undated reading assignment" in owner.get(scope).data
    assert b"New entry" in owner.get("/planner/").data
    assert b"Logic workshop" in owner.get(scope).data
    assert b"Undated reading assignment" in owner.get(f"/planner/?type=task&label_id={programming}").data
    assert b"Logic workshop" not in owner.get(f"/planner/?type=task&archive_id={archive_id}").data
    assert b"Undated reading assignment" not in owner.get(reused + "/planner").data
    assert b"Logic workshop" not in other.get("/planner/").data
    assert len(rows(app, "SELECT event_id FROM calendar_events WHERE user_id=%s", (user_id,))) == 1
