-- Preserve existing flashcard schedules, quiz attempts, and bookmarks.
USE athenaeum;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='flashcards' AND column_name='is_scheduled'), 'DO 0',
    'ALTER TABLE flashcards ADD COLUMN is_scheduled BOOLEAN NOT NULL DEFAULT TRUE');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='quizzes' AND column_name='passing_threshold'), 'DO 0',
    'ALTER TABLE quizzes ADD COLUMN passing_threshold TINYINT UNSIGNED NOT NULL DEFAULT 75');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='quiz_questions' AND column_name='topic'), 'DO 0',
    'ALTER TABLE quiz_questions ADD COLUMN topic VARCHAR(100) NULL');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='quiz_questions' AND column_name='sort_order'), 'DO 0',
    'ALTER TABLE quiz_questions ADD COLUMN sort_order SMALLINT UNSIGNED NULL');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='quiz_attempts' AND column_name='passing_threshold'), 'DO 0',
    'ALTER TABLE quiz_attempts ADD COLUMN passing_threshold TINYINT UNSIGNED NOT NULL DEFAULT 75');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;

SET @ddl = IF(EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='news_bookmarks' AND column_name='category'), 'DO 0',
    'ALTER TABLE news_bookmarks ADD COLUMN category VARCHAR(48) NULL');
PREPARE upgrade_column FROM @ddl;
EXECUTE upgrade_column;
DEALLOCATE PREPARE upgrade_column;
