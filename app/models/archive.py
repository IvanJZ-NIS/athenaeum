from dataclasses import dataclass
from datetime import datetime


@dataclass
class Archive:
    archive_id: int
    user_id: int
    subject_id: int | None
    name: str
    description: str | None
    color: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    subject_name: str | None
    note_count: int
    document_count: int
    summary_count: int
    card_count: int | None = None
    quiz_count: int | None = None
