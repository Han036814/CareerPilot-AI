-- CareerPilot AI — Phase 4 safe upgrade
-- Does NOT drop existing Phase 1/2/3 tables or data.
-- Run in Navicat against: careerpilot_ai
--
-- Steps:
--   1. Open Navicat → careerpilot_ai
--   2. Query → New Query → paste this file → Execute
--   3. Verify new tables exist (job_applications, application_status_history,
--      mock_interviews, mock_interview_questions, advisor_conversations, advisor_messages)
--
-- Notes:
--   - CREATE TABLE IF NOT EXISTS is safe to re-run
--   - user_id uses INT UNSIGNED to match users.id
--   - ENGINE=InnoDB for foreign keys

USE careerpilot_ai;

CREATE TABLE IF NOT EXISTS job_applications (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id        INT UNSIGNED NOT NULL,
  -- job_id/resume_id stay signed INT to match existing job_positions.id / resumes.id
  job_id         INT UNSIGNED          NULL,
  resume_id      INT UNSIGNED          NULL,
  company_name   VARCHAR(200) NOT NULL,
  job_title      VARCHAR(200) NOT NULL,
  location       VARCHAR(100) NULL,
  salary_text    VARCHAR(100) NULL,
  channel        VARCHAR(100) NULL,
  apply_date     DATE         NULL,
  status         VARCHAR(32)  NOT NULL DEFAULT 'pending',
  notes          TEXT         NULL,
  is_deleted     TINYINT(1)   NOT NULL DEFAULT 0,
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_app_user_id (user_id),
  KEY idx_app_job_id (job_id),
  KEY idx_app_resume_id (resume_id),
  KEY idx_app_company (company_name),
  KEY idx_app_title (job_title),
  KEY idx_app_status (status),
  KEY idx_app_apply_date (apply_date),
  KEY idx_app_is_deleted (is_deleted),
  CONSTRAINT fk_app_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_app_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL,
  CONSTRAINT fk_app_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS application_status_history (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  application_id  INT UNSIGNED NOT NULL,
  user_id         INT UNSIGNED NOT NULL,
  from_status     VARCHAR(32)  NULL,
  to_status       VARCHAR(32)  NOT NULL,
  note            VARCHAR(255) NULL,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_ash_app (application_id),
  KEY idx_ash_user (user_id),
  KEY idx_ash_created (created_at),
  CONSTRAINT fk_ash_app FOREIGN KEY (application_id) REFERENCES job_applications (id) ON DELETE CASCADE,
  CONSTRAINT fk_ash_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS mock_interviews (
  id                     INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id                INT UNSIGNED NOT NULL,
  resume_id              INT UNSIGNED          NULL,
  job_id                 INT UNSIGNED          NULL,
  title                  VARCHAR(200) NOT NULL,
  interview_type         VARCHAR(32)  NOT NULL,
  difficulty             VARCHAR(16)  NOT NULL DEFAULT '中级',
  question_count         INT          NOT NULL DEFAULT 5,
  status                 VARCHAR(32)  NOT NULL DEFAULT 'draft',
  evaluation_status      VARCHAR(32)  NOT NULL DEFAULT 'not_configured',
  evaluation_json        LONGTEXT     NULL,
  resume_snapshot_json   LONGTEXT     NOT NULL,
  job_snapshot_json      LONGTEXT     NOT NULL,
  question_source        VARCHAR(32)  NOT NULL DEFAULT 'rule_generated',
  started_at             DATETIME     NULL,
  submitted_at           DATETIME     NULL,
  is_deleted             TINYINT(1)   NOT NULL DEFAULT 0,
  created_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_mi_user (user_id),
  KEY idx_mi_resume (resume_id),
  KEY idx_mi_job (job_id),
  KEY idx_mi_type (interview_type),
  KEY idx_mi_status (status),
  KEY idx_mi_eval (evaluation_status),
  CONSTRAINT fk_mi_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_mi_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL,
  CONSTRAINT fk_mi_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS mock_interview_questions (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  interview_id     INT UNSIGNED NOT NULL,
  user_id          INT UNSIGNED NOT NULL,
  sort_order       INT          NOT NULL DEFAULT 1,
  question_type    VARCHAR(32)  NOT NULL,
  difficulty       VARCHAR(16)  NOT NULL,
  question_source  VARCHAR(32)  NOT NULL DEFAULT 'rule_generated',
  content          TEXT         NOT NULL,
  basis            TEXT         NULL,
  answer_text      LONGTEXT     NULL,
  answered_at      DATETIME     NULL,
  created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_miq_interview (interview_id),
  KEY idx_miq_user (user_id),
  CONSTRAINT fk_miq_interview FOREIGN KEY (interview_id) REFERENCES mock_interviews (id) ON DELETE CASCADE,
  CONSTRAINT fk_miq_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS advisor_conversations (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id     INT UNSIGNED NOT NULL,
  title       VARCHAR(200) NOT NULL DEFAULT '新会话',
  is_deleted  TINYINT(1)   NOT NULL DEFAULT 0,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_ac_user (user_id),
  CONSTRAINT fk_ac_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS advisor_messages (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  conversation_id  INT UNSIGNED NOT NULL,
  user_id          INT UNSIGNED NOT NULL,
  role             VARCHAR(32)  NOT NULL,
  content          LONGTEXT     NOT NULL,
  status           VARCHAR(32)  NOT NULL DEFAULT 'sent',
  error_message    VARCHAR(512) NULL,
  model_name       VARCHAR(128) NULL,
  token_usage      INT          NULL,
  created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_am_conv (conversation_id),
  KEY idx_am_user (user_id),
  KEY idx_am_status (status),
  KEY idx_am_created (created_at),
  CONSTRAINT fk_am_conv FOREIGN KEY (conversation_id) REFERENCES advisor_conversations (id) ON DELETE CASCADE,
  CONSTRAINT fk_am_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
