-- CareerPilot AI — Intro Practice P5 scoring notes
-- Database: careerpilot_ai
--
-- P5 persists 100-point results into existing column:
--   intro_practice_sessions.score_json  (TEXT, already created in P0)
-- Target duration is stored inside score_json.meta.target_duration_ms
-- (request body on POST /intro-practices/{id}/score; no new column required).
--
-- P4 report_json remains qualitative coaching text only.
-- P5 score_json holds structured dimensions / deductions / coverage.
--
-- No ALTER TABLE is required for P5 if upgrade_intro_practice_sessions.sql
-- has already been applied.
--
-- MANUAL: do not auto-execute from app. This file is documentation + noop guard.

USE careerpilot_ai;

SELECT
  COLUMN_NAME,
  DATA_TYPE,
  IS_NULLABLE
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME = 'intro_practice_sessions'
  AND COLUMN_NAME IN ('score_json', 'report_json', 'expression_json', 'behavior_events_json');
