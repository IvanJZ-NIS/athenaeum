from hashlib import sha256

from app.repositories.news_repository import NewsRepository
from app.repositories.study_repository import utc_now
from app.services.feed_fetch_service import FeedError, FeedFetchService, safe_link
from app.services.planner_time import text_field


class NewsService:
    @staticmethod
    def featured(user_id, approved_ids, *, source_id=None, category=""):
        used_sources, used_urls = set(), set()
        featured = []
        for candidate in NewsRepository.featured_candidates(user_id, approved_ids, source_id=source_id, category=category):
            source = candidate["source_id"]
            if source in used_sources:
                continue
            try:
                url = safe_link(candidate["url"])
            except ValueError:
                continue
            if url in used_urls:
                continue
            used_sources.add(source)
            used_urls.add(url)
            featured.append(candidate | {"url": url})
        return featured

    @staticmethod
    def save_bookmark(user_id, title, raw_url, category=None):
        title = text_field(title, "Bookmark title", 150, required=True)
        url = safe_link(raw_url)
        NewsRepository.save_bookmark(user_id, title, url, sha256(url.encode("utf-8")).digest(), category)

    @staticmethod
    def refresh(user_id):
        now = utc_now()
        updated = unavailable = 0
        for source in NewsRepository.begin_refresh(user_id, now):
            try:
                updated += NewsService.refresh_source(source, now)
            except FeedError:
                unavailable += 1
        return updated, unavailable

    @staticmethod
    def refresh_source(source, now=None):
        now = now or utc_now()
        if not NewsRepository.claim_source(source["source_id"], now):
            return 0
        result = FeedFetchService.fetch(source)
        NewsRepository.publish(source["source_id"], now, result.articles, result.etag,
                               result.last_modified, utc_now())
        return 1
