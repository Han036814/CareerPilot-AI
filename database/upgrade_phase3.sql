-- CareerPilot AI — Phase 3 safe upgrade
-- Does NOT drop existing Phase 1 / Phase 2 tables or data.
-- Run in Navicat against database: careerpilot_ai
--
-- Steps:
--   1. Open Navicat → careerpilot_ai
--   2. Query → New Query
--   3. Paste this file and Execute
--   4. Verify three new tables exist: job_positions, job_match_records, resume_optimization_records

USE careerpilot_ai;

-- ----------------------------
-- job_positions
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
-- job_match_records (historical snapshots)
-- Soft-delete jobs/resumes does not rewrite these rows.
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
-- resume_optimization_records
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

-- ----------------------------
-- Repair section (safe for DBs where tables were first created by SQLAlchemy
-- as MyISAM without FKs). Does NOT drop data.
-- Re-running: ALTER ENGINE / MODIFY are idempotent when already correct;
-- ADD CONSTRAINT may error if FK already exists — skip those lines then.
-- ----------------------------

-- Ensure referenced resume tables support FKs
ALTER TABLE resumes ENGINE=InnoDB;
ALTER TABLE resume_versions ENGINE=InnoDB;

ALTER TABLE job_positions ENGINE=InnoDB;
ALTER TABLE job_match_records ENGINE=InnoDB;
ALTER TABLE resume_optimization_records ENGINE=InnoDB;

-- Align user_id with users.id (INT UNSIGNED) so FKs can be created
ALTER TABLE job_positions
  MODIFY COLUMN user_id INT UNSIGNED NOT NULL;

ALTER TABLE job_match_records
  MODIFY COLUMN user_id INT UNSIGNED NOT NULL;

ALTER TABLE resume_optimization_records
  MODIFY COLUMN user_id INT UNSIGNED NOT NULL;

-- Helpful indexes that may be missing on SQLAlchemy-created tables
ALTER TABLE job_positions
  ADD INDEX idx_job_positions_is_deleted (is_deleted);
ALTER TABLE job_match_records
  ADD INDEX idx_match_is_deleted (is_deleted);
ALTER TABLE resume_optimization_records
  ADD INDEX idx_opt_status (status);

-- Foreign keys (skip any statement that already exists)
ALTER TABLE job_positions
  ADD CONSTRAINT fk_job_positions_user
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;

ALTER TABLE job_match_records
  ADD CONSTRAINT fk_match_user
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
ALTER TABLE job_match_records
  ADD CONSTRAINT fk_match_resume
  FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE CASCADE;
ALTER TABLE job_match_records
  ADD CONSTRAINT fk_match_job
  FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE CASCADE;

ALTER TABLE resume_optimization_records
  ADD CONSTRAINT fk_opt_user
  FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
ALTER TABLE resume_optimization_records
  ADD CONSTRAINT fk_opt_resume
  FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE CASCADE;
ALTER TABLE resume_optimization_records
  ADD CONSTRAINT fk_opt_job
  FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE CASCADE;
ALTER TABLE resume_optimization_records
  ADD CONSTRAINT fk_opt_match
  FOREIGN KEY (match_id) REFERENCES job_match_records (id) ON DELETE SET NULL;
