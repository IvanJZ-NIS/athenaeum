from datetime import timedelta

from app.database import get_db
from app.repositories.study_repositories import learner_transaction
from app.repositories.study_repository import has_column, select, write


class NewsRepository:
    @staticmethod
    def ready():
        return select("""
            SELECT COUNT(*) AS total FROM information_schema.tables WHERE table_schema=DATABASE()
            AND table_name IN ('news_sources','user_news_sources','news_items','news_bookmarks')
        """, one=True)["total"] == 4

    @staticmethod
    def sources(user_id):
        return select("""
            SELECT s.*, COALESCE(p.is_enabled, FALSE) AS enabled
            FROM news_sources s LEFT JOIN user_news_sources p ON p.source_id=s.source_id AND p.user_id=%s
            WHERE s.is_active=TRUE ORDER BY s.category,s.name,s.source_id
        """, (user_id,))

    @staticmethod
    def items(user_id, approved_ids, *, source_id=None, category="", limit=16):
        if not approved_ids:
            return []
        sql = """
            SELECT i.title,i.url,i.excerpt,i.content_type,i.published_at,
                   s.name,s.category,s.source_id
            FROM user_news_sources p JOIN news_sources s USING (source_id) JOIN news_items i USING (source_id)
            WHERE p.user_id=%s AND p.is_enabled=TRUE AND s.is_active=TRUE
        """
        sql += " AND s.source_id IN (" + ", ".join(["%s"] * len(approved_ids)) + ")"
        params = [user_id, *approved_ids]
        if source_id is not None:
            sql += " AND s.source_id=%s"
            params.append(source_id)
        if category:
            sql += " AND s.category=%s"
            params.append(category)
        return select(sql + " ORDER BY i.published_at DESC,i.item_id DESC LIMIT %s", (*params, limit))

    @staticmethod
    def featured_candidates(user_id, approved_ids, *, source_id=None, category=""):
        if not approved_ids:
            return []
        placeholders = ", ".join(["%s"] * len(approved_ids))
        return select(f"""
            WITH candidates AS (
                SELECT i.item_id,i.title,i.url,i.excerpt,i.content_type,i.published_at,
                    s.name,s.category,s.source_id,b.bookmark_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY s.source_id ORDER BY i.published_at DESC,i.item_id DESC
                    ) AS latest
                FROM user_news_sources p JOIN news_sources s USING (source_id)
                JOIN news_items i USING (source_id)
                LEFT JOIN news_bookmarks b ON b.user_id=p.user_id AND b.url_key=i.entry_key
                WHERE p.user_id=%s AND p.is_enabled=TRUE AND s.is_active=TRUE
                    AND s.source_id IN ({placeholders})
                    AND (%s IS NULL OR s.source_id=%s) AND (%s='' OR s.category=%s)
                    AND (i.published_at IS NULL OR i.published_at<=UTC_TIMESTAMP())
            )
            SELECT * FROM candidates WHERE latest<=%s ORDER BY published_at DESC,item_id DESC
        """, (user_id, *approved_ids, source_id, source_id, category, category, max(30, len(approved_ids))))

    @staticmethod
    def followed_item(user_id, item_id):
        return select("""
            SELECT i.title,i.url,s.source_key,s.feed_url,s.category
            FROM user_news_sources p JOIN news_sources s USING (source_id)
            JOIN news_items i USING (source_id)
            WHERE p.user_id=%s AND p.is_enabled=TRUE AND s.is_active=TRUE AND i.item_id=%s
                AND (i.published_at IS NULL OR i.published_at<=UTC_TIMESTAMP())
        """, (user_id, item_id), one=True)

    @staticmethod
    def subscribe(user_id, source_id, enabled):
        with learner_transaction(user_id):
            if not select("SELECT source_id FROM news_sources WHERE source_id=%s AND is_active=TRUE",
                          (source_id,), one=True):
                return False
            write("""
                INSERT INTO user_news_sources (user_id,source_id,is_enabled) VALUES (%s,%s,%s)
                ON DUPLICATE KEY UPDATE is_enabled=%s
            """, (user_id, source_id, enabled, enabled))
            return True

    @staticmethod
    def bookmarks(user_id, limit=50):
        category = "category" if has_column("news_bookmarks", "category") else "NULL AS category"
        return select(f"""
            SELECT bookmark_id,title,url,created_at,{category} FROM news_bookmarks
            WHERE user_id=%s ORDER BY created_at DESC,bookmark_id DESC LIMIT %s
        """, (user_id, limit))

    @staticmethod
    def save_bookmark(user_id, title, url, key, category=None):
        with learner_transaction(user_id):
            existing = select("SELECT 1 FROM news_bookmarks WHERE user_id=%s AND url_key=%s", (user_id, key), one=True)
            if not existing and select("SELECT COUNT(*) AS total FROM news_bookmarks WHERE user_id=%s",
                                       (user_id,), one=True)["total"] >= 50:
                raise ValueError("Remove a bookmark before adding another. You can keep up to 50.")
            write("""
                INSERT INTO news_bookmarks (user_id,title,url,url_key) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE title=%s
            """, (user_id, title, url, key, title))
            if category and has_column("news_bookmarks", "category"):
                write("UPDATE news_bookmarks SET category=COALESCE(category,%s) WHERE user_id=%s AND url_key=%s",
                      (category, user_id, key))

    @staticmethod
    def categorize(user_id, bookmark_id, category):
        with learner_transaction(user_id):
            if not select("SELECT 1 FROM news_bookmarks WHERE user_id=%s AND bookmark_id=%s",
                          (user_id, bookmark_id), one=True):
                return False
            write("UPDATE news_bookmarks SET category=%s WHERE user_id=%s AND bookmark_id=%s",
                  (category, user_id, bookmark_id))
            return True

    @staticmethod
    def delete_bookmark(user_id, bookmark_id):
        with learner_transaction(user_id):
            with get_db().cursor() as cursor:
                cursor.execute("DELETE FROM news_bookmarks WHERE user_id=%s AND bookmark_id=%s",
                               (user_id, bookmark_id))
                return cursor.rowcount == 1

    @classmethod
    def begin_refresh(cls, user_id, now):
        with learner_transaction(user_id):
            sources = [row for row in cls.sources(user_id) if row["enabled"]]
            if not sources:
                raise ValueError("Follow a source before refreshing The Agora.")
            previous = select("SELECT MAX(last_requested_at) AS latest FROM user_news_sources WHERE user_id=%s",
                              (user_id,), one=True)["latest"]
            if previous and previous > now - timedelta(minutes=1):
                raise ValueError("The Agora can be refreshed once a minute.")
            write("UPDATE user_news_sources SET last_requested_at=%s WHERE user_id=%s AND is_enabled=TRUE",
                  (now, user_id))
            return sources

    @staticmethod
    def claim_source(source_id, now):
        db = get_db()
        try:
            with db.cursor() as cursor:
                cursor.execute("""
                    UPDATE news_sources SET last_fetched_at=%s WHERE source_id=%s AND is_active=TRUE
                    AND (last_fetched_at IS NULL
                         OR (last_fetched_at <= %s AND (last_successful_fetch_at IS NULL
                             OR last_successful_fetch_at < last_fetched_at))
                         OR last_fetched_at <= %s)
                """, (now, source_id, now - timedelta(minutes=1), now - timedelta(minutes=15)))
                claimed = cursor.rowcount == 1
            db.commit()
            return claimed
        except Exception:
            db.rollback()
            raise

    @staticmethod
    def publish(source_id, claimed_at, articles, etag, last_modified, now):
        db = get_db()
        try:
            source = select("SELECT last_fetched_at FROM news_sources WHERE source_id=%s FOR UPDATE",
                            (source_id,), one=True)
            if not source or source["last_fetched_at"] != claimed_at:
                db.rollback()
                return
            if articles is not None:
                with db.cursor() as cursor:
                    cursor.executemany("""
                        INSERT INTO news_items (source_id,entry_key,title,url,excerpt,content_type,published_at,fetched_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) AS incoming
                        ON DUPLICATE KEY UPDATE title=incoming.title, excerpt=incoming.excerpt,
                            content_type=incoming.content_type, published_at=incoming.published_at,
                            fetched_at=incoming.fetched_at
                    """, [(source_id, *item, now) for item in articles])
            write("""
                UPDATE news_sources SET last_successful_fetch_at=%s,etag=%s,last_modified=%s
                WHERE source_id=%s
            """, (now, etag, last_modified, source_id))
            db.commit()
        except Exception:
            db.rollback()
            raise
