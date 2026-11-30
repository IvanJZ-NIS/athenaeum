from datetime import date
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import planner_links_ready
from app.services.planner_time import optional_id

from app.repositories.task_repository import (
    TaskRepository
)
from app.repositories.subject_repository import (
    SubjectRepository
)


class TaskService:

    PRIORITIES = {"Low", "Medium", "High"}

    STATUSES = {
        "Pending",
        "In Progress",
        "Completed"
    }

    @staticmethod
    def validate(user_id, subject_id, title,
                 description, priority, due_date,
                 existing_subject_id=None):
        """Normalize submitted values before the repository writes the task."""

        title = title.strip()
        description = description.strip()

        if not title or len(title) > 150:
            raise ValueError(
                "Task title must contain 1–150 characters."
            )

        if len(description) > 3000:
            raise ValueError("Task description is too long.")

        if priority not in TaskService.PRIORITIES:
            raise ValueError("Invalid task priority.")

        if due_date:
            try:
                parsed_date = date.fromisoformat(due_date)
                if parsed_date.isoformat() != due_date or parsed_date.year < 1000:
                    raise ValueError
            except ValueError:
                raise ValueError("Invalid due date.") from None
        else:
            parsed_date = None

        if subject_id:

            try:
                subject_id = int(subject_id)

            except (ValueError, TypeError):
                raise ValueError("Invalid subject.") from None

            if not 1 <= subject_id <= 2**32 - 1:
                raise ValueError("Invalid subject.")

            # Keep the subject locked until the task write commits, so archiving
            # and assigning the subject cannot both win at the same time.
            subject = SubjectRepository.find_by_id(
                user_id,
                subject_id,
                for_update=True
            )

            if subject is None:
                raise ValueError("Subject is unavailable.")

            if (
                subject.is_archived
                and subject_id != existing_subject_id
            ):
                raise ValueError(
                    "Cannot assign tasks to archived subjects."
                )

        else:
            subject_id = None

        return (
            subject_id,
            title,
            description,
            priority,
            parsed_date
        )

    @staticmethod
    def create(user_id, subject_id, title,
               description, priority, due_date, archive_id=None):

        linked = planner_links_ready()
        archive_id = optional_id(archive_id)
        values = TaskService.validate(
            user_id,
            subject_id,
            title,
            description,
            priority,
            due_date
        )

        TaskService.validate_archive(user_id, archive_id, linked)
        return TaskRepository.create(user_id, *values, archive_id=archive_id, linked=linked)

    @staticmethod
    def update(user_id, task_id, subject_id,
               title, description, priority, due_date, archive_id=None):

        task = TaskRepository.find_by_id(
            user_id,
            task_id,
            for_update=True
        )

        if task is None:
            raise ValueError("Task is unavailable.")

        values = TaskService.validate(
            user_id,
            subject_id,
            title,
            description,
            priority,
            due_date,
            existing_subject_id=task.subject_id
        )

        linked = planner_links_ready()
        archive_id = task.archive_id if archive_id is None else optional_id(archive_id)
        TaskService.validate_archive(user_id, archive_id, linked, task.archive_id)
        TaskRepository.update(user_id, task_id, *values, archive_id=archive_id, linked=linked)

    @staticmethod
    def validate_archive(user_id, archive_id, linked, original=None):
        if archive_id is not None and archive_id != original:
            archive = ArchiveRepository.lock(user_id, archive_id) if linked else None
            if not archive or archive["is_archived"]:
                raise ValueError("Choose one of your active archives.")

    @staticmethod
    def update_status(user_id, task_id, status):

        if status not in TaskService.STATUSES:
            raise ValueError("Invalid task status.")

        TaskRepository.update_status(
            user_id,
            task_id,
            status
        )
