import re
from pathlib import Path
from uuid import uuid4

from flask import current_app
from werkzeug.utils import secure_filename

from app.repositories.material_repository import MaterialRepository
from app.services.archive_service import ArchiveService
from app.services.document_processing_service import inspect_pdf


class MaterialService:
    @staticmethod
    def validate_metadata(title, description):
        title, description = title.strip(), description.strip()
        if not 1 <= len(title) <= 150:
            raise ValueError("Document title must contain 1–150 characters.")
        if len(description) > 3000:
            raise ValueError("Description must contain at most 3,000 characters.")
        return title, description

    @staticmethod
    def storage_path(stored_filename):
        root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
        if not re.fullmatch(r"[0-9a-f]{32}\.pdf", stored_filename):
            raise ValueError("The stored file is unavailable.")
        path = root / stored_filename
        if path.is_symlink() or path.resolve().parent != root:
            raise ValueError("The stored file is unavailable.")
        return path

    @staticmethod
    def upload(user_id, archive_id, title, description, uploaded_file):
        title, description = MaterialService.validate_metadata(title, description)
        if not uploaded_file or not uploaded_file.filename:
            raise ValueError("Select a PDF document.")
        original_filename = secure_filename(uploaded_file.filename)
        if not original_filename or len(original_filename) > 255 or Path(original_filename).suffix.lower() != ".pdf":
            raise ValueError("Only PDF documents are allowed.")

        max_size = current_app.config["MAX_FILE_SIZE"]
        file_data = uploaded_file.stream.read(max_size + 1)
        if len(file_data) > max_size:
            raise ValueError(f"Maximum file size is {max_size // (1024 * 1024)} MB.")
        if not file_data.startswith(b"%PDF-"):
            raise ValueError("The selected file is not a readable PDF.")

        created = False
        try:
            try:
                path = MaterialService.storage_path(f"{uuid4().hex}.pdf")
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as file:
                    created = True
                    file.write(file_data)
            except OSError:
                raise ValueError("Private upload storage is temporarily unavailable.") from None
            inspect_pdf(path)
            with ArchiveService.editing(user_id, archive_id):
                return MaterialRepository.create(user_id, archive_id, title, original_filename,
                                                 path.name, len(file_data), description)
        except Exception:
            if created:
                MaterialService.remove_file(path)
            raise

    @staticmethod
    def update(material, archive_id, title, description):
        title, description = MaterialService.validate_metadata(title, description)
        archive_id = ArchiveService.parse_id(archive_id)
        with ArchiveService.editing(material.user_id, material.archive_id, archive_id):
            MaterialRepository.update(material, archive_id, title, description)

    @staticmethod
    def remove_file(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            current_app.logger.warning("A private document file needs storage reconciliation.")

    @staticmethod
    def delete(material):
        try:
            path = MaterialService.storage_path(material.stored_filename)
        except ValueError:
            path = None
        with ArchiveService.editing(material.user_id, material.archive_id):
            deleted = MaterialRepository.delete(material)
        if deleted and path is not None:
            MaterialService.remove_file(path)
