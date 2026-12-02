from datetime import datetime
import socket

import pytest

from app.database import get_db
from app.services import feed_fetch_service
from app.services.feed_fetch_service import FeedError, FeedFetchService, FeedResult, parse_entries, public_address, safe_link
from test_mysql_workflows import app, login, register, rows, submit


RSS = b'''<rss version="2.0"><channel>
<item><title>Learning &lt;b&gt;Python&lt;/b&gt;</title><link>https://example.com/tutorial#intro</link>
<description>&lt;p&gt;An introduction.&lt;/p&gt;&lt;script&gt;bad()&lt;/script&gt;</description>
<pubDate>Tue, 01 Dec 2026 09:00:00 +0800</pubDate></item>
<item><title>Duplicate</title><link>https://example.com/tutorial</link></item>
<item><title>Unsafe</title><link>javascript:alert(1)</link></item></channel></rss>'''


def test_safe_bounded_parser_and_network_destinations(monkeypatch):
    entry, = parse_entries(RSS, allow_excerpt=True)
    assert entry[1:] == ("Learning Python", "https://example.com/tutorial", "An introduction.", "Article",
                         datetime(2026, 12, 1, 1))
    atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
    <title>Educational clip</title><link href="https://www.youtube.com/watch?v=demo"/>
    <published>2026-12-01T01:00:00Z</published></entry></feed>'''
    assert parse_entries(atom)[0][4] == "Video"
    assert parse_entries(RSS)[0][3] is None
    for malformed in (b"<html />", b"<rss>", b'<!DOCTYPE rss [<!ENTITY bad "x">]><rss/>'):
        with pytest.raises(FeedError):
            parse_entries(malformed)
    for bad in ("https://localhost/path", "https://127.0.0.1/", "https://example.com@private.local/",
                "https://example.com:5000/", "javascript:alert(1)", "https://safe.example\\bad"):
        with pytest.raises(ValueError):
            safe_link(bad)
    with pytest.raises(FeedError, match="approved"):
        FeedFetchService.fetch({"source_key": "python-insider", "feed_url": "https://example.com/rss"})
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.1.2", 443)),
    ])
    with pytest.raises(FeedError, match="prohibited"):
        public_address("blog.python.org")


def test_owner_preferences_shared_cache_and_failed_refresh(app, monkeypatch):
    client, other = app.test_client(), app.test_client()
    for learner in (client, other):
        assert login(learner, register(learner)).status_code == 302
    source, = rows(app, "SELECT source_id FROM news_sources WHERE source_key='python-insider'")
    source_id = source["source_id"]
    assert client.get("/agora/?q=Python").status_code == 200
    assert client.post(f"/agora/source/{source_id}", data={"enabled": "yes"}).status_code == 400
    assert submit(client, f"/agora/source/{source_id}", {"enabled": "yes"}, form="/agora/").status_code == 302
    assert b"Follow a source" in other.get("/dashboard").data

    def reset_cooldowns():
        with app.app_context(), get_db().cursor() as cursor:
            cursor.execute("UPDATE news_sources SET last_fetched_at=NULL WHERE source_id=%s", (source_id,))
            cursor.execute("UPDATE user_news_sources SET last_requested_at=NULL WHERE source_id=%s", (source_id,))
            get_db().commit()

    monkeypatch.setattr(FeedFetchService, "fetch", lambda source: FeedResult(parse_entries(RSS), '"cached"', None))
    reset_cooldowns()
    assert submit(client, "/agora/refresh", form="/agora/").status_code == 302
    data = client.get("/dashboard").data
    assert b"Learning Python" in data and b"Dec 01, 2026" in data
    filtered = client.get("/dashboard?category=Science").data
    assert b"Learning Python" not in filtered
    assert b"Learning Python" not in other.get("/dashboard").data
    assert submit(client, "/agora/refresh", form="/agora/").status_code == 302
    assert b"once a minute" in client.get("/dashboard").data
    reset_cooldowns()
    submit(client, "/agora/refresh", form="/agora/")
    assert len(rows(app, "SELECT item_id FROM news_items WHERE source_id=%s AND title='Learning Python'", (source_id,))) == 1

    def unavailable(source):
        raise FeedError("synthetic network failure")

    reset_cooldowns()
    monkeypatch.setattr(FeedFetchService, "fetch", unavailable)
    submit(client, "/agora/refresh", form="/agora/")
    data = client.get("/dashboard").data
    assert b"Cached headlines are still available" in data and b"Learning Python" in data

    submit(client, "/agora/bookmark", {"title": "Reading journal", "url": "https://example.com/journal"}, form="/agora/")
    record, = rows(app, "SELECT bookmark_id FROM news_bookmarks WHERE title='Reading journal'")
    assert b"Reading journal" in client.get("/agora/").data
    assert b"Reading journal" not in other.get("/agora/").data
    delete = f"/agora/bookmark/{record['bookmark_id']}/delete"
    assert submit(other, delete, form="/agora/").status_code == 404
    assert submit(client, delete, form="/agora/").status_code == 302
    assert submit(client, f"/agora/source/{source_id}", {"enabled": "no"}, form="/agora/").status_code == 302
    assert b"Learning Python" not in client.get("/dashboard").data


def test_conditional_fetch_and_redirect_refusal(monkeypatch):
    class Response:
        status = 304

        def getheader(self, key, default=None):
            return default

    requests = []

    class Connection:
        def __init__(self, host, address):
            assert host == "blog.python.org" and address == "8.8.8.8"

        def request(self, method, path, headers):
            requests.append((method, path, headers))

        def getresponse(self):
            return Response()

        def close(self):
            pass

        def interrupt(self):
            pass

    monkeypatch.setattr(feed_fetch_service, "public_address", lambda host: "8.8.8.8")
    monkeypatch.setattr(feed_fetch_service, "PinnedHTTPSConnection", Connection)
    source = {"source_key": "python-insider", "feed_url": "https://blog.python.org/rss.xml", "etag": '"revision"'}
    assert FeedFetchService.fetch(source) == FeedResult(None, '"revision"', None)
    assert requests[0][2]["If-None-Match"] == '"revision"'
    Response.status = 302
    with pytest.raises(FeedError, match="supported response"):
        FeedFetchService.fetch(source)
    assert [item[1] for item in requests] == ["/rss.xml", "/rss.xml"]
