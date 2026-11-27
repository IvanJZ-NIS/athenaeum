USE athenaeum;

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

);