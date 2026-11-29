from dataclasses import dataclass
from datetime import datetime


@dataclass
class Note:

    note_id: int
    user_id: int
    subject_id: int | None
    archive_id: int
    title: str
    content: str
    is_pinned: bool
    created_at: datetime
    updated_at: datetime

    @property
    def word_count(self) -> int:
        return len(self.content.split())

    @property
    def excerpt(self) -> str:

        if len(self.content) <= 160:
            return self.content

        return self.content[:160] + "..."
