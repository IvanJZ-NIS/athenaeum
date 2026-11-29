from app.database import get_db
from app.models.note import Note
from app.repositories.archive_repository import ArchiveRepository


class NoteRepository:
    @staticmethod
    def find_all(user_id, archive_id, search=""):
        query = "SELECT * FROM notes WHERE user_id=%s AND archive_id=%s"
        params = [user_id, archive_id]
        if search:
            query += " AND (LOCATE(%s, title) > 0 OR LOCATE(%s, content) > 0)"
            params.extend([search, search])
        query += " ORDER BY is_pinned DESC, updated_at DESC, note_id DESC"
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute(query, tuple(params))
            return [Note(**row) for row in cursor.fetchall()]

    @staticmethod
    def find_by_id(user_id, note_id):
        with get_db().cursor(dictionary=True) as cursor:
            cursor.execute("SELECT * FROM notes WHERE user_id=%s AND note_id=%s", (user_id, note_id))
            row = cursor.fetchone()
            return Note(**row) if row else None

    @staticmethod
    def create(user_id, archive_id, title, content):
        note_id, _ = ArchiveRepository.write("""
            INSERT INTO notes (user_id, archive_id, title, content) VALUES (%s, %s, %s, %s)
        """, (user_id, archive_id, title, content), user_id=user_id, archive_ids=(archive_id,))
        return note_id

    @staticmethod
    def update(note, archive_id, title, content):
        ArchiveRepository.write("""
            UPDATE notes SET archive_id=%s, title=%s, content=%s
            WHERE user_id=%s AND note_id=%s AND archive_id=%s
        """, (archive_id, title, content, note.user_id, note.note_id, note.archive_id),
            user_id=note.user_id, archive_ids=(note.archive_id, archive_id))

    @staticmethod
    def toggle_pin(note):
        ArchiveRepository.write("""
            UPDATE notes SET is_pinned=NOT is_pinned
            WHERE user_id=%s AND note_id=%s AND archive_id=%s
        """, (note.user_id, note.note_id, note.archive_id), user_id=note.user_id,
            archive_ids=(note.archive_id,))

    @staticmethod
    def delete(note):
        ArchiveRepository.write("""
            DELETE FROM notes WHERE user_id=%s AND note_id=%s AND archive_id=%s
        """, (note.user_id, note.note_id, note.archive_id), user_id=note.user_id,
            archive_ids=(note.archive_id,))
