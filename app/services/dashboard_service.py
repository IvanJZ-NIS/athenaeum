from datetime import timedelta

from mysql.connector import Error as DatabaseError

from app.repositories.archive_repository import ArchiveRepository
from app.repositories.flashcard_repository import FlashcardRepository as Cards
from app.repositories.news_repository import NewsRepository
from app.repositories.quote_repository import curated_quotes
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repositories import StudySessionRepository as Sessions, planner_ready
from app.repositories.study_repository import study_ready, utc_now
from app.repositories.subject_repository import SubjectRepository
from app.repositories.task_repository import TaskRepository
from app.services.calendar_service import CalendarService
from app.services.feed_fetch_service import APPROVED_FEEDS
from app.services.heatmap_service import HeatmapService, PERIODS
from app.services.planner_time import DEFAULT_ZONE, MAX_YEAR, MIN_YEAR, local_time, optional_id, parse_date, zone_for
from app.services.quote_service import QuoteService
from app.services.reminder_service import ReminderService


class DashboardService:
    @classmethod
    def build(cls, user_id, args):
        now = utc_now()
        archive_ready = ArchiveRepository.is_ready()
        planner_available = archive_ready and planner_ready()
        zone = zone_for((Sessions.timezone(user_id) if planner_available else None) or DEFAULT_ZONE)
        today = local_time(now, zone).date()
        filters = cls.filters(args)
        period = filters.get("period", "year")
        end = today + timedelta(days=14)
        context = {
            "today": today, "zone": zone, "params": filters, "periods": PERIODS,
            "quote": QuoteService.select_daily_quote(curated_quotes(), today=today, theme="wisdom"),
            "planner_available": planner_available,
            "outstanding": TaskRepository.outstanding(user_id, today, end),
            "archive_names": {}, "recall": None, "active_session": None,
        }
        if planner_available:
            context.update(cls.planner(user_id, today, now, zone, filters))
            archives = ArchiveRepository.options(user_id)
            labels = SubjectRepository.find_all(user_id, include_archived=True)
            archive_id, label_id = filters.get("heat_archive"), filters.get("heat_label")
            if archive_id and not any(row["archive_id"] == archive_id for row in archives):
                raise ValueError("That archive is unavailable.")
            if label_id and not any(row.subject_id == label_id for row in labels):
                raise ValueError("That classification is unavailable.")
            actual = parse_date(filters["heat_date"]) if "heat_date" in filters else None
            context.update(heatmap=HeatmapService.build(user_id, today, zone, period, actual,
                                                        archive_id=archive_id, label_id=label_id),
                           heat_archives=archives, heat_labels=labels,
                           archive_names={row["archive_id"]: row["name"] for row in archives},
                           active_session=Sessions.current(user_id))
        if archive_ready and study_ready():
            context.update(recall=Cards.counts(user_id, now), scores=Quizzes.attempts(user_id, limit=1))
        try:
            context.update(cls.agora(user_id, filters))
        except DatabaseError:
            # A partially upgraded Agora stays isolated from the learning tools.
            context.update(agora_ready=False, news_sources=[], articles=[])
        return context

    @staticmethod
    def filters(args):
        result = {}
        for key in ("date", "heat_date"):
            if args.get(key):
                result[key] = parse_date(args[key]).isoformat()
        for key in ("heat_archive", "heat_label", "source"):
            value = optional_id(args.get(key))
            if value is not None:
                result[key] = value
        if args.get("period") in PERIODS:
            result["period"] = args["period"]
        if args.get("category") and len(args["category"]) <= 48:
            result["category"] = args["category"]
        return result

    @staticmethod
    def planner(user_id, today, now, zone, filters):
        selected = parse_date(filters["date"]) if "date" in filters else today
        month = selected.replace(day=1)
        previous = (month - timedelta(days=1)).replace(day=1)
        following = (month + timedelta(days=32)).replace(day=1)
        calendar = CalendarService.month(user_id, selected, zone)
        upcoming = {}
        for day, entries in CalendarService.items(user_id, today, today + timedelta(days=14), zone).items():
            for item in entries:
                if item.source == "event" and not item.completed:
                    upcoming.setdefault(item.key, (day, item))
        return {
            "calendar": calendar, "events": list(upcoming.values())[:6],
            "previous": previous if previous.year >= MIN_YEAR else None,
            "following": following if following.year <= MAX_YEAR else None,
            "reminders": ReminderService.agenda(user_id, now, zone),
            "planner_params": {key: value for key, value in filters.items() if key != "date"},
        }

    @staticmethod
    def agora(user_id, filters):
        if not NewsRepository.ready():
            return {"agora_ready": False, "news_sources": [], "articles": []}
        sources = [row for row in NewsRepository.sources(user_id)
                   if row["enabled"] and APPROVED_FEEDS.get(row["source_key"]) == row["feed_url"]]
        return {"agora_ready": True, "news_sources": sources,
                "articles": NewsRepository.items(user_id, [row["source_id"] for row in sources],
                                                 source_id=filters.get("source"),
                                                 category=filters.get("category", "")),
                "bookmarks": NewsRepository.bookmarks(user_id, limit=5),
                "last_refresh": max((row["last_successful_fetch_at"] for row in sources
                                     if row["last_successful_fetch_at"]), default=None)}
