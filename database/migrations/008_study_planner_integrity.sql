-- Complete Day 6 after 007, including installations where the starter tables already exist.
-- MySQL commits each DDL statement. Back up before applying and stop on the first error.
USE athenaeum;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='users' AND column_name='study_timezone'
), 'DO 0', 'ALTER TABLE users ADD COLUMN study_timezone VARCHAR(64) NULL');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND column_name='entry_type'
), 'DO 0', 'ALTER TABLE study_sessions ADD COLUMN entry_type ENUM(''Timer'',''Manual'') NOT NULL DEFAULT ''Timer''');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND column_name='revision'
), 'DO 0', 'ALTER TABLE study_sessions ADD COLUMN revision BIGINT UNSIGNED NOT NULL DEFAULT 0');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND column_name='submission_key'
), 'DO 0', 'ALTER TABLE study_sessions ADD COLUMN submission_key CHAR(32) CHARACTER SET ascii NULL, ADD UNIQUE KEY uq_planner_submission (user_id, submission_key)');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND column_name='active_slot'
), 'DO 0', 'ALTER TABLE study_sessions ADD COLUMN active_slot INT UNSIGNED GENERATED ALWAYS AS (CASE WHEN status IN (''Running'',''Paused'') THEN user_id END) STORED, ADD UNIQUE KEY uq_planner_active (active_slot)');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.table_constraints WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND constraint_name='ck_planner_session_status'
), 'DO 0', 'ALTER TABLE study_sessions ADD CONSTRAINT ck_planner_session_status CHECK ((status IN (''Running'',''Paused'') AND ended_at IS NULL) OR (status IN (''Completed'',''Cancelled'') AND ended_at IS NOT NULL AND ended_at>=started_at))');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.statistics WHERE table_schema=DATABASE()
    AND table_name='study_sessions' AND index_name='idx_planner_completed'
), 'DO 0', 'ALTER TABLE study_sessions ADD INDEX idx_planner_completed (user_id, status, ended_at, started_at)');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='study_session_segments' AND column_name='open_slot'
), 'DO 0', 'ALTER TABLE study_session_segments ADD COLUMN open_slot BIGINT UNSIGNED GENERATED ALWAYS AS (CASE WHEN ended_at IS NULL THEN session_id END) VIRTUAL, ADD UNIQUE KEY uq_planner_open (open_slot)');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;

SET @planner_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='calendar_events' AND column_name='task_id'
), 'DO 0', 'ALTER TABLE calendar_events ADD COLUMN task_id INT UNSIGNED NULL, ADD CONSTRAINT fk_planner_event_task FOREIGN KEY (task_id) REFERENCES tasks(task_id) ON DELETE SET NULL');
PREPARE planner_step FROM @planner_ddl;
EXECUTE planner_step;
DEALLOCATE PREPARE planner_step;
