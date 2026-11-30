import re
from contextlib import contextmanager

from mysql.connector import IntegrityError

from app.database import get_db
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import ClassificationRepository, classifications_ready
from app.repositories.study_repositories import lock_learner
from app.repositories.subject_repository import SubjectRepository


class ArchiveService:
    COLORS = {
        "Terracotta": "#5E2819", "Olive": "#5C6146", "Archival Gold": "#674A13",
        "Slate": "#475569", "Burgundy": "#722F37", "Deep Navy": "#26354A",
        "Mineral Gray": "#6B6660",
    }

    @staticmethod
    def parse_id(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError("Select a valid folder or subject.") from None
        if not 1 <= number <= 2**32 - 1:
            raise ValueError("Select a valid folder or subject.")
        return number

    @staticmethod
    def save(user_id, *, name, description, color, subject_id, archive=None, label_ids=None):
        name, description, color = name.strip(), description.strip(), color.strip().upper()
        if not 1 <= len(name) <= 150:
            raise ValueError("Folder name must contain 1–150 characters.")
        if len(description) > 3000:
            raise ValueError("Description must contain at most 3,000 characters.")
        if not re.fullmatch(r"#[0-9A-F]{6}", color):
            raise ValueError("Enter a six-digit hexadecimal color such as #5E2819.")
        subject_id = ArchiveService.parse_id(subject_id) if subject_id else None
        try:
            labels = None
            if classifications_ready():
                get_db().rollback()
                lock_learner(user_id)
                current = ClassificationRepository.archives(user_id, [archive.archive_id]) if archive else {}
                recorded = {item["subject_id"] for item in current.get(archive.archive_id, [])} if archive else set()
                if label_ids is not None and len(label_ids) > 50:
                    raise ValueError("An archive can have up to 50 classifications.")
                labels = recorded if label_ids is None else {ArchiveService.parse_id(item) for item in label_ids}
                if subject_id is not None:
                    labels.add(subject_id)
                if len(labels) > 50:
                    raise ValueError("An archive can have up to 50 classifications.")
                for label_id in sorted(labels):
                    label = SubjectRepository.find_by_id(user_id, label_id, for_update=True)
                    if label is None or (label.is_archived and label_id not in recorded):
                        raise ValueError("Select one of your active classifications.")
            elif subject_id is not None:
                subject = SubjectRepository.find_by_id(user_id, subject_id, for_update=True)
                if subject is None or (subject.is_archived and (archive is None or subject_id != archive.subject_id)):
                    raise ValueError("That classification is unavailable.")
            if archive is None:
                return ArchiveRepository.create(user_id, subject_id, name, description, color, labels=labels)
            ArchiveRepository.update(user_id, archive.archive_id, subject_id, name, description, color, labels=labels)
            return archive.archive_id
        except IntegrityError as error:
            if error.errno == 1062:
                raise ValueError("You already have an archive with this name.") from error
            raise
        except ValueError:
            get_db().rollback()
            raise

    @staticmethod
    def set_archived(user_id, archive_id, archived):
        ArchiveRepository.set_archived(user_id, archive_id, archived)

    @staticmethod
    @contextmanager
    def editing(user_id, *archive_ids):
        """Hold owned, active folders stable until the repository commits."""
        db = get_db()
        try:
            for archive_id in sorted(set(archive_ids)):
                archive = ArchiveRepository.lock(user_id, archive_id)
                if archive is None or archive["is_archived"]:
                    raise ValueError("Choose one of your active archives.")
            yield
        except Exception:
            db.rollback()
            raise

    @staticmethod
    @contextmanager
    def atomic_edit(user_id, *archive_ids):
        """Commit all writes together under the owned-archive locks."""
        db = get_db()
        # Discard any read snapshot opened by authentication or route lookups.
        db.rollback()
        with ArchiveService.editing(user_id, *archive_ids):
            yield
            db.commit()
