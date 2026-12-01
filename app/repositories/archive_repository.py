from app.database import get_db
from app.models.archive import Archive
from app.repositories.classification_repository import ClassificationRepository


class ArchiveRepository:
    _ARCHIVES = """
        SELECT a.*, s.name AS subject_name, {study_counts}
            (SELECT COUNT(*) FROM notes n WHERE n.user_id=a.user_id AND n.archive_id=a.archive_id) AS note_count,
            (SELECT COUNT(*) FROM materials m WHERE m.user_id=a.user_id AND m.archive_id=a.archive_id) AS document_count,
            (SELECT COUNT(*) FROM document_summaries d JOIN materials m
             ON m.user_id=d.user_id AND m.material_id=d.material_id
             WHERE m.user_id=a.user_id AND m.archive_id=a.archive_id) AS summary_count
        FROM archives a LEFT JOIN subjects s ON s.user_id=a.user_id AND s.subject_id=a.subject_id
        WHERE a.user_id=%s
    """
    _STUDY_COUNTS = """
        (SELECT COUNT(*) FROM flashcards c JOIN flashcard_decks d USING (user_id, deck_id)
         WHERE d.user_id=a.user_id AND d.archive_id=a.archive_id) AS card_count,
        (SELECT COUNT(*) FROM quizzes q WHERE q.user_id=a.user_id AND q.archive_id=a.archive_id) AS quiz_count,
    """

    @staticmethod
    def is_ready():
        with get_db().cursor() as cursor:
            cursor.execute("""
                SELECT
                  (SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()
                   AND table_name IN ('archives', 'document_summaries')) = 2
                  AND
                  (SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE()
                   AND table_name IN ('notes', 'materials') AND column_name='archive_id' AND is_nullable='NO') = 2
            """)
            return bool(cursor.fetchone()[0])

    @staticmethod
    def find_all(user_id, *, search="", archived=False, limit=None, include_study=False, label_id=None):
        counts = ArchiveRepository._STUDY_COUNTS if include_study else ""
        sql = ArchiveRepository._ARCHIVES.format(study_counts=counts) + " AND a.is_archived=%s"
        params = [user_id, archived]
        if search:
            sql += " AND LOCATE(%s, a.name) > 0"
            params.append(search)
        if label_id is not None:
            sql += """ AND EXISTS (SELECT 1 FROM archive_labels l WHERE l.user_id=a.user_id
                         AND l.archive_id=a.archive_id AND l.subject_id=%s)"""
            params.append(label_id)
        sql += " ORDER BY a.updated_at DESC, a.archive_id DESC"
        if limit is not None:
            sql += " LIMIT %s"
            params.append(limit)
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(sql, tuple(params))
            return [Archive(**row) for row in cursor.fetchall()]

    @staticmethod
    def options(user_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("SELECT archive_id,name FROM archives WHERE user_id=%s ORDER BY is_archived,name,archive_id",
                           (user_id,))
            return cursor.fetchall()

    @staticmethod
    def find_by_id(user_id, archive_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(ArchiveRepository._ARCHIVES.format(study_counts="") + " AND a.archive_id=%s",
                           (user_id, archive_id))
            row = cursor.fetchone()
            return Archive(**row) if row else None

    @staticmethod
    def lock(user_id, archive_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT archive_id, subject_id, is_archived FROM archives
                WHERE user_id=%s AND archive_id=%s FOR UPDATE
            """, (user_id, archive_id))
            return cursor.fetchone()

    @staticmethod
    def create(user_id, subject_id, name, description, color, *, labels=None):
        archive_id, _ = ArchiveRepository.write("""
            INSERT INTO archives (user_id, subject_id, name, description, color)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, subject_id, name, description, color), user_id=user_id, labels=labels)
        return archive_id

    @staticmethod
    def update(user_id, archive_id, subject_id, name, description, color, *, labels=None):
        ArchiveRepository.write("""
            UPDATE archives SET subject_id=%s, name=%s, description=%s, color=%s
            WHERE user_id=%s AND archive_id=%s
        """, (subject_id, name, description, color, user_id, archive_id), user_id=user_id,
            label_archive_id=archive_id, labels=labels)

    @staticmethod
    def set_archived(user_id, archive_id, archived):
        ArchiveRepository.write("""
            UPDATE archives SET is_archived=%s WHERE user_id=%s AND archive_id=%s
        """, (archived, user_id, archive_id))

    @staticmethod
    def statistics(user_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT
                    (SELECT COUNT(*) FROM archives WHERE user_id=%s AND is_archived=FALSE) AS active_archives,
                    (SELECT COUNT(*) FROM notes n JOIN archives a USING (user_id, archive_id)
                     WHERE n.user_id=%s AND a.is_archived=FALSE) AS total_notes,
                    (SELECT COUNT(*) FROM materials m JOIN archives a USING (user_id, archive_id)
                     WHERE m.user_id=%s AND a.is_archived=FALSE) AS total_materials,
                    (SELECT COUNT(*) FROM document_summaries d JOIN materials m USING (user_id, material_id)
                     JOIN archives a USING (user_id, archive_id)
                     WHERE d.user_id=%s AND a.is_archived=FALSE) AS total_summaries
            """, (user_id,) * 4)
            return cursor.fetchone()

    @staticmethod
    def recent_content(user_id, *, archive_id=None, limit=5):
        clauses = " WHERE c.user_id=%s"
        params = [user_id]
        if archive_id is None:
            clauses += " AND a.is_archived=FALSE"
        else:
            clauses += " AND c.archive_id=%s"
            params.append(archive_id)
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                (SELECT 'note' AS kind, c.note_id AS item_id, c.title, c.updated_at,
                        c.archive_id, a.name AS archive_name
                 FROM notes c JOIN archives a USING (user_id, archive_id)
            """ + clauses + """ ORDER BY c.updated_at DESC, c.note_id DESC LIMIT %s)
                UNION ALL
                (SELECT 'document', c.material_id, c.title, c.updated_at, c.archive_id, a.name
                 FROM materials c JOIN archives a USING (user_id, archive_id)
            """ + clauses + """ ORDER BY c.updated_at DESC, c.material_id DESC LIMIT %s)
                UNION ALL
                (SELECT 'summary', c.material_id, JSON_UNQUOTE(JSON_EXTRACT(d.body, '$.title')),
                        d.updated_at, c.archive_id, a.name
                 FROM document_summaries d JOIN materials c USING (user_id, material_id)
                 JOIN archives a USING (user_id, archive_id)
            """ + clauses + """ ORDER BY d.updated_at DESC, d.summary_id DESC LIMIT %s)
                ORDER BY updated_at DESC, kind, item_id DESC LIMIT %s
            """, (*params, limit, *params, limit, *params, limit, limit))
            return cursor.fetchall()

    @staticmethod
    def write(statement, params, *, user_id=None, archive_ids=(), labels=None, label_archive_id=None):
        """Commit a content change and its folder activity timestamps together."""
        db = get_db()
        try:
            with db.cursor() as cursor:
                cursor.execute(statement, params)
                result = (cursor.lastrowid, cursor.rowcount)
                if cursor.rowcount and archive_ids:
                    cursor.executemany(
                        "UPDATE archives SET updated_at=CURRENT_TIMESTAMP WHERE user_id=%s AND archive_id=%s",
                        [(user_id, archive_id) for archive_id in sorted(set(archive_ids))],
                    )
            if labels is not None:
                ClassificationRepository.replace_archive(user_id, label_archive_id or result[0], labels)
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
