USE athenaeum;

CREATE TABLE IF NOT EXISTS notes (

    note_id INT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NULL,

    title VARCHAR(150) NOT NULL,
    content MEDIUMTEXT NOT NULL,

    is_pinned BOOLEAN
        NOT NULL DEFAULT FALSE,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    updated_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    FOREIGN KEY (user_id, subject_id)
        REFERENCES subjects(user_id, subject_id)
        ON DELETE CASCADE,

    INDEX idx_notes_owner (user_id, updated_at)

);


CREATE TABLE IF NOT EXISTS materials (

    material_id INT UNSIGNED
        AUTO_INCREMENT PRIMARY KEY,

    user_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NULL,

    title VARCHAR(150) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL UNIQUE,

    mime_type VARCHAR(100) NOT NULL,
    file_size BIGINT UNSIGNED NOT NULL,

    description TEXT,

    created_at TIMESTAMP
        DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (user_id)
        REFERENCES users(user_id)
        ON DELETE CASCADE,

    FOREIGN KEY (user_id, subject_id)
        REFERENCES subjects(user_id, subject_id)
        ON DELETE CASCADE,

    INDEX idx_materials_owner (user_id, created_at)

);