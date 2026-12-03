from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.repositories.quote_repository import curated_quotes
from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import has_column
from app.routes.archive_access import owned_archive
from app.routes.entry_dialog import fragment_requested
from app.routes.study_access import form_candidate, owned_quiz, require_active, require_confirmation, study_access
from app.services.quiz_service import QuizService
from app.services.study_tokens import read


quizzes_bp = Blueprint("quizzes", __name__, url_prefix="/quizzes")


@quizzes_bp.route("/archives/<int:archive_id>/create", methods=["GET", "POST"])
@quizzes_bp.route("/<int:quiz_id>/edit", methods=["GET", "POST"])
@study_access
def edit_quiz(archive_id=None, quiz_id=None):
    quiz = owned_quiz(quiz_id) if quiz_id is not None else {}
    archive = owned_archive(quiz.get("archive_id", archive_id))
    require_active(archive)
    status = 200
    draft = quiz
    if request.method == "POST":
        draft = {key: request.form.get(key, "") for key in ("title", "description")}
        try:
            saved = QuizService.save_quiz(g.user.user_id, archive.archive_id, **draft, quiz_id=quiz_id,
                                          threshold=request.form.get("threshold", 75))
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Quiz saved.", "success")
            if fragment_requested():
                return _editor(owned_quiz(saved))
            return redirect(url_for("quizzes.quiz", quiz_id=saved))
    return render_template("study/metadata_form.html", archive=archive, draft=draft, label="Quiz",
                           editing=quiz_id is not None, name_field="title", dialog=fragment_requested(),
                           threshold_ready=has_column("quizzes", "passing_threshold"), quiz_data=quiz), status


@quizzes_bp.get("/<int:quiz_id>")
@study_access
def quiz(quiz_id):
    return _editor(owned_quiz(quiz_id))


def _editor(quiz):
    user_id = g.user.user_id
    quiz_id = quiz["quiz_id"]
    return render_template("study/quiz.html", quiz=quiz, archive=owned_archive(quiz["archive_id"]),
                           questions=Quizzes.questions(user_id, quiz_id),
                           attempts=Quizzes.attempts(user_id, quiz_id, limit=20),
                           order_ready=has_column("quiz_questions", "sort_order"),
                           best=Quizzes.best_score(user_id, quiz_id), dialog=fragment_requested(), wide_dialog=True)


@quizzes_bp.get("/<int:quiz_id>/history")
@study_access
def history(quiz_id):
    quiz = owned_quiz(quiz_id)
    page = request.args.get("page", 1, type=int)
    if not 1 <= page <= 100000:
        abort(404)
    user_id = g.user.user_id
    attempts = Quizzes.history_page(user_id, quiz_id, page)
    return render_template("study/history.html", quiz=quiz, archive=owned_archive(quiz["archive_id"]),
                           attempts=attempts[:20], page=page, has_next=len(attempts) > 20,
                           best=Quizzes.best_score(user_id, quiz_id))


@quizzes_bp.route("/<int:quiz_id>/questions/create", methods=["GET", "POST"])
@quizzes_bp.route("/<int:quiz_id>/questions/<int:question_id>/edit", methods=["GET", "POST"])
@study_access
def edit_question(quiz_id, question_id=None):
    quiz = owned_quiz(quiz_id)
    archive = owned_archive(quiz["archive_id"])
    require_active(archive)
    user_id = g.user.user_id
    question = {}
    if question_id is not None:
        question = next((item for item in Quizzes.questions(user_id, quiz_id) if item["question_id"] == question_id), None)
        if question is None:
            abort(404)
    status = 200
    if request.method == "POST":
        question = form_candidate(request.form, quiz=True) | {"topic": request.form.get("topic", "")}
        try:
            QuizService.save_question(user_id, quiz, question, question_id)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            flash("Question saved.", "success")
            if fragment_requested():
                return _editor(quiz)
            return redirect(url_for("quizzes.quiz", quiz_id=quiz_id))
    return render_template("study/item_form.html", archive=archive, card=question, quiz=True,
                           editing=question_id is not None, parent=quiz["title"], dialog=fragment_requested(),
                           quiz_data=quiz, topic_ready=has_column("quiz_questions", "topic")), status


@quizzes_bp.post("/<int:quiz_id>/questions/<int:question_id>/delete")
@study_access
def delete_question(quiz_id, question_id):
    quiz = owned_quiz(quiz_id)
    require_confirmation()
    try:
        QuizService.delete_question(g.user.user_id, quiz, question_id)
    except ValueError as error:
        abort(409, description=str(error))
    if fragment_requested():
        return _editor(quiz)
    return redirect(url_for("quizzes.quiz", quiz_id=quiz_id))


@quizzes_bp.get("/<int:quiz_id>/preview")
@study_access
def preview(quiz_id):
    owned_quiz(quiz_id)
    return redirect(url_for("quizzes.take", quiz_id=quiz_id))


