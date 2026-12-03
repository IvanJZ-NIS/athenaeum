from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    g,
    abort,
    make_response
)
from app.routes.entry_dialog import form_saved, fragment_requested

from app.utils.decorators import learner_required

from app.repositories.task_repository import (
    TaskRepository
)

from app.repositories.subject_repository import (
    SubjectRepository
)

from app.services.task_service import TaskService
from app.repositories.archive_repository import ArchiveRepository
from app.repositories.classification_repository import planner_links_ready
from app.repositories.study_repositories import planner_ready


tasks_bp = Blueprint(
    "tasks",
    __name__,
    url_prefix="/tasks"
)


def _planner_return(archive_id=None):
    if archive_id:
        return redirect(url_for("archives.detail", archive_id=archive_id, section="planner"))
    return redirect(url_for("tasks.index"))


@tasks_bp.get("/")
@learner_required
def index():

    status = request.args.get("status", "")

    if status and status not in TaskService.STATUSES:
        abort(400)
    if planner_links_ready() and planner_ready() and ArchiveRepository.is_ready():
        return redirect(url_for("calendar.index", type="task", status=status or None))

    tasks = TaskRepository.find_all(
        g.user.user_id,
        status or None
    )

    return render_template(
        "tasks/index.html",
        tasks=tasks,
        selected_status=status
    )


def render_task_form(task=None):

    subjects = SubjectRepository.find_all(
        g.user.user_id,
        include_archived=True
    )

    subjects = [
        subject for subject in subjects
        if not subject.is_archived
        or (
            task is not None
            and subject.subject_id == task.subject_id
        )
    ]

    linked = planner_links_ready() and ArchiveRepository.is_ready()
    archives = ArchiveRepository.find_all(g.user.user_id) if linked else []
    current_archive = task.archive_id if task else request.args.get("archive_id", type=int)
    if linked and current_archive and not any(a.archive_id == current_archive for a in archives):
        archive = ArchiveRepository.find_by_id(g.user.user_id, current_archive)
        if archive and task and task.archive_id == current_archive:
            archives.append(archive)
        else:
            abort(404)
    if current_archive and request.method == "GET" and not task:
        initial_archive = next((a for a in archives if a.archive_id == current_archive), None)
    else:
        initial_archive = None
    return render_template(
        "tasks/form.html",
        task=task,
        subjects=subjects, archives=archives, current_archive=current_archive, linked=linked,
        initial_subject=initial_archive.subject_id if initial_archive else None,
        dialog=task is None and fragment_requested(),
    )


@tasks_bp.route("/create", methods=["GET", "POST"])
@learner_required
def create():

    if request.method == "POST":

        try:
            TaskService.create(
                g.user.user_id,
                request.form.get("subject_id", ""),
                request.form.get("title", ""),
                request.form.get("description", ""),
                request.form.get("priority", "Medium"),
                request.form.get("due_date", ""),
                request.form.get("archive_id"),
            )

        except ValueError as error:

            flash(str(error), "error")

            return make_response(render_task_form(), 400, {"Cache-Control": "private, no-store"})

        flash("A new objective has been established.",
              "success")

        if fragment_requested():
            return form_saved()
        return _planner_return(request.form.get("archive_id", type=int))

    return make_response(render_task_form(), 200, {"Cache-Control": "private, no-store"})


@tasks_bp.route(
    "/<int:task_id>/edit",
    methods=["GET", "POST"]
)
@learner_required
def edit(task_id):

    task = TaskRepository.find_by_id(
        g.user.user_id,
        task_id
    )

    if task is None:
        abort(404)

    if request.method == "POST":

        try:
            TaskService.update(
                g.user.user_id,
                task_id,
                request.form.get("subject_id", ""),
                request.form.get("title", ""),
                request.form.get("description", ""),
                request.form.get("priority", "Medium"),
                request.form.get("due_date", ""),
                request.form.get("archive_id"),
            )

        except ValueError as error:

            flash(str(error), "error")

            return render_task_form(task), 400

        flash("Objective updated.", "success")

        return _planner_return(request.form.get("archive_id", type=int)
                               if "archive_id" in request.form else task.archive_id)

    return render_task_form(task)


@tasks_bp.post("/<int:task_id>/status")
@learner_required
def update_status(task_id):

    task = TaskRepository.find_by_id(
        g.user.user_id,
        task_id
    )

    if task is None:
        abort(404)

    try:
        TaskService.update_status(
            g.user.user_id,
            task_id,
            request.form.get("status", "")
        )

    except ValueError as error:

        flash(str(error), "error")
        if fragment_requested():
            return str(error), 400

    else:
        flash("Task progress updated.", "success")
        if fragment_requested():
            return form_saved()

    if request.form.get("return_desk") == "yes":
        return redirect(url_for("main.dashboard") + "#upcoming-heading")
    return _planner_return(task.archive_id if request.form.get("return_archive") == "yes" else None)


@tasks_bp.post("/<int:task_id>/delete")
@learner_required
def delete(task_id):

    task = TaskRepository.find_by_id(
        g.user.user_id,
        task_id
    )

    if task is None:
        abort(404)

    TaskRepository.delete(
        g.user.user_id,
        task_id
    )

    flash("Task removed.", "success")

    return _planner_return(task.archive_id if request.form.get("return_archive") == "yes" else None)
