from datetime import timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.models.study_session import clock_now
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.calendar_repository import CalendarRepository
from app.repositories.classification_repository import planner_links_ready
from app.repositories.subject_repository import SubjectRepository
from app.repositories.task_repository import TaskRepository
from app.routes.planner_access import planner_access
from app.routes.entry_dialog import form_saved, fragment_requested
from app.routes.archive_access import owned_archive
from app.services.calendar_service import CalendarService, PlannerFilter
from app.services.planner_time import local_time, optional_id, parse_date
from app.services.reminder_service import ReminderService


calendar_bp = Blueprint("calendar", __name__, url_prefix="/calendar")


def _owned(event_id):
    event = CalendarRepository.find(g.user.user_id, event_id)
    if event is None:
        abort(404)
    return event


def _today():
    return local_time(clock_now(), g.planner_zone).date()


@calendar_bp.get("/")
@planner_access
def index():
    return render_template("calendar/index.html", **planner_context(g.planner_zone))


@calendar_bp.get("/agenda")
@planner_access
def agenda():
    archive_id = request.args.get("archive_id", type=int)
    archive = owned_archive(archive_id) if archive_id is not None else None
    context = planner_context(g.planner_zone, archive)
    if not fragment_requested():
        return redirect(url_for(context["planner_endpoint"], date=context["calendar"]["selected"].isoformat(),
                                view=context["calendar"]["view"], _anchor="planner-calendar", **context["params"]))
    return render_template("calendar/day_dialog.html", **context)


def planner_context(zone, archive=None):
    now = clock_now()
    today = local_time(now, zone).date()
    user_id = g.user.user_id
    linked = planner_links_ready()
    try:
        selected = CalendarService.period_date(request.args, today)
        archive_id = archive.archive_id if archive else optional_id(request.args.get("archive_id"))
        label_id = optional_id(request.args.get("label_id"))
    except ValueError as error:
        abort(400, description=str(error))
    scoped_archive = archive or (ArchiveRepository.find_by_id(user_id, archive_id) if archive_id is not None else None)
    if archive_id is not None and not scoped_archive:
        abort(404)
    if archive_id is not None and not linked:
        abort(409, description="Apply migration 009 to filter the Planner by archive.")
    if label_id is not None and not SubjectRepository.find_by_id(user_id, label_id):
        abort(404)
    entry_type = request.args.get("type", "")
    types = (("task", "Tasks"), ("event", "Calendar events"), ("study", "Completed study"),
             *((item, item) for item in CalendarService.event_types(linked)))
    if entry_type and entry_type not in dict(types):
        abort(400)
    task_status = request.args.get("status", "")
    if task_status and task_status not in ("Pending", "In Progress", "Completed"):
        abort(400)
    filters = PlannerFilter(archive_id, label_id, entry_type, task_status)
    tasks = TaskRepository.find_all(user_id, task_status or None) if entry_type in ("", "task") else []
    labels = CalendarService.archive_labels(user_id, {task.archive_id for task in tasks if task.archive_id})
    tasks = [task for task in tasks if filters.matches("task", task.archive_id, task.subject_id,
                                                    labels.get(task.archive_id, ()), status=task.status)]
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 100000:
        abort(404)
    page_start = (page - 1) * 20
    upcoming = {}
    for day, entries in CalendarService.items(user_id, today, today + timedelta(days=14), zone, filters).items():
        for item in entries:
            if item.source != "study" and not item.completed:
                upcoming.setdefault(item.key, (day, item))
    view = request.args.get("view", "month")
    if view not in CalendarService.VIEWS:
        abort(400)
    params = {"archive_id": archive_id, "label_id": label_id, "type": entry_type or None, "status": task_status or None}
    if archive:
        params["section"] = "planner"
    return {
        "calendar": CalendarService.period(user_id, selected, zone, filters, view),
        "today": today, "zone": zone, "reminders": ReminderService.agenda(user_id, now, zone, filters),
        "filters": filters, "types": types, "task_status": task_status, "params": params,
        "planner_endpoint": "archives.detail" if archive else "calendar.index",
        "planner_archives": ArchiveRepository.find_all(user_id) + ArchiveRepository.find_all(user_id, archived=True) if linked and not archive else [],
        "planner_labels": SubjectRepository.find_all(user_id, include_archived=True),
        "tasks": tasks[page_start:page_start + 20], "page": page, "has_next": len(tasks) > page_start + 20,
        "upcoming": list(upcoming.values())[:8], "linked": linked,
        "can_create": not scoped_archive or not scoped_archive.is_archived,
    }


