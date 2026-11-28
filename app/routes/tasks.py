from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    g,
    abort
)

from app.utils.decorators import learner_required

from app.repositories.task_repository import (
    TaskRepository
)

from app.repositories.subject_repository import (
    SubjectRepository
)

from app.services.task_service import TaskService


tasks_bp = Blueprint(
    "tasks",
    __name__,
    url_prefix="/tasks"
)


@tasks_bp.get("/")
@learner_required
def index():

    status = request.args.get("status", "")

    if status and status not in TaskService.STATUSES:
        abort(400)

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

    return render_template(
        "tasks/form.html",
        task=task,
        subjects=subjects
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
                request.form.get("due_date", "")
            )

        except ValueError as error:

            flash(str(error), "error")

            return render_task_form(), 400

        flash("A new objective has been established.",
              "success")

        return redirect(url_for("tasks.index"))

    return render_task_form()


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
                request.form.get("due_date", "")
            )

        except ValueError as error:

            flash(str(error), "error")

            return render_task_form(task), 400

        flash("Objective updated.", "success")

        return redirect(url_for("tasks.index"))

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

    else:
        flash("Task progress updated.", "success")

    return redirect(url_for("tasks.index"))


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

    return redirect(url_for("tasks.index"))