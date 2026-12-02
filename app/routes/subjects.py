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

from app.routes.entry_dialog import fragment_requested
from app.utils.decorators import learner_required
from app.repositories.subject_repository import (
    SubjectRepository
)
from app.services.subject_service import SubjectService


subjects_bp = Blueprint(
    "subjects",
    __name__,
    url_prefix="/subjects"
)


@subjects_bp.get("/")
@learner_required
def index():
    return redirect(url_for("archives.labels", q=request.args.get("q")))


def labels_page():
    search = request.args.get("q", "").strip()
    if len(search) > 150:
        abort(400)
    subjects = SubjectRepository.find_all(
        g.user.user_id,
        include_archived=True
    )

    return render_template(
        "subjects/index.html",
        subjects=[item for item in subjects if search.casefold() in item.name.casefold()], search=search,
        dialog=fragment_requested(),
    )


def _label_form(subject=None, status=200):
    return make_response(render_template("subjects/form.html", subject=subject, dialog=fragment_requested()),
                         status, {"Cache-Control": "private, no-store"})


def _label_saved(message):
    flash(message, "success")
    if fragment_requested():
        return labels_page(), {"Cache-Control": "private, no-store"}
    return redirect(url_for("subjects.index"))


@subjects_bp.route("/create", methods=["GET", "POST"])
@learner_required
def create():

    if request.method == "POST":

        try:
            SubjectService.create(
                g.user.user_id,
                request.form.get("name", ""),
                request.form.get("description", ""),
                request.form.get("color", "#5C6146")
            )

        except ValueError as error:

            flash(str(error), "error")

            return _label_form(status=400)

        return _label_saved("Classification created.")

    return _label_form()


@subjects_bp.route(
    "/<int:subject_id>/edit",
    methods=["GET", "POST"]
)
@learner_required
def edit(subject_id):

    subject = SubjectRepository.find_by_id(
        g.user.user_id,
        subject_id
    )

    if subject is None:
        abort(404)

    if request.method == "POST":

        try:
            SubjectService.update(
                g.user.user_id,
                subject_id,
                request.form.get("name", ""),
                request.form.get("description", ""),
                request.form.get("color", "#5C6146")
            )

        except ValueError as error:

            flash(str(error), "error")

            return _label_form(subject, 400)

        return _label_saved("Classification updated.")

    return _label_form(subject)


@subjects_bp.post("/<int:subject_id>/archive")
@learner_required
def archive(subject_id):

    subject = SubjectRepository.find_by_id(
        g.user.user_id,
        subject_id
    )

    if subject is None:
        abort(404)

    SubjectRepository.set_archived(
        g.user.user_id,
        subject_id,
        True
    )

    return _label_saved("Classification deactivated.")


@subjects_bp.post("/<int:subject_id>/restore")
@learner_required
def restore(subject_id):

    subject = SubjectRepository.find_by_id(
        g.user.user_id,
        subject_id
    )

    if subject is None:
        abort(404)

    SubjectRepository.set_archived(
        g.user.user_id,
        subject_id,
        False
    )

    return _label_saved("Classification restored.")
