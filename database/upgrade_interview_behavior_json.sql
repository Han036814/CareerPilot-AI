-- CareerPilot AI — Phase 3.1 per-question behavior persistence (idempotent)
-- Database: careerpilot_ai
--
-- Adds nullable behavior_json on mock_interview_questions.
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
    AND COLUMN_NAME = 'behavior_json'
);

SET @sql := IF(
  @col_exists = 0,
  'ALTER TABLE mock_interview_questions ADD COLUMN behavior_json TEXT NULL COMMENT ''Phase3.1 per-question behavior metrics JSON'' AFTER expression_json',
  'SELECT ''behavior_json already exists'' AS info'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
