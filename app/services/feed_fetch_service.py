import http.client
import ipaddress
import socket
import ssl
from threading import Event, Timer
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urlsplit, urlunsplit

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


# Automatic requests require an exact canonical URL, even if a database row changes.
APPROVED_FEEDS = {
    "nasa-news": "https://www.nasa.gov/news-release/feed/",
    "python-insider": "https://blog.python.org/rss.xml",
}
MAX_BYTES = 512 * 1024
MAX_ENTRIES = 30
TIMEOUT = 4
ATOM = "{http://www.w3.org/2005/Atom}"


class FeedError(ValueError):
    pass


def safe_link(value):
    """Validate an HTTPS navigation link. Manual bookmarks never reach the fetcher."""
    value = (value or "").strip()
    if not value or len(value) > 2048 or any(c.isspace() or ord(c) < 32 or c == "\\" for c in value):
        raise ValueError("Enter a valid HTTPS link.")
    try:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or "@" in url.netloc or url.port not in (None, 443):
            raise ValueError
        host = url.hostname.rstrip(".").encode("idna").decode("ascii")
        if not host or "." not in host or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
            raise ValueError
        if all(c in "0123456789." for c in host) and not ipaddress.ip_address(host).is_global:
            raise ValueError
        if any(not (c.isascii() and (c.isalnum() or c in ".-")) for c in host):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("Enter a valid public HTTPS link.") from None
    return urlunsplit(("https", host.lower(), url.path or "/", url.query, ""))


def public_address(host):
    """Validate every answer, then return a numeric address to pin the TLS connection."""
    results = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in results]
    if not addresses or any(
        not address.is_global or address.is_multicast or address.is_reserved
        or getattr(address, "ipv4_mapped", None) or getattr(address, "scope_id", None)
        for address in addresses
    ):
        raise FeedError("Feed resolved to a prohibited network address.")
    return str(next((address for address in addresses if address.version == 4), addresses[0]))


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=TIMEOUT, context=ssl.create_default_context())
        self.address = address
        self.connected = None
        self.interrupted = Event()

    def connect(self):
        raw = socket.create_connection((self.address, 443), timeout=self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host, do_handshake_on_connect=False)
            self.connected = self.sock
            if self.interrupted.is_set():
                raise FeedError("The publisher did not respond in time.")
            self.sock.do_handshake()
        except BaseException:
            raw.close()
            raise

    def interrupt(self):
        self.interrupted.set()
        if self.connected is not None:
            try:
                self.connected.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in ("br", "p", "div", "li") and not self.hidden:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_text(value):
    parser = PlainText()
    parser.feed(value or "")
    parser.close()
    return " ".join("".join(parser.parts).split())


def publication_date(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            result = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if not result.tzinfo or result.year < 1900 or result.year > 9998:
        return None
    try:
        return result.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)
    except (OverflowError, ValueError):
        return None


def parse_entries(payload, *, allow_excerpt=False):
    try:
        root = ElementTree.fromstring(payload, forbid_dtd=True)
    except (ElementTree.ParseError, DefusedXmlException, ValueError):
        raise FeedError("The source returned invalid feed XML.") from None
    if root.tag == "rss":
        elements = root.findall("./channel/item")
        ns = ""
    elif root.tag == ATOM + "feed":
        elements = root.findall(ATOM + "entry")
        ns = ATOM
    else:
        raise FeedError("The source did not return RSS 2.0 or Atom.")
    articles = {}
    for entry in elements[:MAX_ENTRIES]:
        links = entry.findall(ATOM + "link") if ns else ()
        raw_url = (next((link.get("href") for link in links if link.get("rel", "alternate") == "alternate"), None)
                   if ns else entry.findtext("link"))
        try:
            url = safe_link(raw_url)
        except ValueError:
            continue
        title = plain_text(entry.findtext(ns + "title"))[:250]
        if not title:
            continue
        published = publication_date(entry.findtext(ATOM + "published") if ns else entry.findtext("pubDate"))
        summary = entry.findtext(ATOM + "summary" if ns else "description")
        excerpt = (plain_text(summary)[:280] or None) if allow_excerpt else None
        host = urlsplit(url).hostname
        content_type = "Video" if host in ("youtube.com", "www.youtube.com", "youtu.be") else "Article"
        key = sha256(url.encode("utf-8")).digest()
        articles.setdefault(key, (key, title, url, excerpt, content_type, published))
    if not articles:
        raise FeedError("The feed did not contain a usable article.")
    return list(articles.values())


@dataclass(frozen=True)
class FeedResult:
    articles: list | None
    etag: str | None
    last_modified: str | None


def clean_validator(value):
    return value if value and len(value) <= 255 and all(32 <= ord(c) <= 126 for c in value) else None


class FeedFetchService:
    @staticmethod
    def fetch(source):
        url = source["feed_url"]
        if APPROVED_FEEDS.get(source["source_key"]) != url:
            raise FeedError("Automatic retrieval is available for approved feeds only.")
        origin = urlsplit(url)
        headers = {"User-Agent": "Athenaeum/1.0 (educational RSS reader)",
                   "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
                   "Accept-Encoding": "identity", "Connection": "close"}
        for field, header in (("etag", "If-None-Match"), ("last_modified", "If-Modified-Since")):
            value = clean_validator(source.get(field))
            if value:
                headers[header] = value

        try:
            address = public_address(origin.hostname)
            deadline = monotonic() + TIMEOUT
            client = PinnedHTTPSConnection(origin.hostname, address)
            watchdog = Timer(TIMEOUT, client.interrupt)
            watchdog.daemon = True
            watchdog.start()
            try:
                client.request("GET", origin.path, headers=headers)
                response = client.getresponse()
                etag = clean_validator(response.getheader("ETag"))
                modified = clean_validator(response.getheader("Last-Modified"))
                if response.status == 304:
                    return FeedResult(None, etag or source.get("etag"), modified or source.get("last_modified"))
                if response.status != 200 or response.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise FeedError("The publisher did not deliver a supported response.")
                length = response.getheader("Content-Length")
                if length is not None and (not length.isdecimal() or int(length) > MAX_BYTES):
                    raise FeedError("The feed exceeds the size limit.")
                payload = bytearray()
                while True:
                    if monotonic() >= deadline:
                        raise FeedError("The publisher did not respond in time.")
                    part = response.read1(min(16384, MAX_BYTES + 1 - len(payload)))
                    if not part:
                        break
                    payload.extend(part)
                    if len(payload) > MAX_BYTES:
                        raise FeedError("The feed exceeds the size limit.")
                if client.interrupted.is_set() or (length is not None and len(payload) != int(length)):
                    raise FeedError("The publisher returned an incomplete response.")
            finally:
                watchdog.cancel()
                client.close()
        except (OSError, http.client.HTTPException, ValueError) as error:
            if isinstance(error, FeedError):
                raise
            raise FeedError("The publisher could not be reached.") from None

        # The current registry permits headline, date, and link display only.
        return FeedResult(parse_entries(bytes(payload)), etag, modified)
