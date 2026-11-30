-- Apply after 005. This upgrade also supports the original three starter tables.
-- MySQL DDL commits each operation. Stop Flask and back up before applying.
USE athenaeum;

-- BEGIN ACTIVE RECALL SCHEMA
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
-- END ACTIVE RECALL SCHEMA

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns
    WHERE table_schema=DATABASE() AND table_name='flashcards' AND column_name='source_snapshot'),
    'DO 0', 'ALTER TABLE flashcards ADD COLUMN source_snapshot JSON');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.table_constraints
    WHERE table_schema=DATABASE() AND table_name='flashcard_decks' AND constraint_name='ck_deck_name'),
    'DO 0', 'ALTER TABLE flashcard_decks ADD CONSTRAINT ck_deck_name CHECK (CHAR_LENGTH(TRIM(name)) > 0)');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.table_constraints
    WHERE table_schema=DATABASE() AND table_name='flashcards' AND constraint_name='ck_card_content'),
    'DO 0', 'ALTER TABLE flashcards ADD CONSTRAINT ck_card_content CHECK (CHAR_LENGTH(TRIM(question)) BETWEEN 1 AND 500 AND CHAR_LENGTH(TRIM(answer)) BETWEEN 1 AND 1500)');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns
    WHERE table_schema=DATABASE() AND table_name='flashcards' AND column_name='revision'),
    'DO 0', 'ALTER TABLE flashcards ADD COLUMN revision BIGINT UNSIGNED NOT NULL DEFAULT 0');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns
    WHERE table_schema=DATABASE() AND table_name='flashcard_review_logs' AND column_name='session_key'),
    'DO 0', 'ALTER TABLE flashcard_review_logs ADD COLUMN session_key CHAR(32) CHARACTER SET ascii');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;

SET @recall_ddl = IF(EXISTS (SELECT 1 FROM information_schema.statistics
    WHERE table_schema=DATABASE() AND table_name='flashcard_review_logs' AND index_name='uq_session_card'),
    'DO 0', 'ALTER TABLE flashcard_review_logs ADD UNIQUE KEY uq_session_card (user_id, session_key, card_id)');
PREPARE recall_step FROM @recall_ddl;
EXECUTE recall_step;
DEALLOCATE PREPARE recall_step;
