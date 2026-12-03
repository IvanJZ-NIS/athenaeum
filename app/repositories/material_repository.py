from app.database import get_db
from app.models.material import Material
from app.repositories.archive_repository import ArchiveRepository


class MaterialRepository:
    @staticmethod
    def find_all(user_id, archive_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT m.*, d.summary_id
                FROM materials m LEFT JOIN document_summaries d USING (user_id, material_id)
                WHERE m.user_id=%s AND m.archive_id=%s
                ORDER BY m.updated_at DESC, m.material_id DESC
            """, (user_id, archive_id))
            return [Material(**row) for row in cursor.fetchall()]

    @staticmethod
    def find_by_id(user_id, material_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT m.*, d.summary_id
                FROM materials m LEFT JOIN document_summaries d USING (user_id, material_id)
                WHERE m.user_id=%s AND m.material_id=%s
            """, (user_id, material_id))
            row = cursor.fetchone()
            return Material(**row) if row else None

    @staticmethod
    def create(user_id, archive_id, title, original_filename, stored_filename, file_size, description, mime_type):
        material_id, _ = ArchiveRepository.write("""
            INSERT INTO materials (user_id, archive_id, title, original_filename, stored_filename,
                                   mime_type, file_size, description, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        """, (user_id, archive_id, title, original_filename, stored_filename, mime_type, file_size, description),
            user_id=user_id, archive_ids=(archive_id,))
        return material_id

    @staticmethod
    def update(material, archive_id, title, description):
        ArchiveRepository.write("""
            UPDATE materials SET archive_id=%s, title=%s, description=%s
            WHERE user_id=%s AND material_id=%s AND archive_id=%s
        """, (archive_id, title, description, material.user_id, material.material_id, material.archive_id),
            user_id=material.user_id, archive_ids=(material.archive_id, archive_id))

    @staticmethod
    def delete(material):
        _, changed = ArchiveRepository.write("""
            DELETE FROM materials WHERE user_id=%s AND material_id=%s AND archive_id=%s
        """, (material.user_id, material.material_id, material.archive_id),
            user_id=material.user_id, archive_ids=(material.archive_id,))
        return changed
