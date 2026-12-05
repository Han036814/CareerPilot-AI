-- CareerPilot AI — Intro Practice P0: independent self-intro training sessions
-- Database: careerpilot_ai
--
-- Creates intro_practice_sessions if missing.
-- Does NOT DROP / TRUNCATE / modify mock_interviews or other existing tables.
-- Safe to re-run (checks information_schema before CREATE TABLE).
--
-- MANUAL: run this script yourself against MySQL; do not auto-execute from app.
-- App does not store full video blobs or video file paths.

USE careerpilot_ai;

SET @tbl_exists := (
  SELECT COUNT(*)
  FROM information_schema.TABLES
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'intro_practice_sessions'
);

SET @sql := IF(
  @tbl_exists = 0,
  'CREATE TABLE intro_practice_sessions (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT UNSIGNED NOT NULL,
    resume_id INT NULL,
    job_id INT NULL,
    title VARCHAR(200) NOT NULL DEFAULT ''自我介绍训练'',
    status VARCHAR(32) NOT NULL DEFAULT ''ready'',
    duration_ms INT NULL,
    transcript_text TEXT NULL,
    expression_json TEXT NULL,
    behavior_events_json TEXT NULL,
    score_json TEXT NULL,
    report_json TEXT NULL,
    local_video_kept INT NOT NULL DEFAULT 0,
    is_deleted INT NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    KEY ix_intro_practice_user_id (user_id),
    KEY ix_intro_practice_resume_id (resume_id),
    KEY ix_intro_practice_job_id (job_id),
    KEY ix_intro_practice_status (status),
    KEY ix_intro_practice_user_created (user_id, created_at),
    CONSTRAINT fk_intro_practice_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_intro_practice_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL,
    CONSTRAINT fk_intro_practice_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT=''Independent self-intro practice sessions (no video blob storage)''',
  'SELECT ''intro_practice_sessions already exists'' AS info'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