@quizzes_bp.post("/<int:quiz_id>/questions/<int:question_id>/move")
@study_access
def move_question(quiz_id, question_id):
    quiz = owned_quiz(quiz_id)
    require_active(owned_archive(quiz["archive_id"]))
    direction = {"up": -1, "down": 1}.get(request.form.get("direction"))
    if direction is None:
        abort(400)
    if not has_column("quiz_questions", "sort_order"):
        abort(503)
    try:
        QuizService.move_question(g.user.user_id, quiz, question_id, direction)
    except ValueError as error:
        abort(409, description=str(error))
    return _editor(quiz) if fragment_requested() else redirect(url_for("quizzes.quiz", quiz_id=quiz_id))


@quizzes_bp.route("/<int:quiz_id>/take", methods=["GET", "POST"])
@study_access
def take(quiz_id):
    return _take(quiz_id, is_preview=False)


def _take(quiz_id, *, is_preview):
    quiz = owned_quiz(quiz_id)
    archive = owned_archive(quiz["archive_id"])
    if not is_preview:
        require_active(archive)
    user_id = g.user.user_id
    questions = Quizzes.questions(user_id, quiz_id)
    dialog = fragment_requested()
    begin = request.args.get("shuffle")
    selected_token = request.args.get("attempt", "")
    token = (selected_token or QuizService.start(user_id, quiz, questions, "yes" in request.args.getlist("shuffle"))
             if questions and (not dialog or begin is not None or selected_token) else "")
    if request.method == "GET" and not dialog and begin is not None and token and not selected_token:
        return redirect(url_for("quizzes.take", quiz_id=quiz_id, attempt=token))
    answers = {}
    status = 200
    if request.method == "POST":
        token = request.form.get("attempt_token", "")
        try:
            for key, values in request.form.lists():
                if key in ("csrf_token", "attempt_token"):
                    if len(values) != 1:
                        raise ValueError("Submit one copy of the quiz form.")
                    continue
                field = key.removeprefix("answer_")
                if (field == key or not field.isascii() or not field.isdecimal() or len(field) > 10
                        or len(values) != 1 or values[0] not in {"0", "1", "2", "3", "4", "5"}):
                    raise ValueError("Submit valid quiz answers.")
                question_id = int(field)
                if key != f"answer_{question_id}":
                    raise ValueError("Invalid quiz question.")
                answers[question_id] = int(values[0])
            attempt = QuizService.submit(user_id, quiz, token, answers)
        except ValueError as error:
            flash(str(error), "error")
            status = 400
        else:
            if dialog:
                return _result(quiz, attempt)
            return redirect(url_for("quizzes.result", quiz_id=quiz_id, attempt_id=attempt))
    if token:
        try:
            order = read("quiz-attempt", token, user_id)
            if order["quiz_id"] != quiz_id:
                raise ValueError("Use the form for this quiz.")
            questions = QuizService.ordered(questions, order)
        except ValueError:
            if status != 400:
                abort(400)
    public = [{key: row[key] for key in ("question_id", "question", "choices")} for row in questions]
    resume = url_for("quizzes.take", quiz_id=quiz_id, attempt=token) if token else None
    return render_template("study/take.html", archive=archive, quiz=quiz, questions=public, token=token,
                           answers=answers, is_preview=is_preview, dialog=dialog, wide_dialog=True,
                           resume_dialog=resume if dialog else None), status


@quizzes_bp.get("/<int:quiz_id>/attempts/<int:attempt_id>")
@study_access
def result(quiz_id, attempt_id):
    return _result(owned_quiz(quiz_id), attempt_id)


def _result(quiz, attempt_id):
    user_id = g.user.user_id
    attempt = Quizzes.attempt(user_id, quiz["quiz_id"], attempt_id)
    if attempt is None:
        abort(404)
    threshold = attempt.get("passing_threshold", 75)
    choice = "03-09" if attempt["correct_answers"] == attempt["total_questions"] else (
        "10-18" if attempt["score"] >= threshold else "10-05")
    quote = next((item for item in curated_quotes() if item.quote_id == choice and item.is_active), None)
    answers = Quizzes.answers(user_id, attempt_id)
    topics = {}
    for row in answers:
        topic = row["question_snapshot"].get("topic")
        if topic:
            bucket = topics.setdefault(topic, {"total": 0, "correct": 0})
            bucket["total"] += 1
            bucket["correct"] += bool(row["is_correct"])
    return render_template("study/result.html", archive=owned_archive(quiz["archive_id"]), quiz=quiz,
                           attempt=attempt, answers=answers, topics=topics, reflection_quote=quote,
                           best=Quizzes.best_score(user_id, quiz["quiz_id"]),
                           previous=Quizzes.previous_attempt(user_id, quiz["quiz_id"], attempt),
                           threshold=threshold, dialog=fragment_requested(), wide_dialog=True)
