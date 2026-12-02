import re
from calendar import Calendar, monthrange
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from app.models.calendar_event import CalendarItem
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import ClassificationRepository, classifications_ready, planner_links_ready
from app.repositories.calendar_repository import CalendarRepository as Events
from app.repositories.study_repositories import learner_transaction
from app.repositories.subject_repository import SubjectRepository
from app.repositories.task_repository import TaskRepository
from app.services.planner_time import MAX_YEAR, MIN_YEAR, local_time, optional_id, parse_date, parse_local, text_field, utc_midnight
from app.services.study_analytics_service import StudyAnalyticsService


@dataclass(frozen=True)
class PlannerFilter:
    archive_id: int | None = None
    label_id: int | None = None
    entry_type: str = ""
    task_status: str = ""

    def matches(self, source, archive_id, subject_id, labels=(), event_type=None, status=None):
        return (
            (self.archive_id is None or self.archive_id == archive_id)
            and (self.label_id is None or self.label_id == subject_id or self.label_id in labels)
            and (not self.entry_type or self.entry_type in (source, event_type))
            and (source != "task" or not self.task_status or status == self.task_status)
        )


class CalendarService:
    VIEWS = ("year", "month", "week", "day")
    TYPES = ("Personal", "Reminder", "Examination", "Appointment", "Other")
    PLANNED_STUDY = "Scheduled Study"

    @classmethod
    def event_types(cls, linked):
        return (*cls.TYPES, cls.PLANNED_STUDY) if linked else cls.TYPES

    @classmethod
    def save(cls, user_id, form, zone, event_id=None):
        if form.get("timezone") != zone.key:
            raise ValueError("Your timezone changed. Open the form again.")
        all_day = form.get("is_all_day") == "yes"
        if all_day:
            start = datetime.combine(parse_date(form.get("start_date")), time.min)
            end = datetime.combine(parse_date(form["end_date"]), time.min) if form.get("end_date") else None
        else:
            start = parse_local(form.get("start_at"), zone)
            end = parse_local(form["end_at"], zone) if form.get("end_at") else None
        if end is not None and (end < start or (not all_day and end == start)):
            raise ValueError("End must follow start. All-day events may end on their start date.")
        event_type = form.get("event_type")
        color = form.get("color", "").upper()
        linked = planner_links_ready()
        if event_type not in cls.event_types(linked) or not re.fullmatch(r"#[0-9A-F]{6}", color):
            raise ValueError("Choose a valid event category and color.")
        reminder = parse_local(form["reminder_at"], zone) if form.get("reminder_at") else None
        subject_id = optional_id(form.get("subject_id"))
        task_id = optional_id(form.get("task_id"))
        archive_id = optional_id(form.get("archive_id"))
        data = {
            "title": text_field(form.get("title"), "Event title", 150, required=True),
            "description": text_field(form.get("description"), "Description", 4000),
            "event_type": event_type, "color": color, "is_all_day": all_day, "start_at": start, "end_at": end,
            "reminder_at": reminder, "subject_id": subject_id, "task_id": task_id,
            "is_completed": form.get("is_completed") == "yes",
        }
        with learner_transaction(user_id):
            previous = Events.find(user_id, event_id) if event_id is not None else None
            if event_id is not None and previous is None:
                raise ValueError("This event is no longer available.")
            if subject_id:
                subject = SubjectRepository.find_by_id(user_id, subject_id, for_update=True)
                if subject is None or (subject.is_archived and (not previous or previous["subject_id"] != subject_id)):
                    raise ValueError("Choose one of your active subjects.")
            if task_id and not TaskRepository.find_by_id(user_id, task_id, for_update=True):
                raise ValueError("Choose one of your tasks.")
            if previous and "archive_id" not in form:
                archive_id = previous.get("archive_id")
            if archive_id is not None and (not previous or archive_id != previous.get("archive_id")):
                archive = ArchiveRepository.lock(user_id, archive_id) if linked else None
                if not archive or archive["is_archived"]:
                    raise ValueError("Choose one of your active archives.")
            data["archive_id"] = archive_id
            if event_type == "Reminder" and reminder is None and previous is None:
                data["reminder_at"] = utc_midnight(start.date(), zone) if all_day else start
            return Events.save(user_id, data, event_id, linked=linked)

    @staticmethod
    def change(user_id, event_id, action):
        with learner_transaction(user_id):
            if not Events.find(user_id, event_id):
                raise ValueError("This event is no longer available.")
            if action == "delete":
                Events.delete(user_id, event_id)
            elif action == "dismiss":
                Events.dismiss(user_id, event_id)
            else:
                Events.complete(user_id, event_id, action == "complete")

    @staticmethod
    def month(user_id, selected, zone, filters=PlannerFilter()):
        return CalendarService.period(user_id, selected, zone, filters, "month")

    @staticmethod
    def period_date(args, today):
        value = args.get("period") or args.get("date")
        if not value:
            return today
        if re.fullmatch(r"[0-9]{4}", value):
            value += "-01"
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
            value += "-01"
        return parse_date(value)

    @staticmethod
    def period(user_id, selected, zone, filters=PlannerFilter(), view="month"):
        year, month = selected.year, selected.month
        weeks, months = [], []
        if view == "year":
            first, last = date(year, 1, 1), date(year, 12, 31)
            heading = str(year)
            previous, following = first.replace(year=year - 1), first.replace(year=year + 1)
        elif view == "month":
            weeks = Calendar().monthdatescalendar(year, month)
            first, last = weeks[0][0], weeks[-1][-1]
            beginning = selected.replace(day=1)
            previous = (beginning - timedelta(days=1)).replace(day=1)
            following = (beginning + timedelta(days=monthrange(year, month)[1]))
            heading = selected.strftime("%B %Y")
        elif view == "week":
            first = selected - timedelta(days=selected.weekday())
            last = first + timedelta(days=6)
            weeks = [[first + timedelta(days=offset) for offset in range(7)]]
            previous, following = selected - timedelta(days=7), selected + timedelta(days=7)
            heading = f"{first:%b %d} – {last:%b %d, %Y}"
        else:
            first = last = selected
            previous, following = selected - timedelta(days=1), selected + timedelta(days=1)
            heading = selected.strftime("%A, %B %d, %Y")
        agenda = CalendarService.items(user_id, first, last, zone, filters)
        if view == "year":
            entries = {number: set() for number in range(1, 13)}
            for day, items in agenda.items():
                entries[day.month].update(item.key for item in items)
            months = [(date(year, number, 1), len(keys)) for number, keys in entries.items()]
        return dict(view=view, selected=selected, weeks=weeks, months=months, agenda=agenda,
                    heading=heading, previous=previous if previous.year >= MIN_YEAR else None,
                    following=following if following.year <= MAX_YEAR else None)

    @staticmethod
    def items(user_id, first, last, zone, filters=PlannerFilter()):
        """Project tasks, completed study, and personal records into one local agenda."""
        study = StudyAnalyticsService.daily(user_id, first, last, zone, archive_id=filters.archive_id)
        agenda = {day: [] for day in study}
        tasks = TaskRepository.find_deadlines(user_id, first, last)
        next_date = last + timedelta(days=1)
        events = Events.between(user_id, first, next_date, utc_midnight(first, zone), utc_midnight(next_date, zone))
        archive_ids = {task.archive_id for task in tasks if task.archive_id is not None}
        archive_ids.update(row["archive_id"] for row in events if row.get("archive_id") is not None)
        labels = CalendarService.archive_labels(user_id, archive_ids)
        for task in tasks:
            if not filters.matches("task", task.archive_id, task.subject_id, labels.get(task.archive_id, ()), status=task.status):
                continue
            agenda[task.due_date].append(CalendarItem(
                "task", task.task_id, task.title, None, None, True,
                "#7A3E2D", task.is_completed, "tasks.edit", {"task_id": task.task_id},
                task.subject_name, status=f"{task.priority} priority · {task.status}",
                archive_id=task.archive_id, subject_id=task.subject_id,
            ))
        for day, daily in study.items():
            for row in daily.sessions.values():
                tags = {item["subject_id"] for item in row.get("labels", ())}
                if not filters.matches("study", row["archive_id"], row["subject_id"], tags):
                    continue
                agenda[day].append(CalendarItem(
                    "study", row["session_id"], row["title"], local_time(row["started_at"], zone),
                    local_time(row["ended_at"], zone), False, "#5C6146", True,
                    "study.detail", {"session_id": row["session_id"]}, row["subject_name"], row["archive_name"],
                    row["active_seconds"], row["seconds_today"], row["reflection"],
                    archive_id=row["archive_id"], subject_id=row["subject_id"], label_ids=frozenset(tags),
                ))
        for row in events:
            archive_id = row.get("archive_id")
            if not filters.matches("event", archive_id, row["subject_id"], labels.get(archive_id, ()), row["event_type"]):
                continue
            all_day = row["is_all_day"]
            start, end = row["start_at"], row["end_at"]
            if all_day:
                end_day = (end or start).date()
            else:
                end_day = local_time(end - timedelta(microseconds=1) if end else start, zone).date()
                start, end = local_time(start, zone), local_time(end, zone) if end else None
            item = CalendarItem("event", row["event_id"], row["title"], start, end, all_day,
                                row["color"], row["is_completed"], "calendar.detail",
                                {"event_id": row["event_id"]}, row["subject_name"], status=row["event_type"],
                                archive_id=archive_id, subject_id=row["subject_id"], event_type=row["event_type"])
            day = max(first, start.date())
            while day <= min(last, end_day):
                agenda[day].append(item)
                day += timedelta(days=1)
        for entries in agenda.values():
            entries.sort(key=lambda item: (not item.all_day, item.start.isoformat() if item.start else "", item.key))
        return agenda

    @staticmethod
    def archive_labels(user_id, archive_ids):
        registered = ClassificationRepository.archives(user_id, sorted(archive_ids)) if classifications_ready() else {}
        return {archive_id: {row["subject_id"] for row in values} for archive_id, values in registered.items()}
