-- Athenaeum Day 1–3 snapshot. Run as a MySQL administrator.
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
