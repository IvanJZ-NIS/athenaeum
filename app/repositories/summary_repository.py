import json

from app.database import get_db
from app.repositories.archive_repository import ArchiveRepository


class SummaryRepository:
    @staticmethod
    def find_all(user_id, archive_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT d.*, m.title AS source_title
                FROM document_summaries d JOIN materials m USING (user_id, material_id)
                WHERE d.user_id=%s AND m.archive_id=%s
                ORDER BY d.updated_at DESC, d.summary_id DESC
            """, (user_id, archive_id))
            return [SummaryRepository._decode(row) for row in cursor.fetchall()]

    @staticmethod
    def find_by_material(user_id, material_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT * FROM document_summaries WHERE user_id=%s AND material_id=%s
            """, (user_id, material_id))
            row = cursor.fetchone()
            return SummaryRepository._decode(row) if row else None

    @staticmethod
    def find_by_id(user_id, archive_id, summary_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT d.* FROM document_summaries d JOIN materials m USING (user_id, material_id)
                WHERE d.user_id=%s AND m.archive_id=%s AND d.summary_id=%s
            """, (user_id, archive_id, summary_id))
            row = cursor.fetchone()
            return SummaryRepository._decode(row) if row else None

    @staticmethod
    def _decode(row):
        row["body"] = json.loads(row["body"])
        return row

    @staticmethod
    def save(material, body, provider):
        ArchiveRepository.write("""
            INSERT INTO document_summaries (user_id, material_id, body, provider)
            SELECT m.user_id, m.material_id, %s, %s FROM materials m
            WHERE m.user_id=%s AND m.material_id=%s AND m.archive_id=%s
            ON DUPLICATE KEY UPDATE body=%s, provider=%s
        """, (body, provider, material.user_id, material.material_id, material.archive_id, body, provider),
            user_id=material.user_id, archive_ids=(material.archive_id,))

    @staticmethod
    def delete(material):
        ArchiveRepository.write("""
            DELETE d FROM document_summaries d JOIN materials m USING (user_id, material_id)
            WHERE d.user_id=%s AND d.material_id=%s AND m.archive_id=%s
        """, (material.user_id, material.material_id, material.archive_id),
            user_id=material.user_id, archive_ids=(material.archive_id,))
