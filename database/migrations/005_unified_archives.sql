-- Back up the database and instance/uploads, then stop Flask before running this file.
-- Run 004 first if notes or materials does not exist. Run the whole file as a MySQL administrator.
USE athenaeum;

SELECT 'before' AS phase, (SELECT COUNT(*) FROM notes) AS notes, (SELECT COUNT(*) FROM materials) AS documents;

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

SET @archive_ddl = IF(NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'notes' AND column_name = 'archive_id'
), 'ALTER TABLE notes ADD COLUMN archive_id INT UNSIGNED NULL,
    ADD UNIQUE KEY uq_note_owner (user_id, note_id),
    ADD INDEX idx_note_archive (user_id, archive_id, is_pinned, updated_at),
    ADD CONSTRAINT fk_note_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id)', 'DO 0');
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;
SET @archive_ddl = IF(NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'materials' AND column_name = 'archive_id'
), 'ALTER TABLE materials ADD COLUMN archive_id INT UNSIGNED NULL,
    ADD COLUMN updated_at TIMESTAMP NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
    ADD UNIQUE KEY uq_material_owner (user_id, material_id),
    ADD INDEX idx_material_archive (user_id, archive_id, updated_at),
    ADD CONSTRAINT fk_material_archive FOREIGN KEY (user_id, archive_id) REFERENCES archives(user_id, archive_id)', 'DO 0');
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;

START TRANSACTION;

-- The subject ID suffix gives deterministic names for migrated subject collections.
INSERT INTO archives (user_id, subject_id, name)
SELECT source.user_id, source.subject_id,
       CASE WHEN source.subject_id IS NULL THEN 'Personal Collection'
            ELSE CONCAT(s.name, ' · ', source.subject_id) END
FROM (
    SELECT user_id, subject_id FROM notes WHERE archive_id IS NULL
    UNION
    SELECT user_id, subject_id FROM materials WHERE archive_id IS NULL
) AS source
LEFT JOIN subjects s ON s.user_id = source.user_id AND s.subject_id = source.subject_id
ON DUPLICATE KEY UPDATE archive_id = archives.archive_id;

UPDATE notes n
LEFT JOIN subjects s ON s.user_id = n.user_id AND s.subject_id = n.subject_id
JOIN archives a ON a.user_id = n.user_id AND a.subject_id <=> n.subject_id
    AND a.name = CASE WHEN n.subject_id IS NULL THEN 'Personal Collection'
                      ELSE CONCAT(s.name, ' · ', n.subject_id) END
SET n.archive_id = a.archive_id, n.updated_at = n.updated_at
WHERE n.archive_id IS NULL;

UPDATE materials m
LEFT JOIN subjects s ON s.user_id = m.user_id AND s.subject_id = m.subject_id
JOIN archives a ON a.user_id = m.user_id AND a.subject_id <=> m.subject_id
    AND a.name = CASE WHEN m.subject_id IS NULL THEN 'Personal Collection'
                      ELSE CONCAT(s.name, ' · ', m.subject_id) END
SET m.archive_id = a.archive_id, m.updated_at = m.created_at
WHERE m.archive_id IS NULL;

COMMIT;

SET @archive_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'notes' AND column_name = 'archive_id' AND is_nullable = 'YES'
), 'ALTER TABLE notes MODIFY COLUMN archive_id INT UNSIGNED NOT NULL', 'DO 0');
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;
SET @archive_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'materials' AND column_name = 'archive_id' AND is_nullable = 'YES'
), 'ALTER TABLE materials MODIFY COLUMN archive_id INT UNSIGNED NOT NULL', 'DO 0');
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;

-- Retain the legacy subject values as a snapshot, but stop old subjects from cascading a delete.
SET @legacy_fk = (SELECT constraint_name FROM information_schema.key_column_usage
    WHERE table_schema=DATABASE() AND table_name='notes' AND column_name='subject_id' AND referenced_table_name='subjects' LIMIT 1);
SET @archive_ddl = IF(@legacy_fk IS NULL, 'DO 0', CONCAT('ALTER TABLE notes DROP FOREIGN KEY `', REPLACE(@legacy_fk, '`', '``'), '`'));
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;

SET @legacy_fk = (SELECT constraint_name FROM information_schema.key_column_usage
    WHERE table_schema=DATABASE() AND table_name='materials' AND column_name='subject_id' AND referenced_table_name='subjects' LIMIT 1);
SET @archive_ddl = IF(@legacy_fk IS NULL, 'DO 0', CONCAT('ALTER TABLE materials DROP FOREIGN KEY `', REPLACE(@legacy_fk, '`', '``'), '`'));
PREPARE archive_step FROM @archive_ddl;
EXECUTE archive_step;
DEALLOCATE PREPARE archive_step;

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

SELECT 'after' AS phase, (SELECT COUNT(*) FROM notes) AS notes, (SELECT COUNT(*) FROM materials) AS documents,
       (SELECT COUNT(*) FROM notes WHERE archive_id IS NULL) AS unassigned_notes,
       (SELECT COUNT(*) FROM materials WHERE archive_id IS NULL) AS unassigned_documents;

