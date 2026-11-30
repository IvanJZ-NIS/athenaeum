-- Apply after 008. This migration retains subject IDs and planner source records.
USE athenaeum;

SET @workspace_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='tasks' AND column_name='archive_id'
), 'DO 0', 'ALTER TABLE tasks ADD COLUMN archive_id INT UNSIGNED NULL,
    ADD INDEX idx_tasks_archive (user_id, archive_id),
    ADD CONSTRAINT fk_tasks_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id)');
PREPARE workspace_step FROM @workspace_ddl;
EXECUTE workspace_step;
DEALLOCATE PREPARE workspace_step;

SET @workspace_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='calendar_events' AND column_name='archive_id'
), 'DO 0', 'ALTER TABLE calendar_events ADD COLUMN archive_id INT UNSIGNED NULL,
    ADD INDEX idx_calendar_events_archive (user_id, archive_id),
    ADD CONSTRAINT fk_calendar_events_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id)');
PREPARE workspace_step FROM @workspace_ddl;
EXECUTE workspace_step;
DEALLOCATE PREPARE workspace_step;

SET @workspace_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='calendar_events' AND column_name='event_type' AND column_type LIKE '%Scheduled Study%'
), 'DO 0', 'ALTER TABLE calendar_events MODIFY event_type
    ENUM(''Personal'',''Reminder'',''Examination'',''Appointment'',''Other'',''Scheduled Study'') NOT NULL DEFAULT ''Personal''');
PREPARE workspace_step FROM @workspace_ddl;
EXECUTE workspace_step;
DEALLOCATE PREPARE workspace_step;

SET @workspace_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND column_name='classifications_recorded'
), 'DO 0', 'ALTER TABLE study_sessions ADD COLUMN classifications_recorded BOOLEAN NOT NULL DEFAULT FALSE');
PREPARE workspace_step FROM @workspace_ddl;
EXECUTE workspace_step;
DEALLOCATE PREPARE workspace_step;

CREATE TABLE IF NOT EXISTS archive_labels (
    user_id INT UNSIGNED NOT NULL,
    archive_id INT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NOT NULL,
    PRIMARY KEY (user_id, archive_id, subject_id),
    INDEX idx_label_archives (user_id, subject_id, archive_id),
    FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id, subject_id) REFERENCES subjects(user_id, subject_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS study_session_labels (
    user_id INT UNSIGNED NOT NULL,
    session_id BIGINT UNSIGNED NOT NULL,
    subject_id INT UNSIGNED NOT NULL,
    PRIMARY KEY (user_id, session_id, subject_id),
    INDEX idx_label_sessions (user_id, subject_id, session_id),
    FOREIGN KEY (user_id, session_id) REFERENCES study_sessions(user_id, session_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id, subject_id) REFERENCES subjects(user_id, subject_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS remember_tokens (
    token_hash BINARY(32) PRIMARY KEY,
    user_id INT UNSIGNED NOT NULL,
    credential_version BINARY(32) NOT NULL,
    expires_at DATETIME NOT NULL,
    INDEX idx_remember_owner_expiry (user_id, expires_at),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Re-enabling an account must not re-enable earlier device credentials.
CREATE TRIGGER IF NOT EXISTS revoke_remember_on_account_change
AFTER UPDATE ON users FOR EACH ROW
DELETE FROM remember_tokens WHERE user_id=OLD.user_id
AND (OLD.password_hash<>NEW.password_hash OR OLD.is_active<>NEW.is_active OR OLD.role<>NEW.role);

START TRANSACTION;
-- Keep legacy primary associations intact. New edits maintain this subset of the junction.
INSERT INTO archive_labels (user_id, archive_id, subject_id)
SELECT user_id, archive_id, subject_id FROM archives WHERE subject_id IS NOT NULL
ON DUPLICATE KEY UPDATE subject_id=archive_labels.subject_id;

-- Historical sessions only inherit their recorded subject. Present-day archive
-- labels must never be applied retroactively to older sessions.
INSERT INTO study_session_labels (user_id, session_id, subject_id)
SELECT user_id, session_id, subject_id FROM study_sessions
WHERE subject_id IS NOT NULL AND classifications_recorded=FALSE
ON DUPLICATE KEY UPDATE subject_id=study_session_labels.subject_id;
UPDATE study_sessions SET classifications_recorded=TRUE, updated_at=updated_at WHERE classifications_recorded=FALSE;
COMMIT;
