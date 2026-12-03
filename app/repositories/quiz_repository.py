import json

from app.repositories.study_repository import has_column, select, write


class QuizRepository:
    QUIZZES = """
        SELECT q.*, a.name AS archive_name, a.color, a.is_archived
        FROM quizzes q JOIN archives a USING (user_id, archive_id) WHERE q.user_id=%s
    """

    @staticmethod
    def quiz(user_id, quiz_id, *, lock=False):
        return select(QuizRepository.QUIZZES + " AND q.quiz_id=%s" + (" FOR UPDATE" if lock else ""),
                      (user_id, quiz_id), one=True)

    @staticmethod
    def quizzes(user_id, archive_id=None):
        sql = """
            SELECT q.*, a.name AS archive_name, a.color, a.is_archived,
                (SELECT COUNT(*) FROM quiz_questions p WHERE p.user_id=q.user_id AND p.quiz_id=q.quiz_id)
                    AS question_count,
                (SELECT MAX(score) FROM quiz_attempts t WHERE t.user_id=q.user_id AND t.quiz_id=q.quiz_id)
                    AS best_score
            FROM quizzes q JOIN archives a USING (user_id, archive_id) WHERE q.user_id=%s
        """
        if archive_id is None:
            sql += " AND a.is_archived=FALSE"
            params = (user_id,)
        else:
            sql += " AND q.archive_id=%s"
            params = (user_id, archive_id)
        return select(sql + " ORDER BY a.name, q.title, q.quiz_id", params)

    @staticmethod
    def available_count(user_id, archive_id=None):
        sql = """
            SELECT COUNT(*) AS total FROM quizzes q JOIN archives a USING (user_id, archive_id)
            WHERE q.user_id=%s AND a.is_archived=FALSE AND EXISTS (
                SELECT 1 FROM quiz_questions p WHERE p.user_id=q.user_id AND p.quiz_id=q.quiz_id
            )
        """
        if archive_id is not None:
            sql += " AND q.archive_id=%s"
        return select(sql, (user_id,) if archive_id is None else (user_id, archive_id), one=True)["total"]

    @staticmethod
    def questions(user_id, quiz_id, *, lock=False):
        order = "sort_order IS NULL, sort_order, question_id" if has_column("quiz_questions", "sort_order") else "question_id"
        rows = select(f"""
            SELECT * FROM quiz_questions WHERE user_id=%s AND quiz_id=%s ORDER BY {order}
        """ + (" FOR UPDATE" if lock else ""), (user_id, quiz_id))
        for row in rows:
            row["choices"] = json.loads(row["choices"])
            if row["source_snapshot"]:
                row["source_snapshot"] = json.loads(row["source_snapshot"])
        return rows

    @staticmethod
    def reorder(user_id, quiz_id, questions):
        for position, question_id in enumerate(questions, 1):
            write("UPDATE quiz_questions SET sort_order=%s WHERE user_id=%s AND quiz_id=%s AND question_id=%s",
                  (position, user_id, quiz_id, question_id))

    @staticmethod
    def add_question(user_id, quiz_id, candidate, source=None):
        topic = has_column("quiz_questions", "topic")
        return write(f"""
            INSERT INTO quiz_questions
                (user_id, quiz_id, question, choices, correct_choice_index, explanation, source_snapshot{', topic' if topic else ''})
            VALUES (%s,%s,%s,%s,%s,%s,%s{', %s' if topic else ''})
        """, (user_id, quiz_id, candidate["question"], json.dumps(candidate["choices"]),
              candidate["correct_choice_index"], candidate["explanation"], json.dumps(source) if source else None,
              *((candidate.get("topic"),) if topic else ())))

    @staticmethod
    def save_quiz(user_id, archive_id, title, description, quiz_id, threshold=75):
        if quiz_id is None:
            quiz_id = write("INSERT INTO quizzes (user_id, archive_id, title, description) VALUES (%s,%s,%s,%s)",
                            (user_id, archive_id, title, description))
        else:
            write("UPDATE quizzes SET title=%s, description=%s WHERE user_id=%s AND archive_id=%s AND quiz_id=%s",
                  (title, description, user_id, archive_id, quiz_id))
        if has_column("quizzes", "passing_threshold"):
            write("UPDATE quizzes SET passing_threshold=%s WHERE user_id=%s AND quiz_id=%s", (threshold, user_id, quiz_id))
        return quiz_id

    @staticmethod
    def update_question(user_id, quiz_id, question_id, candidate):
        write("""
            UPDATE quiz_questions SET question=%s, choices=%s, correct_choice_index=%s, explanation=%s
            WHERE user_id=%s AND quiz_id=%s AND question_id=%s
        """, (candidate["question"], json.dumps(candidate["choices"]), candidate["correct_choice_index"],
              candidate["explanation"], user_id, quiz_id, question_id))
        if has_column("quiz_questions", "topic"):
            write("UPDATE quiz_questions SET topic=%s WHERE user_id=%s AND quiz_id=%s AND question_id=%s",
                  (candidate.get("topic"), user_id, quiz_id, question_id))

    @staticmethod
    def delete_question(user_id, quiz_id, question_id):
        write("DELETE FROM quiz_questions WHERE user_id=%s AND quiz_id=%s AND question_id=%s",
              (user_id, quiz_id, question_id))

    @staticmethod
    def add_attempt(user_id, quiz, submission_key, outcome, attempted_at):
        attempt = write("""
            INSERT INTO quiz_attempts
                (user_id, quiz_id, submission_key, quiz_title, total_questions, correct_answers, score, attempted_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (user_id, quiz["quiz_id"], submission_key, quiz["title"], outcome["total_questions"],
              outcome["correct_answers"], outcome["score"], attempted_at))
        if has_column("quiz_attempts", "passing_threshold"):
            write("UPDATE quiz_attempts SET passing_threshold=%s WHERE user_id=%s AND attempt_id=%s",
                  (quiz.get("passing_threshold", 75), user_id, attempt))
        return attempt

    @staticmethod
    def add_answer(user_id, attempt_id, position, snapshot, result):
        write("""
            INSERT INTO quiz_attempt_answers
                (user_id, attempt_id, position, question_snapshot, selected_choice_index, is_correct)
            VALUES (%s,%s,%s,%s,%s,%s)
        """, (user_id, attempt_id, position, json.dumps(snapshot),
              result["selected_choice_index"], result["is_correct"]))

    @staticmethod
    def has_draft(user_id, quiz_id, draft_id):
        return bool(select("""
            SELECT 1 FROM quiz_questions WHERE user_id=%s AND quiz_id=%s
            AND JSON_UNQUOTE(JSON_EXTRACT(source_snapshot, '$.draft_id'))=%s LIMIT 1
        """, (user_id, quiz_id, draft_id), one=True))

    @staticmethod
    def by_submission(user_id, submission_key):
        return select("""
            SELECT attempt_id FROM quiz_attempts WHERE user_id=%s AND submission_key=%s
        """, (user_id, submission_key), one=True)

    @staticmethod
    def attempts(user_id, quiz_id=None, *, limit=None):
        sql = """
            SELECT t.*, q.archive_id, a.name AS archive_name
            FROM quiz_attempts t JOIN quizzes q USING (user_id, quiz_id)
            JOIN archives a USING (user_id, archive_id) WHERE t.user_id=%s
        """
        params = [user_id]
        if quiz_id is None:
            sql += " AND a.is_archived=FALSE"
        else:
            sql += " AND t.quiz_id=%s"
            params.append(quiz_id)
        sql += " ORDER BY t.attempted_at DESC, t.attempt_id DESC"
        if limit is not None:
            sql += " LIMIT %s"
            params.append(limit)
        return select(sql, params)

    @staticmethod
    def best_score(user_id, quiz_id):
        return select("SELECT MAX(score) AS best FROM quiz_attempts WHERE user_id=%s AND quiz_id=%s",
                      (user_id, quiz_id), one=True)["best"]

    @staticmethod
    def history_page(user_id, quiz_id, page):
        return select("""
            SELECT * FROM quiz_attempts WHERE user_id=%s AND quiz_id=%s
            ORDER BY attempted_at DESC, attempt_id DESC LIMIT 21 OFFSET %s
        """, (user_id, quiz_id, (page - 1) * 20))

    @staticmethod
    def attempt(user_id, quiz_id, attempt_id):
        return select("SELECT * FROM quiz_attempts WHERE user_id=%s AND quiz_id=%s AND attempt_id=%s",
                      (user_id, quiz_id, attempt_id), one=True)

    @staticmethod
    def previous_attempt(user_id, quiz_id, attempt):
        return select("""
            SELECT attempt_id,score FROM quiz_attempts WHERE user_id=%s AND quiz_id=%s
             AND (attempted_at, attempt_id) < (%s,%s)
            ORDER BY attempted_at DESC,attempt_id DESC LIMIT 1
        """, (user_id, quiz_id, attempt["attempted_at"], attempt["attempt_id"]), one=True)

    @staticmethod
    def answers(user_id, attempt_id):
        rows = select("""
            SELECT * FROM quiz_attempt_answers WHERE user_id=%s AND attempt_id=%s ORDER BY position
        """, (user_id, attempt_id))
        for row in rows:
            row["question_snapshot"] = json.loads(row["question_snapshot"])
        return rows
