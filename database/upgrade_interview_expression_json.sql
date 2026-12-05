-- CareerPilot AI — Phase 2 expression analysis (idempotent)
-- Database: careerpilot_ai
--
-- Adds nullable expression_json on mock_interview_questions.
-- Does NOT DROP / TRUNCATE / delete rows.
-- Safe to re-run (checks information_schema before ADD COLUMN).
--
-- MANUAL: run this script yourself against MySQL; do not auto-execute from app.

USE careerpilot_ai;

SET @col_exists := (
  SELECT COUNT(*)
  FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'mock_interview_questions'
    AND COLUMN_NAME = 'expression_json'
);

SET @sql := IF(
  @col_exists = 0,
  'ALTER TABLE mock_interview_questions ADD COLUMN expression_json TEXT NULL COMMENT ''Phase2 expression metrics JSON'' AFTER answered_at',
  'SELECT ''expression_json already exists'' AS info'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
