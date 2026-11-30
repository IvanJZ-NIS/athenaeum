"""Check the actual schema visible to the configured application account."""

import sys

from mysql.connector import Error

from app import create_app
from app.database import get_db


EXPECTED_COLUMNS = {
    "users": {
        "user_id": "int unsigned", "username": "varchar(50)", "display_name": "varchar(100)",
        "email": "varchar(254)", "password_hash": "varchar(255)", "role": "enum('learner','admin')",
        "is_active": "tinyint(1)", "created_at": "timestamp",
    },
    "support_requests": {
        "request_id": "int unsigned", "user_id": "int unsigned",
        "category": "enum('Technical Issue','Feature Suggestion','Account Assistance','General Support')",
        "subject": "varchar(150)", "description": "text", "status": "enum('Pending','In Review','Resolved')",
        "admin_response": "text", "reviewed_by": "int unsigned", "reviewed_at": "datetime",
        "created_at": "timestamp", "updated_at": "timestamp",
    },
    "subjects": {
        "subject_id": "int unsigned", "user_id": "int unsigned", "name": "varchar(100)",
        "description": "text", "color": "varchar(7)", "is_archived": "tinyint(1)",
        "created_at": "timestamp", "updated_at": "timestamp",
    },
    "tasks": {
        "task_id": "int unsigned", "user_id": "int unsigned", "subject_id": "int unsigned",
        "title": "varchar(150)", "description": "text", "priority": "enum('Low','Medium','High')",
        "status": "enum('Pending','In Progress','Completed')", "due_date": "date",
        "completed_at": "datetime", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "archives": {
        "archive_id": "int unsigned", "user_id": "int unsigned", "subject_id": "int unsigned",
        "name": "varchar(150)", "description": "text", "color": "varchar(7)",
        "is_archived": "tinyint(1)", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "notes": {
        "note_id": "int unsigned", "user_id": "int unsigned", "archive_id": "int unsigned",
        "subject_id": "int unsigned", "title": "varchar(150)", "content": "mediumtext",
        "is_pinned": "tinyint(1)", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "materials": {
        "material_id": "int unsigned", "user_id": "int unsigned", "archive_id": "int unsigned",
        "subject_id": "int unsigned", "title": "varchar(150)", "original_filename": "varchar(255)",
        "stored_filename": "varchar(255)", "mime_type": "varchar(100)", "file_size": "bigint unsigned",
        "description": "text", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "document_summaries": {
        "summary_id": "int unsigned", "user_id": "int unsigned", "material_id": "int unsigned",
        "body": "json", "provider": "varchar(40)", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "flashcard_decks": {
        "deck_id": "int unsigned", "user_id": "int unsigned", "archive_id": "int unsigned",
        "name": "varchar(150)", "description": "text", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "flashcards": {
        "card_id": "int unsigned", "user_id": "int unsigned", "deck_id": "int unsigned",
        "question": "text", "answer": "text", "explanation": "text", "source_snapshot": "json",
        "learning_state": "enum('New','Learning','Review','Relearning')", "due_at": "datetime",
        "interval_days": "int unsigned", "ease_factor": "decimal(4,2)", "repetitions": "int unsigned",
        "lapse_count": "int unsigned", "last_reviewed_at": "datetime", "revision": "bigint unsigned",
        "created_at": "timestamp",
    },
    "flashcard_review_logs": {
        "review_id": "bigint unsigned", "user_id": "int unsigned", "card_id": "int unsigned",
        "rating": "enum('Again','Hard','Good','Easy')", "previous_state": "json", "updated_state": "json",
        "reviewed_at": "datetime", "session_key": "char(32)",
    },
    "quizzes": {
        "quiz_id": "int unsigned", "user_id": "int unsigned", "archive_id": "int unsigned",
        "title": "varchar(150)", "description": "text", "created_at": "timestamp", "updated_at": "timestamp",
    },
    "quiz_questions": {
        "question_id": "int unsigned", "user_id": "int unsigned", "quiz_id": "int unsigned",
        "question": "text", "choices": "json", "correct_choice_index": "tinyint unsigned",
        "explanation": "text", "source_snapshot": "json",
    },
    "quiz_attempts": {
        "attempt_id": "bigint unsigned", "user_id": "int unsigned", "quiz_id": "int unsigned",
        "submission_key": "char(32)", "quiz_title": "varchar(150)", "total_questions": "smallint unsigned",
        "correct_answers": "smallint unsigned", "score": "decimal(5,2)", "attempted_at": "datetime",
    },
    "quiz_attempt_answers": {
        "user_id": "int unsigned", "attempt_id": "bigint unsigned", "position": "smallint unsigned",
        "question_snapshot": "json", "selected_choice_index": "tinyint unsigned", "is_correct": "tinyint(1)",
    },
}
EXPECTED_INDEXES = {
    ("users", "username", True), ("users", "email", True),
    ("support_requests", "status", False), ("support_requests", "user_id", False),
    ("subjects", "user_id,name", True), ("subjects", "user_id,subject_id", True),
    ("tasks", "user_id,status", False), ("tasks", "user_id,due_date", False),
    ("archives", "user_id,name", True), ("archives", "user_id,archive_id", True),
    ("archives", "user_id,is_archived,updated_at", False), ("notes", "user_id,note_id", True),
    ("notes", "user_id,archive_id,is_pinned,updated_at", False),
    ("materials", "user_id,material_id", True), ("materials", "stored_filename", True),
    ("materials", "user_id,archive_id,updated_at", False),
    ("document_summaries", "user_id,material_id", True), ("document_summaries", "user_id,summary_id", True),
    ("flashcard_decks", "user_id,deck_id", True), ("flashcard_decks", "user_id,archive_id", False),
    ("flashcards", "user_id,card_id", True), ("flashcards", "user_id,due_at", False),
    ("flashcard_review_logs", "user_id,session_key,card_id", True),
    ("flashcard_review_logs", "user_id,reviewed_at", False),
    ("quizzes", "user_id,quiz_id", True), ("quizzes", "user_id,archive_id", False),
    ("quiz_questions", "user_id,quiz_id,question_id", False),
    ("quiz_attempts", "user_id,attempt_id", True), ("quiz_attempts", "user_id,submission_key", True),
    ("quiz_attempts", "user_id,quiz_id,attempted_at", False), ("quiz_attempts", "user_id,attempted_at", False),
}
EXPECTED_RELATIONSHIPS = {
    ("support_requests", "user_id", "users", "user_id", "CASCADE"),
    ("support_requests", "reviewed_by", "users", "user_id", "SET NULL"),
    ("subjects", "user_id", "users", "user_id", "CASCADE"),
    ("tasks", "user_id", "users", "user_id", "CASCADE"),
    ("tasks", "user_id,subject_id", "subjects", "user_id,subject_id", "CASCADE"),
    ("archives", "user_id", "users", "user_id", "CASCADE"),
    ("archives", "user_id,subject_id", "subjects", "user_id,subject_id", "NO ACTION"),
    ("notes", "user_id", "users", "user_id", "CASCADE"),
    ("notes", "user_id,archive_id", "archives", "user_id,archive_id", "NO ACTION"),
    ("materials", "user_id", "users", "user_id", "CASCADE"),
    ("materials", "user_id,archive_id", "archives", "user_id,archive_id", "NO ACTION"),
    ("document_summaries", "user_id,material_id", "materials", "user_id,material_id", "CASCADE"),
    ("flashcard_decks", "user_id,archive_id", "archives", "user_id,archive_id", "CASCADE"),
    ("flashcards", "user_id,deck_id", "flashcard_decks", "user_id,deck_id", "CASCADE"),
    ("flashcard_review_logs", "user_id,card_id", "flashcards", "user_id,card_id", "CASCADE"),
    ("quizzes", "user_id,archive_id", "archives", "user_id,archive_id", "CASCADE"),
    ("quiz_questions", "user_id,quiz_id", "quizzes", "user_id,quiz_id", "CASCADE"),
    ("quiz_attempts", "user_id,quiz_id", "quizzes", "user_id,quiz_id", "CASCADE"),
    ("quiz_attempt_answers", "user_id,attempt_id", "quiz_attempts", "user_id,attempt_id", "CASCADE"),
}
PRIMARY_KEYS = {
    "users": "user_id", "support_requests": "request_id", "subjects": "subject_id", "tasks": "task_id",
    "archives": "archive_id", "notes": "note_id", "materials": "material_id", "document_summaries": "summary_id",
    "flashcard_decks": "deck_id", "flashcards": "card_id", "flashcard_review_logs": "review_id",
    "quizzes": "quiz_id", "quiz_questions": "question_id", "quiz_attempts": "attempt_id",
    "quiz_attempt_answers": "user_id,attempt_id,position",
}


def inspect_schema(cursor):
    """Compare live metadata by column and key structure, independent of constraint names."""
    issues = []
    cursor.execute("""
        SELECT TABLE_NAME, ENGINE FROM INFORMATION_SCHEMA.TABLES
        WHERE TABLE_SCHEMA = DATABASE()
    """)
    tables = dict(cursor.fetchall())

    cursor.execute("""
        SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, EXTRA
        FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE()
    """)
    columns = {
        (table, column): (column_type, nullable, extra)
        for table, column, column_type, nullable, extra in cursor.fetchall()
    }
    for table, expected in EXPECTED_COLUMNS.items():
        if table not in tables:
            issues.append(f"Missing table: {table}")
            continue
        if tables[table] != "InnoDB":
            issues.append(f"{table} must use InnoDB")
        for column, expected_type in expected.items():
            actual_type, nullable, extra = columns.get((table, column), (None, None, None))
            if actual_type is None:
                issues.append(f"Missing column: {table}.{column}")
            elif actual_type != expected_type:
                issues.append(f"{table}.{column} has type {actual_type}; expected {expected_type}")
            if column == PRIMARY_KEYS[table] and extra is not None and "auto_increment" not in extra:
                issues.append(f"{table}.{column} must auto-increment")
            if (table, column) in {
                ("tasks", "subject_id"), ("tasks", "due_date"), ("tasks", "completed_at"),
                ("support_requests", "reviewed_by"),
            } and nullable == "NO":
                issues.append(f"{table}.{column} must allow NULL")
            if column == "archive_id" and table in {"notes", "materials"} and nullable == "YES":
                issues.append(f"{table}.archive_id must be required after migration 005")

    cursor.execute("""
        SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE,
               GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX)
        FROM INFORMATION_SCHEMA.STATISTICS WHERE TABLE_SCHEMA = DATABASE()
        GROUP BY TABLE_NAME, INDEX_NAME, NON_UNIQUE
        HAVING COUNT(SUB_PART) = 0
    """)
    indexes = cursor.fetchall()
    primary = {table: columns for table, name, _, columns in indexes if name == "PRIMARY"}
    for table, column in PRIMARY_KEYS.items():
        if table in tables and primary.get(table) != column:
            issues.append(f"Missing primary key: {table} ({column})")
    actual_indexes = {(table, columns, not non_unique) for table, _, non_unique, columns in indexes}
    for table, columns, unique in sorted(EXPECTED_INDEXES - actual_indexes):
        if table in tables:
            issues.append(f"Missing {'unique ' if unique else ''}index: {table} ({columns})")

    cursor.execute("""
        SELECT k.TABLE_NAME, GROUP_CONCAT(k.COLUMN_NAME ORDER BY k.ORDINAL_POSITION),
               k.REFERENCED_TABLE_NAME,
               GROUP_CONCAT(k.REFERENCED_COLUMN_NAME ORDER BY k.ORDINAL_POSITION), r.DELETE_RULE
        FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE k
        JOIN INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS r
          ON r.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA
          AND r.TABLE_NAME = k.TABLE_NAME AND r.CONSTRAINT_NAME = k.CONSTRAINT_NAME
        WHERE k.TABLE_SCHEMA = DATABASE() AND k.REFERENCED_TABLE_SCHEMA = DATABASE()
        GROUP BY k.TABLE_NAME, k.CONSTRAINT_NAME, k.REFERENCED_TABLE_NAME, r.DELETE_RULE
    """)
    for table, columns, parent, parent_columns, rule in sorted(EXPECTED_RELATIONSHIPS - set(cursor.fetchall())):
        if table in tables:
            issues.append(f"Missing foreign key: {table} ({columns}) to {parent} ({parent_columns}) ON DELETE {rule}")

    return sorted(tables), issues


def main():
    try:
        app = create_app()
        print(f"Configured endpoint: {app.config['DB_HOST']}:{app.config['DB_PORT']}")
        print("Dedicated account:", "no (root)" if app.config["DB_USER"].lower() == "root" else "yes")
        with app.app_context(), get_db().cursor() as cursor:
            cursor.execute("SELECT DATABASE(), VERSION(), @@hostname, @@port")
            database, version, hostname, port = cursor.fetchone()
            print(f"Connected to {database} on {hostname}:{port} (MySQL {version})")
            tables, issues = inspect_schema(cursor)
            print(f"Tables: {', '.join(tables) or '(none)'}")
            for issue in issues:
                print(issue)
            if "users" in tables:
                cursor.execute("SELECT COUNT(*) FROM users")
                print(f"Registered accounts: {cursor.fetchone()[0]}")
                if not issues:
                    cursor.execute("SELECT role, COUNT(*) FROM users WHERE is_active = TRUE GROUP BY role")
                    active = dict(cursor.fetchall())
                    print(f"Active accounts: {active.get('learner', 0)} learner(s), {active.get('admin', 0)} administrator(s)")
            if not issues:
                print("Required columns and keys are present.")
            return int(bool(issues))
    except Error as error:
        print(f"MySQL check failed (error {error.errno}). Check the service, configuration and grants.", file=sys.stderr)
        return 1
    except (RuntimeError, ValueError):
        print("Invalid configuration. Check the required values and DB_PORT in .env.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
