-- Athenaeum Day 1–4 snapshot. Run as a MySQL administrator.
-- Existing tables and records are left intact. This file does not alter tables.
CREATE DATABASE IF NOT EXISTS athenaeum
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE athenaeum;

CREATE TABLE IF NOT EXISTS users (
    user_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    display_name VARCHAR(100) NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('learner', 'admin') NOT NULL DEFAULT 'learner',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS support_requests (

    request_id INT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,

    category ENUM(
        'Technical Issue',
        'Feature Suggestion',
        'Account Assistance',
        'General Support'
    ) NOT NULL,

    subject VARCHAR(150) NOT NULL,

    description TEXT NOT NULL,

    status ENUM(
        'Pending',
        'In Review',
        'Resolved'
    ) NOT NULL DEFAULT 'Pending',

    admin_response TEXT,

    reviewed_by INT UNSIGNED,

    reviewed_at DATETIME,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    FOREIGN KEY (reviewed_by)
        REFERENCES users(user_id)
        ON DELETE SET NULL,

    INDEX idx_request_status (status),
    INDEX idx_request_user (user_id)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS subjects (

    subject_id INT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,

    name VARCHAR(100) NOT NULL,

    description TEXT,

    color VARCHAR(7)
        NOT NULL DEFAULT '#5C6146',

    is_archived BOOLEAN
        NOT NULL DEFAULT FALSE,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_subject_user
        FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    UNIQUE KEY uq_subject_name (user_id, name),

    UNIQUE KEY uq_subject_owner (user_id, subject_id)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS tasks (

    task_id INT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,

    subject_id INT UNSIGNED NULL,

    title VARCHAR(150) NOT NULL,

    description TEXT,

    priority ENUM(
        'Low',
        'Medium',
        'High'
    ) NOT NULL DEFAULT 'Medium',

    status ENUM(
        'Pending',
        'In Progress',
        'Completed'
    ) NOT NULL DEFAULT 'Pending',

    due_date DATE NULL,

    completed_at DATETIME NULL,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_task_user
        FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    CONSTRAINT fk_task_subject_owner
        FOREIGN KEY (user_id, subject_id)
        REFERENCES subjects(user_id, subject_id)
        ON DELETE CASCADE,

    INDEX idx_task_status (user_id, status),

    INDEX idx_task_due_date (user_id, due_date)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS archives (
    archive_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NULL,
    name VARCHAR(150) NOT NULL,
    description TEXT,
    color VARCHAR(7) NOT NULL DEFAULT '#5E2819',
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_archive_name (user_id, name),
    UNIQUE KEY uq_archive_owner (user_id, archive_id),
    INDEX idx_archive_recent (user_id, is_archived, updated_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id, subject_id) REFERENCES subjects(user_id, subject_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notes (
    note_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NULL,
    archive_id INT UNSIGNED NOT NULL,
    title VARCHAR(150) NOT NULL,
    content MEDIUMTEXT NOT NULL,
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_note_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id),
    UNIQUE KEY uq_note_owner (user_id, note_id),
    INDEX idx_notes_owner (user_id, updated_at),
    INDEX idx_note_archive (user_id, archive_id, is_pinned, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS materials (
    material_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NULL,
    archive_id INT UNSIGNED NOT NULL,
    title VARCHAR(150) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL UNIQUE,
    mime_type VARCHAR(100) NOT NULL,
    file_size BIGINT UNSIGNED NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_material_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id),
    UNIQUE KEY uq_material_owner (user_id, material_id),
    INDEX idx_materials_owner (user_id, created_at),
    INDEX idx_material_archive (user_id, archive_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS document_summaries (
    summary_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    material_id INT UNSIGNED NOT NULL,
    body JSON NOT NULL,
    provider VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_summary_source (user_id, material_id),
    UNIQUE KEY uq_summary_owner (user_id, summary_id),
    FOREIGN KEY (user_id, material_id) REFERENCES materials(user_id, material_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS flashcard_decks (
    deck_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    archive_id INT UNSIGNED NOT NULL,
    name VARCHAR(150) NOT NULL,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_deck_owner (user_id, deck_id),
    INDEX idx_deck_archive (user_id, archive_id),
    FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id) ON DELETE CASCADE,
    CONSTRAINT ck_deck_name CHECK (CHAR_LENGTH(TRIM(name)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS flashcards (
    card_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    deck_id INT UNSIGNED NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    explanation TEXT,
    source_snapshot JSON,
    learning_state ENUM('New','Learning','Review','Relearning') NOT NULL DEFAULT 'New',
    due_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    interval_days INT UNSIGNED NOT NULL DEFAULT 0,
    ease_factor DECIMAL(4,2) NOT NULL DEFAULT 2.50,
    repetitions INT UNSIGNED NOT NULL DEFAULT 0,
    lapse_count INT UNSIGNED NOT NULL DEFAULT 0,
    last_reviewed_at DATETIME,
    revision BIGINT UNSIGNED NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_card_owner (user_id, card_id),
    INDEX idx_due_cards (user_id, due_at),
    FOREIGN KEY (user_id, deck_id) REFERENCES flashcard_decks(user_id, deck_id) ON DELETE CASCADE,
    CONSTRAINT ck_card_content CHECK (CHAR_LENGTH(TRIM(question)) BETWEEN 1 AND 500
                                      AND CHAR_LENGTH(TRIM(answer)) BETWEEN 1 AND 1500)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS flashcard_review_logs (
    review_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    card_id INT UNSIGNED NOT NULL,
    rating ENUM('Again','Hard','Good','Easy') NOT NULL,
    previous_state JSON NOT NULL,
    updated_state JSON NOT NULL,
    reviewed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    session_key CHAR(32) CHARACTER SET ascii,
    INDEX idx_review_history (user_id, reviewed_at),
    UNIQUE KEY uq_session_card (user_id, session_key, card_id),
    FOREIGN KEY (user_id, card_id) REFERENCES flashcards(user_id, card_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS quizzes (
    quiz_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    archive_id INT UNSIGNED NOT NULL,
    title VARCHAR(150) NOT NULL,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_quiz_owner (user_id, quiz_id),
    INDEX idx_quiz_archive (user_id, archive_id),
    FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id) ON DELETE CASCADE,
    CONSTRAINT ck_quiz_title CHECK (CHAR_LENGTH(TRIM(title)) > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS quiz_questions (
    question_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    quiz_id INT UNSIGNED NOT NULL,
    question TEXT NOT NULL,
    choices JSON NOT NULL,
    correct_choice_index TINYINT UNSIGNED NOT NULL,
    explanation TEXT,
    source_snapshot JSON,
    INDEX idx_quiz_questions (user_id, quiz_id, question_id),
    FOREIGN KEY (user_id, quiz_id) REFERENCES quizzes(user_id, quiz_id) ON DELETE CASCADE,
    CONSTRAINT ck_quiz_choices CHECK (JSON_TYPE(choices) = 'ARRAY' AND JSON_LENGTH(choices) BETWEEN 2 AND 6
                                      AND correct_choice_index < JSON_LENGTH(choices)),
    CONSTRAINT ck_quiz_question CHECK (CHAR_LENGTH(TRIM(question)) BETWEEN 1 AND 500)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS quiz_attempts (
    attempt_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    quiz_id INT UNSIGNED NOT NULL,
    submission_key CHAR(32) CHARACTER SET ascii NOT NULL,
    quiz_title VARCHAR(150) NOT NULL,
    total_questions SMALLINT UNSIGNED NOT NULL,
    correct_answers SMALLINT UNSIGNED NOT NULL,
    score DECIMAL(5,2) NOT NULL,
    attempted_at DATETIME NOT NULL,
    UNIQUE KEY uq_attempt_owner (user_id, attempt_id),
    UNIQUE KEY uq_quiz_submission (user_id, submission_key),
    INDEX idx_quiz_attempts (user_id, quiz_id, attempted_at),
    INDEX idx_attempt_history (user_id, attempted_at),
    FOREIGN KEY (user_id, quiz_id) REFERENCES quizzes(user_id, quiz_id) ON DELETE CASCADE,
    CONSTRAINT ck_quiz_score CHECK (total_questions BETWEEN 1 AND 50 AND correct_answers <= total_questions
                                    AND score BETWEEN 0 AND 100)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS quiz_attempt_answers (
    user_id INT UNSIGNED NOT NULL,
    attempt_id BIGINT UNSIGNED NOT NULL,
    position SMALLINT UNSIGNED NOT NULL,
    question_snapshot JSON NOT NULL,
    selected_choice_index TINYINT UNSIGNED NOT NULL,
    is_correct BOOLEAN NOT NULL,
    PRIMARY KEY (user_id, attempt_id, position),
    FOREIGN KEY (user_id, attempt_id) REFERENCES quiz_attempts(user_id, attempt_id) ON DELETE CASCADE,
    CONSTRAINT ck_attempt_answer CHECK (position BETWEEN 1 AND 50 AND selected_choice_index < 6
                                        AND is_correct IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
