-- Starter planner tables. Apply 008 immediately after this script.
USE athenaeum;

CREATE TABLE IF NOT EXISTS study_sessions (

    session_id BIGINT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,

    subject_id INT UNSIGNED NULL,

    archive_id INT UNSIGNED NULL,

    title VARCHAR(150) NOT NULL,

    status ENUM(
        'Running',
        'Paused',
        'Completed',
        'Cancelled'
    ) NOT NULL DEFAULT 'Running',

    started_at DATETIME(6) NOT NULL,

    ended_at DATETIME(6) NULL,

    active_seconds INT UNSIGNED
        NOT NULL DEFAULT 0,

    reflection TEXT,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uq_session_owner (
        user_id, session_id
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(user_id),

    FOREIGN KEY (user_id, subject_id)
        REFERENCES subjects(user_id, subject_id),

    FOREIGN KEY (user_id, archive_id)
        REFERENCES archives(user_id, archive_id),

    INDEX idx_study_history (
        user_id, started_at
    )

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS study_session_segments (

    segment_id BIGINT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    session_id BIGINT UNSIGNED NOT NULL,

    started_at DATETIME(6) NOT NULL,

    ended_at DATETIME(6) NULL,

    FOREIGN KEY (session_id)
        REFERENCES study_sessions(session_id)
        ON DELETE CASCADE,

    INDEX idx_session_segments (
        session_id, started_at
    ),

    CHECK (
        ended_at IS NULL
        OR ended_at >= started_at
    )

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS calendar_events (

    event_id BIGINT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,

    subject_id INT UNSIGNED NULL,

    title VARCHAR(150) NOT NULL,

    description TEXT,

    event_type ENUM(
        'Personal',
        'Reminder',
        'Examination',
        'Appointment',
        'Other'
    ) NOT NULL DEFAULT 'Personal',

    start_at DATETIME NOT NULL,

    end_at DATETIME NULL,

    is_all_day BOOLEAN
        NOT NULL DEFAULT FALSE,

    reminder_at DATETIME NULL,

    is_completed BOOLEAN
        NOT NULL DEFAULT FALSE,

    color VARCHAR(7)
        NOT NULL DEFAULT '#5C6146',

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    FOREIGN KEY (user_id, subject_id)
        REFERENCES subjects(user_id, subject_id),

    INDEX idx_calendar_date (
        user_id, start_at
    ),

    INDEX idx_calendar_reminders (
        user_id, reminder_at
    ),

    CHECK (
        end_at IS NULL
        OR end_at >= start_at
    )

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
