-- CareerPilot AI — Phase 2 safe upgrade (does NOT drop existing Phase 1 data)
USE careerpilot_ai;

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
  KEY idx_resumes_is_deleted (is_deleted),
  CONSTRAINT fk_resumes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
