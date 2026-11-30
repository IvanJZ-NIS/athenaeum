from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CalendarItem:
    source: str
    source_id: int
    title: str
    start: datetime | None
    end: datetime | None
    all_day: bool
    color: str
    completed: bool
    endpoint: str
    link: dict
    subject: str | None = None
    archive: str | None = None
    active_seconds: int | None = None
    seconds_today: int | None = None
    detail: str | None = None
    status: str | None = None
    archive_id: int | None = None
    subject_id: int | None = None
    label_ids: frozenset = frozenset()
    event_type: str | None = None

    @property
    def key(self):
        return f"{self.source}-{self.source_id}"
