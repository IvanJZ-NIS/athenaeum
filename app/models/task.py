from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class Task:

    task_id: int
    user_id: int
    subject_id: int | None
    title: str
    description: str | None
    priority: str
    status: str
    due_date: date | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    subject_name: str | None = None
    archive_id: int | None = None

    @property
    def is_completed(self) -> bool:

        return self.status == "Completed"

    @property
    def is_overdue(self) -> bool:

        return (
            self.due_date is not None
            and self.due_date < date.today()
            and not self.is_completed
        )
