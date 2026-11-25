-- CareerPilot AI — Phase 1 database init
-- Database: careerpilot_ai
-- Charset: utf8mb4

CREATE DATABASE IF NOT EXISTS careerpilot_ai
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE careerpilot_ai;

-- ----------------------------
-- users
-- ----------------------------
CREATE TABLE IF NOT EXISTS users (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  email           VARCHAR(255) NOT NULL,
  password_hash   VARCHAR(255) NOT NULL,
  nickname        VARCHAR(64)  NOT NULL,
  avatar_url      VARCHAR(512) NULL,
  role            VARCHAR(32)  NOT NULL DEFAULT 'user',
  is_active       TINYINT(1)   NOT NULL DEFAULT 1,
  oauth_provider  VARCHAR(32)  NULL,
  oauth_openid    VARCHAR(128) NULL,
  oauth_unionid   VARCHAR(128) NULL,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_users_email (email),
  UNIQUE KEY uk_users_oauth (oauth_provider, oauth_openid),
  KEY idx_users_role (role),
  KEY idx_users_is_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- user_profiles
-- ----------------------------
CREATE TABLE IF NOT EXISTS user_profiles (
  id                    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id               INT UNSIGNED NOT NULL,
  real_name             VARCHAR(64)  NULL,
  phone                 VARCHAR(32)  NULL,
  gender                VARCHAR(16)  NULL,
  city                  VARCHAR(64)  NULL,
  education             VARCHAR(64)  NULL,
  years_of_experience   INT          NULL,
  target_position       VARCHAR(128) NULL,
  target_city           VARCHAR(64)  NULL,
  expected_salary       VARCHAR(64)  NULL,
  bio                   TEXT         NULL,
  created_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_profiles_user_id (user_id),
  CONSTRAINT fk_user_profiles_user
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- resumes (Phase 2)
-- ----------------------------
CREATE TABLE IF NOT EXISTS resumes (
  id                INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id           INT UNSIGNED NOT NULL,
  title             VARCHAR(200) NOT NULL,
  source            VARCHAR(32)  NOT NULL DEFAULT 'manual',
  original_filename VARCHAR(255) NULL,
  stored_filename   VARCHAR(255) NULL,
  file_path         VARCHAR(512) NULL,
  file_ext          VARCHAR(16)  NULL,
  file_size         BIGINT       NULL,
  mime_type         VARCHAR(128) NULL,
  parse_status      VARCHAR(32)  NOT NULL DEFAULT 'pending',
  parse_error       TEXT         NULL,
  raw_text          LONGTEXT     NULL,
  structured_json   LONGTEXT     NULL,
  current_version   INT          NOT NULL DEFAULT 1,
  is_deleted        TINYINT(1)   NOT NULL DEFAULT 0,
  created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_resumes_user_id (user_id),
  KEY idx_resumes_parse_status (parse_status),
  CONSTRAINT fk_resumes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- resume_versions (Phase 2)
-- ----------------------------
CREATE TABLE IF NOT EXISTS resume_versions (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  resume_id        INT UNSIGNED NOT NULL,
  user_id          INT UNSIGNED NOT NULL,
  version_number   INT          NOT NULL,
  title            VARCHAR(200) NOT NULL,
  structured_json  LONGTEXT     NULL,
  raw_text         LONGTEXT     NULL,
  change_note      VARCHAR(255) NULL,
  created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_resume_version (resume_id, version_number),
  KEY idx_resume_versions_user_id (user_id),
  CONSTRAINT fk_resume_versions_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE CASCADE,
  CONSTRAINT fk_resume_versions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- job_positions (Phase 3)
-- ----------------------------
CREATE TABLE IF NOT EXISTS job_positions (
  id                        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id                   INT UNSIGNED NOT NULL,
  title                     VARCHAR(200) NOT NULL,
  company_name              VARCHAR(200) NOT NULL,
  industry                  VARCHAR(100) NULL,
  location                  VARCHAR(100) NULL,
  salary_min                INT          NULL,
  salary_max                INT          NULL,
  salary_negotiable         TINYINT(1)   NOT NULL DEFAULT 0,
  salary_text               VARCHAR(100) NULL,
  education_requirement     VARCHAR(64)  NULL,
  years_min                 INT          NULL,
  years_max                 INT          NULL,
  years_text                VARCHAR(64)  NULL,
  job_type                  VARCHAR(32)  NOT NULL DEFAULT '全职',
  description               TEXT         NULL,
  responsibilities          TEXT         NULL,
  requirements              TEXT         NULL,
  required_skills_json      TEXT         NOT NULL,
  nice_to_have_skills_json  TEXT         NOT NULL,
  source                    VARCHAR(100) NULL,
  raw_jd_text               LONGTEXT     NULL,
  status                    VARCHAR(32)  NOT NULL DEFAULT 'active',
  is_favorite               TINYINT(1)   NOT NULL DEFAULT 0,
  is_deleted                TINYINT(1)   NOT NULL DEFAULT 0,
  created_at                DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at                DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_job_positions_user_id (user_id),
  KEY idx_job_positions_title (title),
  KEY idx_job_positions_company (company_name),
  KEY idx_job_positions_location (location),
  KEY idx_job_positions_education (education_requirement),
  KEY idx_job_positions_status (status),
  KEY idx_job_positions_favorite (is_favorite),
  KEY idx_job_positions_is_deleted (is_deleted),
  CONSTRAINT fk_job_positions_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- job_match_records (Phase 3)
-- ----------------------------
CREATE TABLE IF NOT EXISTS job_match_records (
  id                     INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id                INT UNSIGNED NOT NULL,
  resume_id              INT UNSIGNED NOT NULL,
  job_id                 INT UNSIGNED NOT NULL,
  total_score            DOUBLE       NOT NULL,
  match_level            VARCHAR(32)  NOT NULL,
  dimension_scores_json  LONGTEXT     NOT NULL,
  matched_skills_json    TEXT         NOT NULL,
  missing_skills_json    TEXT         NOT NULL,
  report_json            LONGTEXT     NOT NULL,
  algorithm_version      VARCHAR(64)  NOT NULL,
  weights_json           TEXT         NOT NULL,
  resume_snapshot_json   LONGTEXT     NOT NULL,
  job_snapshot_json      LONGTEXT     NOT NULL,
  is_deleted             TINYINT(1)   NOT NULL DEFAULT 0,
  created_at             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_match_user_id (user_id),
  KEY idx_match_resume_id (resume_id),
  KEY idx_match_job_id (job_id),
  KEY idx_match_created_at (created_at),
  KEY idx_match_is_deleted (is_deleted),
  CONSTRAINT fk_match_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_match_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE CASCADE,
  CONSTRAINT fk_match_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------
-- resume_optimization_records (Phase 3)
-- ----------------------------
CREATE TABLE IF NOT EXISTS resume_optimization_records (
  id                       INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id                  INT UNSIGNED NOT NULL,
  resume_id                INT UNSIGNED NOT NULL,
  job_id                   INT UNSIGNED NOT NULL,
  match_id                 INT UNSIGNED NULL,
  status                   VARCHAR(32)  NOT NULL DEFAULT 'draft',
  original_content_json    LONGTEXT     NOT NULL,
  suggestions_json         LONGTEXT     NOT NULL,
  optimized_content_json   LONGTEXT     NOT NULL,
  method                   VARCHAR(64)  NOT NULL DEFAULT 'rule-optimize-v1',
  applied_version_number   INT          NULL,
  is_deleted               TINYINT(1)   NOT NULL DEFAULT 0,
  created_at               DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at               DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_opt_user_id (user_id),
  KEY idx_opt_resume_id (resume_id),
  KEY idx_opt_job_id (job_id),
  KEY idx_opt_match_id (match_id),
  KEY idx_opt_status (status),
  CONSTRAINT fk_opt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_opt_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE CASCADE,
  CONSTRAINT fk_opt_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE CASCADE,
  CONSTRAINT fk_opt_match FOREIGN KEY (match_id) REFERENCES job_match_records (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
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