@calendar_bp.get("/new")
@planner_access
def new_entry():
    archive_id = request.args.get("archive_id", type=int)
    label_id = request.args.get("label_id", type=int)
    selected = request.args.get("date") or _today().isoformat()
    try:
        parse_date(selected)
    except ValueError as error:
        abort(400, description=str(error))
    archive = ArchiveRepository.find_by_id(g.user.user_id, archive_id) if archive_id else None
    if archive_id and (not archive or archive.is_archived):
        abort(404)
    event_types = CalendarService.event_types(planner_links_ready())
    entry_type = request.args.get("entry_type")
    if entry_type:
        if entry_type not in (*event_types, "task"):
            abort(400)
        options = dict(archive_id=archive_id, label_id=label_id, date=selected)
        if entry_type == "task":
            return redirect(url_for("tasks.create", **options))
        return redirect(url_for("calendar.edit", type=entry_type, **options))
    return render_template("calendar/new_entry.html", archive=archive, date=selected, label_id=label_id,
                           event_types=event_types, dialog=fragment_requested())


@calendar_bp.route("/create", methods=["GET", "POST"])
@calendar_bp.route("/<int:event_id>/edit", methods=["GET", "POST"])
@planner_access
def edit(event_id=None):
    record = _owned(event_id) if event_id is not None else {}
    user_id, zone = g.user.user_id, g.planner_zone
    linked = planner_links_ready()
    types = CalendarService.event_types(linked)
    draft = dict(record)
    response_status = 200
    if request.method == "POST":
        draft = request.form
        try:
            event_id = CalendarService.save(user_id, draft, zone, event_id)
        except ValueError as error:
            flash(str(error), "error")
            response_status = 400
        else:
            if not record and fragment_requested():
                flash("Calendar entry saved.", "success")
                return form_saved()
            return redirect(url_for("calendar.detail", event_id=event_id))
    elif record:
        for field in ("start_at", "end_at", "reminder_at"):
            value = record[field]
            if value and record["is_all_day"] and field != "reminder_at":
                draft[field.replace("_at", "_date")] = value.date().isoformat()
                draft[field] = ""
            elif value:
                draft[field] = local_time(value, zone).strftime("%Y-%m-%dT%H:%M:%S")
    else:
        try:
            selected = parse_date(request.args["date"]) if "date" in request.args else _today()
        except ValueError as error:
            abort(400, description=str(error))
        event_type = request.args.get("type", "Personal")
        if event_type not in types:
            abort(400)
        archive_id = request.args.get("archive_id", type=int)
        if archive_id and not linked:
            abort(409, description="Apply migration 009 to link events to archives.")
        archive = ArchiveRepository.find_by_id(user_id, archive_id) if archive_id else None
        if archive_id and (not archive or archive.is_archived):
            abort(404)
        draft.update(start_date=selected.isoformat(), start_at=selected.isoformat() + "T09:00",
                     is_all_day=event_type != CalendarService.PLANNED_STUDY,
                     event_type=event_type, color="#5C6146", archive_id=archive_id,
                     subject_id=request.args.get("label_id", type=int) or (archive.subject_id if archive else None))
    subjects = [s for s in SubjectRepository.find_all(user_id, include_archived=True)
                if not s.is_archived or s.subject_id == record.get("subject_id")]
    archives = ArchiveRepository.find_all(user_id) if linked else []
    if record.get("archive_id") and not any(a.archive_id == record["archive_id"] for a in archives):
        existing = ArchiveRepository.find_by_id(user_id, record["archive_id"])
        if existing:
            archives.append(existing)
    return render_template("calendar/form.html", record=record, draft=draft, zone=zone, types=types,
                           linked=linked, archives=archives, subjects=subjects,
                           tasks=TaskRepository.find_all(user_id), dialog=not record and fragment_requested()), response_status


@calendar_bp.get("/<int:event_id>")
@planner_access
def detail(event_id):
    event = _owned(event_id)
    archive = ArchiveRepository.find_by_id(g.user.user_id, event["archive_id"]) if event.get("archive_id") else None
    return render_template("calendar/detail.html", event=event, zone=g.planner_zone, event_archive=archive)


@calendar_bp.post("/<int:event_id>/<action>")
@planner_access
def change(event_id, action):
    if action not in ("complete", "reopen", "dismiss", "delete"):
        abort(404)
    event = _owned(event_id)
    if action == "delete" and request.form.get("confirm") != "yes":
        abort(400, description="Confirm deletion first.")
    try:
        CalendarService.change(g.user.user_id, event_id, action)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("calendar.index"))
    if action == "delete" or request.form.get("return_to_calendar") == "yes":
        if request.form.get("return_desk") == "yes":
            return redirect(url_for("main.dashboard") + "#desk-planner")
        if event.get("archive_id") and request.form.get("return_archive") == "yes":
            return redirect(url_for("archives.detail", archive_id=event["archive_id"], section="planner"))
        return redirect(url_for("calendar.index"))
    return redirect(url_for("calendar.detail", event_id=event_id))
