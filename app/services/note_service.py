from app.repositories.note_repository import NoteRepository
from app.services.archive_service import ArchiveService


class NoteService:
    @staticmethod
    def save(user_id, archive_id, title, content, *, note=None):
        title, content = title.strip(), content.strip()
        if not 1 <= len(title) <= 150:
            raise ValueError("Title must contain 1–150 characters.")
        if not content or len(content) > 100_000:
            raise ValueError("Enter between 1 and 100,000 characters for the folio.")
        archive_id = ArchiveService.parse_id(archive_id)
        if note is None:
            with ArchiveService.editing(user_id, archive_id):
                return NoteRepository.create(user_id, archive_id, title, content)
        with ArchiveService.editing(user_id, note.archive_id, archive_id):
            NoteRepository.update(note, archive_id, title, content)
        return note.note_id

    @staticmethod
    def toggle_pin(note):
        with ArchiveService.editing(note.user_id, note.archive_id):
            NoteRepository.toggle_pin(note)

    @staticmethod
    def delete(note):
        with ArchiveService.editing(note.user_id, note.archive_id):
            NoteRepository.delete(note)
