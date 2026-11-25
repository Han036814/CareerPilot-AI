-- CareerPilot AI — Phase 5 upgrade + repair (idempotent)
-- Database: careerpilot_ai
--
-- SAFETY:
--   - Does NOT DROP DATABASE / DROP TABLE / TRUNCATE
--   - Does NOT delete business rows
--   - Safe to re-run (checks information_schema before ADD INDEX/FK)
--
-- BACKUP FIRST before running against production data.
--
-- This script:
--   1) CREATE TABLE IF NOT EXISTS (greenfield)
--   2) Repair existing MyISAM tables → InnoDB
--   3) Align Phase5 user_id / PK types for FK
--   4) Add UNIQUE indexes + FOREIGN KEYs

USE careerpilot_ai;

-- ===========================================================================
-- PART A: Greenfield CREATE (IF NOT EXISTS)
-- ===========================================================================

CREATE TABLE IF NOT EXISTS user_skills (
  id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id            INT UNSIGNED NOT NULL,
  skill_name         VARCHAR(100) NOT NULL,
  skill_canonical    VARCHAR(100) NOT NULL,
  category           VARCHAR(64)  NOT NULL DEFAULT 'other',
  status             VARCHAR(32)  NOT NULL DEFAULT 'evidenced',
  source             VARCHAR(32)  NOT NULL DEFAULT 'user_manual',
  resume_id          INT UNSIGNED          NULL,
  job_id             INT UNSIGNED          NULL,
  note               VARCHAR(500) NULL,
  is_deleted         TINYINT(1)   NOT NULL DEFAULT 0,
  active_unique_key  VARCHAR(320) GENERATED ALWAYS AS (
    CASE
      WHEN is_deleted = 0 THEN CONCAT(CAST(user_id AS CHAR), ':', skill_canonical)
      ELSE NULL
    END
  ) STORED,
  created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_user_skills_active (active_unique_key),
  KEY idx_us_user (user_id),
  KEY idx_us_canonical (skill_canonical),
  KEY idx_us_category (category),
  KEY idx_us_status (status),
  KEY idx_us_source (source),
  KEY idx_us_deleted (is_deleted),
  -- RESTRICT: MySQL 8.0.12 rejects CASCADE on this table when active_unique_key is STORED GENERATED
  CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT,
  CONSTRAINT fk_us_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL,
  CONSTRAINT fk_us_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS skill_history (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_skill_id   INT UNSIGNED NULL,
  user_id         INT UNSIGNED NOT NULL,
  skill_canonical VARCHAR(100) NOT NULL,
  from_status     VARCHAR(32)  NULL,
  to_status       VARCHAR(32)  NOT NULL,
  from_source     VARCHAR(32)  NULL,
  to_source       VARCHAR(32)  NULL,
  note            VARCHAR(500) NULL,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_sh_skill (user_skill_id),
  KEY idx_sh_user (user_id),
  KEY idx_sh_canonical (skill_canonical),
  KEY idx_sh_created (created_at),
  CONSTRAINT fk_sh_skill FOREIGN KEY (user_skill_id) REFERENCES user_skills (id) ON DELETE SET NULL,
  CONSTRAINT fk_sh_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS skill_gap_analyses (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id          INT UNSIGNED NOT NULL,
  resume_id        INT UNSIGNED          NOT NULL,
  job_id           INT UNSIGNED          NOT NULL,
  match_id         INT UNSIGNED          NULL,
  result_json      LONGTEXT     NOT NULL,
  algorithm_note   VARCHAR(255) NOT NULL DEFAULT 'gap from rule-match-v1 + Phase5 priority rules',
  is_deleted       TINYINT(1)   NOT NULL DEFAULT 0,
  created_at       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_sga_user (user_id),
  KEY idx_sga_resume (resume_id),
  KEY idx_sga_job (job_id),
  KEY idx_sga_match (match_id),
  KEY idx_sga_created (created_at),
  CONSTRAINT fk_sga_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_sga_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE RESTRICT,
  CONSTRAINT fk_sga_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE RESTRICT,
  CONSTRAINT fk_sga_match FOREIGN KEY (match_id) REFERENCES job_match_records (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS skill_dependencies (
  id                    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  skill_canonical       VARCHAR(100) NOT NULL,
  depends_on_canonical  VARCHAR(100) NOT NULL,
  relation_type         VARCHAR(32)  NOT NULL DEFAULT 'required',
  category              VARCHAR(64)  NULL,
  is_active             TINYINT(1)   NOT NULL DEFAULT 1,
  created_at            DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_skill_dep (skill_canonical, depends_on_canonical),
  KEY idx_sd_skill (skill_canonical),
  KEY idx_sd_depends (depends_on_canonical),
  KEY idx_sd_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT IGNORE INTO skill_dependencies (skill_canonical, depends_on_canonical, relation_type, category, is_active) VALUES
('python进阶', 'python', 'required', 'programming_language', 1),
('fastapi', 'python', 'required', 'backend', 1),
('django', 'python', 'required', 'backend', 1),
('flask', 'python', 'required', 'backend', 1),
('restful api', 'fastapi', 'recommended', 'backend', 1),
('sql', '数据库基础', 'recommended', 'database', 1),
('mysql', 'sql', 'required', 'database', 1),
('postgresql', 'sql', 'required', 'database', 1),
('索引和事务', 'mysql', 'required', 'database', 1),
('数据库性能优化', '索引和事务', 'required', 'database', 1),
('git分支管理', 'git', 'required', 'devtools', 1),
('团队协作', 'git分支管理', 'recommended', 'devtools', 1),
('vue', 'javascript', 'recommended', 'frontend', 1),
('react', 'javascript', 'recommended', 'frontend', 1),
('typescript', 'javascript', 'recommended', 'frontend', 1),
('docker', 'linux', 'recommended', 'devops', 1),
('kubernetes', 'docker', 'required', 'devops', 1);

CREATE TABLE IF NOT EXISTS learning_paths (
  id                   INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id              INT UNSIGNED NOT NULL,
  name                 VARCHAR(200) NOT NULL,
  job_id               INT UNSIGNED          NULL,
  resume_id            INT UNSIGNED          NULL,
  gap_analysis_id      INT UNSIGNED NULL,
  start_date           DATE         NULL,
  end_date             DATE         NULL,
  daily_minutes        INT          NOT NULL DEFAULT 60,
  intensity            VARCHAR(32)  NOT NULL DEFAULT 'medium',
  total_tasks          INT          NOT NULL DEFAULT 0,
  completed_tasks      INT          NOT NULL DEFAULT 0,
  progress_percent     DECIMAL(5,2) NOT NULL DEFAULT 0.00,
  status               VARCHAR(32)  NOT NULL DEFAULT 'not_started',
  plan_source          VARCHAR(32)  NOT NULL DEFAULT 'rule_generated',
  disclaimer           VARCHAR(255) NOT NULL DEFAULT '本学习路线由规则算法生成，尚未接入大模型。',
  snapshot_json        LONGTEXT     NULL,
  is_deleted           TINYINT(1)   NOT NULL DEFAULT 0,
  created_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_lp_user (user_id),
  KEY idx_lp_status (status),
  KEY idx_lp_job (job_id),
  KEY idx_lp_resume (resume_id),
  CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_lp_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL,
  CONSTRAINT fk_lp_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL,
  CONSTRAINT fk_lp_gap FOREIGN KEY (gap_analysis_id) REFERENCES skill_gap_analyses (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS learning_tasks (
  id                   INT UNSIGNED NOT NULL AUTO_INCREMENT,
  path_id              INT UNSIGNED NOT NULL,
  user_id              INT UNSIGNED NOT NULL,
  title                VARCHAR(200) NOT NULL,
  skill_name           VARCHAR(100) NOT NULL,
  skill_canonical      VARCHAR(100) NOT NULL,
  description          TEXT         NULL,
  learning_goal        TEXT         NULL,
  sort_order           INT          NOT NULL DEFAULT 1,
  priority             VARCHAR(16)  NOT NULL DEFAULT 'medium',
  estimated_minutes    INT          NOT NULL DEFAULT 60,
  actual_minutes       INT          NOT NULL DEFAULT 0,
  completion_criteria  TEXT         NULL,
  resources_json       LONGTEXT     NULL,
  status               VARCHAR(32)  NOT NULL DEFAULT 'pending',
  notes                TEXT         NULL,
  started_at           DATETIME     NULL,
  completed_at         DATETIME     NULL,
  is_deleted           TINYINT(1)   NOT NULL DEFAULT 0,
  created_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_lt_path (path_id),
  KEY idx_lt_user (user_id),
  KEY idx_lt_status (status),
  KEY idx_lt_canonical (skill_canonical),
  KEY idx_lt_sort (path_id, sort_order),
  CONSTRAINT fk_lt_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE,
  CONSTRAINT fk_lt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS learning_task_dependencies (
  id                 INT UNSIGNED NOT NULL AUTO_INCREMENT,
  path_id            INT UNSIGNED NOT NULL,
  task_id            INT UNSIGNED NOT NULL,
  depends_on_task_id INT UNSIGNED NOT NULL,
  created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uk_ltd (task_id, depends_on_task_id),
  KEY idx_ltd_path (path_id),
  KEY idx_ltd_task (task_id),
  KEY idx_ltd_dep (depends_on_task_id),
  CONSTRAINT fk_ltd_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE,
  CONSTRAINT fk_ltd_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE,
  CONSTRAINT fk_ltd_dep FOREIGN KEY (depends_on_task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- learning_records: RESTRICT on task/path to protect study history from accidental cascade
CREATE TABLE IF NOT EXISTS learning_records (
  id                INT UNSIGNED NOT NULL AUTO_INCREMENT,
  task_id           INT UNSIGNED NOT NULL,
  path_id           INT UNSIGNED NOT NULL,
  user_id           INT UNSIGNED NOT NULL,
  study_date        DATE         NOT NULL,
  duration_minutes  INT          NOT NULL DEFAULT 0,
  notes             TEXT         NULL,
  outcome           TEXT         NULL,
  self_rating       TINYINT      NULL,
  practice_url      VARCHAR(512) NULL,
  created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_lr_task (task_id),
  KEY idx_lr_path (path_id),
  KEY idx_lr_user (user_id),
  KEY idx_lr_date (study_date),
  CONSTRAINT fk_lr_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE RESTRICT,
  CONSTRAINT fk_lr_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE RESTRICT,
  CONSTRAINT fk_lr_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS learning_resources (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id      INT UNSIGNED NOT NULL,
  task_id      INT UNSIGNED NULL,
  name         VARCHAR(200) NOT NULL,
  resource_type VARCHAR(64) NOT NULL DEFAULT 'link',
  category     VARCHAR(64)  NULL,
  url          VARCHAR(512) NULL,
  description  TEXT         NULL,
  source       VARCHAR(64)  NOT NULL DEFAULT 'user',
  is_favorite  TINYINT(1)   NOT NULL DEFAULT 0,
  is_deleted   TINYINT(1)   NOT NULL DEFAULT 0,
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_lres_user (user_id),
  KEY idx_lres_task (task_id),
  KEY idx_lres_cat (category),
  CONSTRAINT fk_lres_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
  CONSTRAINT fk_lres_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ===========================================================================
-- PART B: Repair helpers (idempotent) for existing MyISAM / incomplete schema
-- ===========================================================================

DROP PROCEDURE IF EXISTS careerpilot_p5_add_index;
DROP PROCEDURE IF EXISTS careerpilot_p5_add_fk;
DROP PROCEDURE IF EXISTS careerpilot_p5_repair;

DELIMITER $$

CREATE PROCEDURE careerpilot_p5_add_index(
  IN p_table VARCHAR(64),
  IN p_index VARCHAR(64),
  IN p_ddl   TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.STATISTICS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = p_table
      AND INDEX_NAME = p_index
  ) THEN
    SET @sql = p_ddl;
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END$$

CREATE PROCEDURE careerpilot_p5_add_fk(
  IN p_table VARCHAR(64),
  IN p_fk    VARCHAR(64),
  IN p_ddl   TEXT
)
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.TABLE_CONSTRAINTS
    WHERE TABLE_SCHEMA = DATABASE()
      AND TABLE_NAME = p_table
      AND CONSTRAINT_NAME = p_fk
      AND CONSTRAINT_TYPE = 'FOREIGN KEY'
  ) THEN
    SET @sql = p_ddl;
    PREPARE stmt FROM @sql;
    EXECUTE stmt;
    DEALLOCATE PREPARE stmt;
  END IF;
END$$

CREATE PROCEDURE careerpilot_p5_repair()
BEGIN
  -- 1) Engine → InnoDB
  ALTER TABLE user_skills ENGINE=InnoDB;
  ALTER TABLE skill_history ENGINE=InnoDB;
  ALTER TABLE skill_gap_analyses ENGINE=InnoDB;
  ALTER TABLE skill_dependencies ENGINE=InnoDB;
  ALTER TABLE learning_paths ENGINE=InnoDB;
  ALTER TABLE learning_tasks ENGINE=InnoDB;
  ALTER TABLE learning_task_dependencies ENGINE=InnoDB;
  ALTER TABLE learning_records ENGINE=InnoDB;
  ALTER TABLE learning_resources ENGINE=InnoDB;

  -- 2) Align PK / user_id / Phase5 link columns (types must match parents for FKs)
  -- user_skills
  ALTER TABLE user_skills
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY user_id INT UNSIGNED NOT NULL,
    MODIFY resume_id INT UNSIGNED NULL,
    MODIFY job_id INT UNSIGNED NULL;

  -- skill_history
  ALTER TABLE skill_history
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY user_skill_id INT UNSIGNED NULL,
    MODIFY user_id INT UNSIGNED NOT NULL;

  -- skill_gap_analyses
  ALTER TABLE skill_gap_analyses
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY user_id INT UNSIGNED NOT NULL,
    MODIFY resume_id INT UNSIGNED NOT NULL,
    MODIFY job_id INT UNSIGNED NOT NULL,
    MODIFY match_id INT UNSIGNED NULL;

  -- skill_dependencies
  ALTER TABLE skill_dependencies
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT;

  -- learning_paths
  ALTER TABLE learning_paths
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY user_id INT UNSIGNED NOT NULL,
    MODIFY job_id INT UNSIGNED NULL,
    MODIFY resume_id INT UNSIGNED NULL,
    MODIFY gap_analysis_id INT UNSIGNED NULL;

  -- learning_tasks
  ALTER TABLE learning_tasks
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY path_id INT UNSIGNED NOT NULL,
    MODIFY user_id INT UNSIGNED NOT NULL;

  -- learning_task_dependencies
  ALTER TABLE learning_task_dependencies
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY path_id INT UNSIGNED NOT NULL,
    MODIFY task_id INT UNSIGNED NOT NULL,
    MODIFY depends_on_task_id INT UNSIGNED NOT NULL;

  -- learning_records
  ALTER TABLE learning_records
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY task_id INT UNSIGNED NOT NULL,
    MODIFY path_id INT UNSIGNED NOT NULL,
    MODIFY user_id INT UNSIGNED NOT NULL;

  -- learning_resources
  ALTER TABLE learning_resources
    MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    MODIFY user_id INT UNSIGNED NOT NULL,
    MODIFY task_id INT UNSIGNED NULL;

  -- 3) UNIQUE indexes
  CALL careerpilot_p5_add_index(
    'user_skills', 'uk_user_skills_active',
    'ALTER TABLE user_skills ADD UNIQUE KEY uk_user_skills_active (active_unique_key)'
  );
  CALL careerpilot_p5_add_index(
    'skill_dependencies', 'uk_skill_dep',
    'ALTER TABLE skill_dependencies ADD UNIQUE KEY uk_skill_dep (skill_canonical, depends_on_canonical)'
  );
  CALL careerpilot_p5_add_index(
    'learning_task_dependencies', 'uk_ltd',
    'ALTER TABLE learning_task_dependencies ADD UNIQUE KEY uk_ltd (task_id, depends_on_task_id)'
  );

  -- 4) Foreign keys (RESTRICT on learning_records to protect history)
  CALL careerpilot_p5_add_fk('user_skills', 'fk_us_user',
    'ALTER TABLE user_skills ADD CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT');
  CALL careerpilot_p5_add_fk('user_skills', 'fk_us_resume',
    'ALTER TABLE user_skills ADD CONSTRAINT fk_us_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL');
  CALL careerpilot_p5_add_fk('user_skills', 'fk_us_job',
    'ALTER TABLE user_skills ADD CONSTRAINT fk_us_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL');

  CALL careerpilot_p5_add_fk('skill_history', 'fk_sh_skill',
    'ALTER TABLE skill_history ADD CONSTRAINT fk_sh_skill FOREIGN KEY (user_skill_id) REFERENCES user_skills (id) ON DELETE SET NULL');
  CALL careerpilot_p5_add_fk('skill_history', 'fk_sh_user',
    'ALTER TABLE skill_history ADD CONSTRAINT fk_sh_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE');

  CALL careerpilot_p5_add_fk('skill_gap_analyses', 'fk_sga_user',
    'ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('skill_gap_analyses', 'fk_sga_resume',
    'ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE RESTRICT');
  CALL careerpilot_p5_add_fk('skill_gap_analyses', 'fk_sga_job',
    'ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE RESTRICT');
  CALL careerpilot_p5_add_fk('skill_gap_analyses', 'fk_sga_match',
    'ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_match FOREIGN KEY (match_id) REFERENCES job_match_records (id) ON DELETE SET NULL');

  CALL careerpilot_p5_add_fk('learning_paths', 'fk_lp_user',
    'ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('learning_paths', 'fk_lp_job',
    'ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL');
  CALL careerpilot_p5_add_fk('learning_paths', 'fk_lp_resume',
    'ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL');
  CALL careerpilot_p5_add_fk('learning_paths', 'fk_lp_gap',
    'ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_gap FOREIGN KEY (gap_analysis_id) REFERENCES skill_gap_analyses (id) ON DELETE SET NULL');

  CALL careerpilot_p5_add_fk('learning_tasks', 'fk_lt_path',
    'ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('learning_tasks', 'fk_lt_user',
    'ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE');

  CALL careerpilot_p5_add_fk('learning_task_dependencies', 'fk_ltd_path',
    'ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('learning_task_dependencies', 'fk_ltd_task',
    'ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('learning_task_dependencies', 'fk_ltd_dep',
    'ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_dep FOREIGN KEY (depends_on_task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE');

  CALL careerpilot_p5_add_fk('learning_records', 'fk_lr_task',
    'ALTER TABLE learning_records ADD CONSTRAINT fk_lr_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE RESTRICT');
  CALL careerpilot_p5_add_fk('learning_records', 'fk_lr_path',
    'ALTER TABLE learning_records ADD CONSTRAINT fk_lr_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE RESTRICT');
  CALL careerpilot_p5_add_fk('learning_records', 'fk_lr_user',
    'ALTER TABLE learning_records ADD CONSTRAINT fk_lr_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT');

  CALL careerpilot_p5_add_fk('learning_resources', 'fk_lres_user',
    'ALTER TABLE learning_resources ADD CONSTRAINT fk_lres_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE');
  CALL careerpilot_p5_add_fk('learning_resources', 'fk_lres_task',
    'ALTER TABLE learning_resources ADD CONSTRAINT fk_lres_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE SET NULL');
END$$

DELIMITER ;

CALL careerpilot_p5_repair();

DROP PROCEDURE IF EXISTS careerpilot_p5_repair;
DROP PROCEDURE IF EXISTS careerpilot_p5_add_index;
DROP PROCEDURE IF EXISTS careerpilot_p5_add_fk;
