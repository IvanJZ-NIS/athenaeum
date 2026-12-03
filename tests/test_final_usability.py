from datetime import date
from hashlib import sha256
from uuid import uuid4

from app.database import get_db
from app.services.calendar_service import CalendarService
from app.services.planner_time import zone_for
from test_mysql_workflows import app, csrf, login, register, rows, submit
from test_study_planner import signed_form


DIALOG = {"X-Athenaeum-Dialog": "1"}


def test_calendar_bounds_and_direct_selection(monkeypatch):
    monkeypatch.setattr(CalendarService, "items", staticmethod(
        lambda user_id, first, last, zone, filters: {first: [], last: []}
    ))
    zone = zone_for()
    assert CalendarService.period_date({"period": "2024-02"}, date(2023, 1, 1)) == date(2024, 2, 1)
    month = CalendarService.period(1, date(2024, 2, 29), zone)
    assert date(2024, 2, 29) in month["weeks"][-1]
    assert month["following"] == date(2024, 3, 1)
    week = CalendarService.period(1, date(2025, 1, 1), zone, view="week")
    assert week["weeks"][0][0] == date(2024, 12, 30)
    assert week["weeks"][0][-1] == date(2025, 1, 5)
    assert week["following"] == date(2025, 1, 8)
    year = CalendarService.period(1, date(2024, 7, 5), zone, view="year")
    assert len(year["months"]) == 12 and year["previous"] == date(2023, 1, 1)
    assert CalendarService.period(1, date(9998, 12, 31), zone, view="day")["following"] is None


def test_modal_endpoints_preserve_input_and_use_existing_writes(app):
    client = app.test_client()
    account = register(client)
    login(client, account)
    token = csrf(client, "/archives/create")
    archive = {"csrf_token": token, "name": "Submitted folder", "color": "#5E2819", "custom_color": "broken"}
    assert b"data-entry-fragment" in client.get("/archives/create", headers=DIALOG).data
    invalid = client.post("/archives/create", data=archive, headers=DIALOG)
    assert invalid.status_code == 400
    assert b"Submitted folder" in invalid.data and b"hexadecimal color" in invalid.data
    saved = client.post("/archives/create", data=archive | {"custom_color": "#56664F"}, headers=DIALOG)
    assert saved.status_code == 204 and saved.headers["X-Athenaeum-Location"] == "/archives/"
    assert b"Submitted folder" in client.get("/archives/").data
    path = "/calendar/new?date=2024-02-29"
    picker = client.get(path, headers=DIALOG)
    assert b"data-entry-picker" in picker.data and b"Scheduled Study" in picker.data
    assert client.get(path + "&entry_type=task").location.startswith("/tasks/create")
    task = {"csrf_token": token, "title": "Leap-day assignment", "priority": "High", "due_date": "2024-02-29"}
    assert client.post("/tasks/create", data=task, headers=DIALOG).status_code == 204
    assert b"Leap-day assignment" in client.get("/planner/?view=day&period=2024-02-29").data
    assert b"February 2024" in client.get("/planner/?view=month&period=2024-02").data
    assert b"Feb 26" in client.get("/planner/?view=week&period=2024-02-29").data
    year = client.get("/planner/?view=year&period=2024")
    assert year.status_code == 200 and b"1 entry" in year.data
    assert client.post("/calendar/create", data={"title":"Forged"}, headers=DIALOG).status_code == 400

    manual = signed_form(client, "/study/manual") | {"title": "Past 45 minutes", "timezone": "Asia/Manila",
              "started_at": "2024-02-29T23:45", "ended_at": "2024-03-01T00:30"}
    assert client.post("/study/manual", data=manual, headers=DIALOG).status_code == 204
    assert client.post("/study/manual", data=manual, headers=DIALOG).status_code == 204
    result = rows(app, """SELECT started_at,active_seconds FROM study_sessions JOIN users USING(user_id)
                         WHERE users.username=%s AND title=%s""", (account["username"], manual["title"]))
    assert len(result) == 1 and result[0]["started_at"].hour == 15 and result[0]["active_seconds"] == 2700


