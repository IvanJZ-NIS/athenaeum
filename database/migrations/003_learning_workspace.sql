USE athenaeum;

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

);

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

);