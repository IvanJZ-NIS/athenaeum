-- Apply after 010. Existing accounts keep a blank full name until they choose to provide one.
USE athenaeum;

SET @profile_ddl = IF(EXISTS (
    SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE()
    AND table_name='users' AND column_name='full_name'
), 'DO 0', 'ALTER TABLE users ADD COLUMN full_name VARCHAR(150) NULL');
PREPARE profile_step FROM @profile_ddl;
EXECUTE profile_step;
DEALLOCATE PREPARE profile_step;
