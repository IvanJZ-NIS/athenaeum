from dataclasses import dataclass
from datetime import datetime


@dataclass
class Subject:

    subject_id: int
    user_id: int
    name: str
    description: str | None
    color: str
    is_archived: bool
    created_at: datetime
    updated_at: datetime

    @property
    def is_active(self) -> bool:

        return not self.is_archived