from hashlib import sha256

from app.repositories.news_repository import NewsRepository
from app.repositories.study_repository import utc_now
from app.services.feed_fetch_service import FeedError, FeedFetchService, safe_link
from app.services.planner_time import text_field


class NewsService:
    @staticmethod
    def save_bookmark(user_id, title, raw_url):
        title = text_field(title, "Bookmark title", 150, required=True)
        url = safe_link(raw_url)
        NewsRepository.save_bookmark(user_id, title, url, sha256(url.encode("utf-8")).digest())

    @staticmethod
    def refresh(user_id):
        now = utc_now()
        updated = unavailable = 0
        for source in NewsRepository.begin_refresh(user_id, now):
            if not NewsRepository.claim_source(source["source_id"], now):
                continue
            try:
                result = FeedFetchService.fetch(source)
            except FeedError:
                unavailable += 1
                continue
            NewsRepository.publish(source["source_id"], now, result.articles, result.etag,
                                   result.last_modified, utc_now())
            updated += 1
        return updated, unavailable
