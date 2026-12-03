from hashlib import sha256
import json
from random import SystemRandom
from uuid import uuid4

from app.repositories.quiz_repository import QuizRepository as Quizzes
from app.repositories.study_repository import utc_now
from app.services.archive_service import ArchiveService
from app.services.generation.contracts import validate_candidates, validate_study_metadata
from app.services.planner_time import text_field
from app.services.study_tokens import issue, read


class QuizService:
    MAX_QUESTIONS = 50

    @staticmethod
    def calculate_score(questions, submitted_answers):
        """Score against authoritative questions. An incomplete attempt is rejected."""
        if not questions:
            raise ValueError("The quiz contains no questions.")
        ids = {question["question_id"] for question in questions}
        if (type(submitted_answers) is not dict
                or any(type(key) is not int for key in submitted_answers)
                or submitted_answers.keys() != ids):
            raise ValueError("Answer every question using the current quiz form.")
        results = []
        for question in questions:
            question_id = question["question_id"]
            selected = submitted_answers[question_id]
            if type(selected) is not int or not 0 <= selected < len(question["choices"]):
                raise ValueError("Missing or invalid quiz answer.")
            results.append({
                "question_id": question_id, "selected_choice_index": selected,
                "is_correct": selected == question["correct_choice_index"],
            })
        correct = sum(item["is_correct"] for item in results)
        return {"total_questions": len(questions), "correct_answers": correct,
                "score": round(correct * 100 / len(questions), 2), "results": results}

    @staticmethod
    def save_quiz(user_id, archive_id, title, description, quiz_id=None, threshold=75):
        title, description = validate_study_metadata(title, description)
        try:
            threshold = int(threshold)
        except (TypeError, ValueError):
            raise ValueError("Enter a passing threshold from 1 to 100.") from None
        if not 1 <= threshold <= 100:
            raise ValueError("Enter a passing threshold from 1 to 100.")
        with ArchiveService.atomic_edit(user_id, archive_id):
            return Quizzes.save_quiz(user_id, archive_id, title, description, quiz_id, threshold)

    @classmethod
    def save_question(cls, user_id, quiz, candidate, question_id=None):
        topic = text_field(candidate.get("topic"), "Topic", 100)
        candidate, = validate_candidates([candidate], 1, quiz=True)
        candidate["topic"] = topic or None
        with ArchiveService.atomic_edit(user_id, quiz["archive_id"]):
            current = Quizzes.questions(user_id, quiz["quiz_id"], lock=True)
            if question_id is None:
                cls.check_capacity(current, 1)
                return Quizzes.add_question(user_id, quiz["quiz_id"], candidate)
            if not any(row["question_id"] == question_id for row in current):
                raise ValueError("This question no longer exists.")
            Quizzes.update_question(user_id, quiz["quiz_id"], question_id, candidate)
            return question_id

    @classmethod
    def check_capacity(cls, existing, additions):
        if len(existing) + additions > cls.MAX_QUESTIONS:
            raise ValueError(f"A quiz can contain at most {cls.MAX_QUESTIONS} questions.")

    @staticmethod
    def delete_question(user_id, quiz, question_id):
        with ArchiveService.atomic_edit(user_id, quiz["archive_id"]):
            Quizzes.delete_question(user_id, quiz["quiz_id"], question_id)

    @staticmethod
    def move_question(user_id, quiz, question_id, direction):
        with ArchiveService.atomic_edit(user_id, quiz["archive_id"]):
            ids = [row["question_id"] for row in Quizzes.questions(user_id, quiz["quiz_id"], lock=True)]
            if question_id not in ids:
                raise ValueError("This question no longer exists.")
            index = ids.index(question_id)
            destination = index + direction
            if 0 <= destination < len(ids):
                ids[index], ids[destination] = ids[destination], ids[index]
                Quizzes.reorder(user_id, quiz["quiz_id"], ids)

    @staticmethod
    def _version(quiz, questions):
        document = [quiz["title"], quiz["description"], quiz.get("passing_threshold", 75), questions]
        return sha256(json.dumps(document, sort_keys=True).encode("utf-8")).hexdigest()

    @classmethod
    def start(cls, user_id, quiz, questions, shuffle=False):
        order = [question["question_id"] for question in questions]
        if shuffle:
            SystemRandom().shuffle(order)
        return issue("quiz-attempt", {"user_id": user_id, "quiz_id": quiz["quiz_id"],
                                      "id": uuid4().hex, "version": cls._version(quiz, questions), "order": order})

    @classmethod
    def submit(cls, user_id, quiz, token, submitted_answers):
        draft = read("quiz-attempt", token, user_id)
        quiz_id = quiz["quiz_id"]
        if draft["quiz_id"] != quiz_id:
            raise ValueError("Use the form for this quiz.")
        with ArchiveService.atomic_edit(user_id, quiz["archive_id"]):
            previous = Quizzes.by_submission(user_id, draft["id"])
            if previous:
                return previous["attempt_id"]
            current = Quizzes.quiz(user_id, quiz_id, lock=True)
            if current is None:
                raise ValueError("This quiz is no longer available.")
            questions = Quizzes.questions(user_id, quiz_id, lock=True)
            if cls._version(current, questions) != draft["version"]:
                raise ValueError("The quiz was edited while you were taking it. Start a fresh attempt.")
            questions = cls.ordered(questions, draft)
            outcome = cls.calculate_score(questions, submitted_answers)
            attempt_id = Quizzes.add_attempt(user_id, current, draft["id"], outcome, utc_now())
            for position, (question, result) in enumerate(zip(questions, outcome["results"]), start=1):
                snapshot = {key: value for key, value in question.items() if key not in ("user_id", "quiz_id")}
                Quizzes.add_answer(user_id, attempt_id, position, snapshot, result)
            return attempt_id

    @staticmethod
    def ordered(questions, draft):
        lookup = {item["question_id"]: item for item in questions}
        return [lookup[key] for key in draft.get("order", list(lookup)) if key in lookup]
