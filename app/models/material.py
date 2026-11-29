from dataclasses import dataclass
from datetime import datetime


@dataclass
class Material:

    material_id: int
    user_id: int
    subject_id: int | None
    archive_id: int
    title: str
    original_filename: str
    stored_filename: str
    mime_type: str
    file_size: int
    description: str | None
    created_at: datetime
    updated_at: datetime | None

    summary_id: int | None = None

    @property
    def size_label(self) -> str:

        if self.file_size < 1024 * 1024:
            return f"{self.file_size / 1024:.1f} KB"

        return (
            f"{self.file_size / (1024 * 1024):.1f} MB"
        )