def test_featured_save_survives_cache_removal(app, monkeypatch):
    from app.services.feed_fetch_service import APPROVED_FEEDS
    from app.services.news_service import NewsService

    monkeypatch.setattr(NewsService, "refresh_source", lambda source: 0)
    client, other = app.test_client(), app.test_client()
    for learner in (client, other):
        login(learner, register(learner))
    suffix = uuid4().hex
    source_key = "test-" + suffix
    feed_url = "https://example.com/feed/" + suffix
    monkeypatch.setitem(APPROVED_FEEDS, source_key, feed_url)
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("""INSERT INTO news_sources(source_key,name,source_type,website_url,feed_url,category)
                           VALUES (%s,'Test publisher','RSS','https://example.com',%s,'Science')""",
                       (source_key, feed_url))
        source_id = cursor.lastrowid
        get_db().commit()
    submit(client, f"/agora/source/{source_id}", {"enabled": "yes"}, form="/agora/")
    with app.app_context(), get_db().cursor() as cursor:
        for title, date_value, url in (("Older dispatch", "2026-11-30", "https://example.com/day77-old"),
                                       ("Newest dispatch", "2026-12-01", "https://example.com/day77-new")):
            cursor.execute("INSERT INTO news_items(source_id,entry_key,title,url,published_at) VALUES(%s,%s,%s,%s,%s)",
                           (source_id, sha256((url + suffix).encode()).digest(), title, url + suffix, date_value))
        item_id = cursor.lastrowid
        get_db().commit()

    desk = client.get("/dashboard").data
    assert b"Newest dispatch" in desk and b"Older dispatch" not in desk
    action = f"/agora/articles/{item_id}/save"
    assert other.post(action, data={"csrf_token":csrf(other, "/agora/")}).status_code == 404
    assert client.post(action).status_code == 400
    for _ in range(2):
        assert submit(client, action, form="/dashboard").status_code == 302
    bookmarked, = rows(app, "SELECT bookmark_id FROM news_bookmarks WHERE url=%s", ("https://example.com/day77-new" + suffix,))
    with app.app_context(), get_db().cursor() as cursor:
        cursor.execute("DELETE FROM news_items WHERE item_id=%s", (item_id,))
        get_db().commit()
    assert b"Older dispatch" in client.get("/dashboard").data
    assert b"Newest dispatch" in client.get("/agora/").data
    assert b"Newest dispatch" not in other.get("/agora/").data
    category_url = f"/agora/bookmark/{bookmarked['bookmark_id']}/category"
    assert b"Newest dispatch" in client.get("/agora/?reading_category=Science").data
    assert submit(other, category_url, {"category": "Science"}, form="/agora/").status_code == 404
    assert submit(client, category_url, {"category": ""}, form="/agora/").status_code == 302
    assert b"Newest dispatch" in client.get("/agora/?reading_category=_unclassified").data
    assert b"Newest dispatch" not in client.get("/agora/?reading_category=Science").data
    assert submit(client, f"/agora/bookmark/{bookmarked['bookmark_id']}/delete", form="/agora/").status_code == 302
    assert b"Newest dispatch" not in client.get("/agora/").data


def test_classification_dialog_reuses_owner_protected_actions(app):
    owner, other = app.test_client(), app.test_client()
    account = register(owner)
    login(owner, account)
    login(other, register(other))
    token = csrf(owner, "/subjects/create")
    fields = {"csrf_token": token, "name": "Field methods", "description": "Field notes", "color": "#5C6146"}
    listing = "/archives/labels"
    assert b'data-entry-title="Manage classifications"' in owner.get(listing, headers=DIALOG).data
    assert b"<h1>Archive classifications</h1>" in owner.get(listing).data
    assert owner.post("/subjects/create", data=fields, headers=DIALOG).status_code == 200
    duplicate = owner.post("/subjects/create", data=fields, headers=DIALOG)
    assert duplicate.status_code == 400 and b"Field notes" in duplicate.data
    assert b"Field methods" in owner.get(listing + "?q=methods", headers=DIALOG).data
    assert b"Field methods" not in owner.get(listing + "?q=unrelated", headers=DIALOG).data
    label, = rows(app, """
        SELECT subject_id FROM subjects JOIN users USING (user_id)
        WHERE username=%s AND name=%s
    """, (account["username"], fields["name"]))
    path = f"/subjects/{label['subject_id']}"
    assert other.get(path + "/edit", headers=DIALOG).status_code == 404
    assert owner.post(path + "/archive", headers=DIALOG).status_code == 400
    edited = owner.post(path + "/edit", data=fields | {"name": "Research methods"}, headers=DIALOG)
    assert edited.status_code == 200 and b"Research methods" in edited.data
    deactivated = owner.post(path + "/archive", data={"csrf_token": token}, headers=DIALOG)
    assert deactivated.status_code == 200 and b"Inactive" in deactivated.data
    restored = owner.post(path + "/restore", data={"csrf_token": token}, headers=DIALOG)
    assert restored.status_code == 200 and b"Classification restored" in restored.data
    assert b"Research methods" not in other.get(listing, headers=DIALOG).data
