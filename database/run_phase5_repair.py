"""Execute Phase 5 structural repair against live MySQL (no DROP/TRUNCATE/DELETE).

Idempotent. Uses AUTOCOMMIT for DDL (MySQL DDL auto-commits anyway).

Usage:
  backend/.venv/Scripts/python.exe database/run_phase5_repair.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import text  # noqa: E402

from app.core.database import engine  # noqa: E402

TABLES = [
    "user_skills",
    "skill_history",
    "skill_gap_analyses",
    "skill_dependencies",
    "learning_paths",
    "learning_tasks",
    "learning_task_dependencies",
    "learning_records",
    "learning_resources",
]


def _has_index(conn, table: str, index: str) -> bool:
    return (
        conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t AND INDEX_NAME=:i
                """
            ),
            {"t": table, "i": index},
        ).scalar()
        or 0
    ) > 0


def _has_fk(conn, table: str, fk: str) -> bool:
    return (
        conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS
                WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t
                  AND CONSTRAINT_NAME=:c AND CONSTRAINT_TYPE='FOREIGN KEY'
                """
            ),
            {"t": table, "c": fk},
        ).scalar()
        or 0
    ) > 0


def _counts(conn) -> dict[str, int]:
    return {t: conn.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar() for t in TABLES}


def _exec(conn, sql: str) -> None:
    print(f"  SQL: {sql[:140]}{'...' if len(sql) > 140 else ''}")
    conn.execute(text(sql))


def _add_fk(conn, table: str, name: str, preferred: str, fallback: str | None = None) -> str:
    if _has_fk(conn, table, name):
        print(f"  skip fk {name}")
        return "exists"
    try:
        _exec(conn, preferred)
        print(f"  OK {name}")
        return "ok"
    except Exception as exc:
        if fallback is None:
            raise
        print(f"  preferred failed {name}: {exc}; trying fallback")
        _exec(conn, fallback)
        print(f"  OK fallback {name}")
        return "fallback"


def main() -> None:
    eng = engine.execution_options(isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        before = _counts(conn)
        print("BEFORE counts:", before)

        print("\n[1] ENGINE=InnoDB")
        for t in TABLES:
            eng_name = conn.execute(
                text(
                    "SELECT ENGINE FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t"
                ),
                {"t": t},
            ).scalar()
            if eng_name != "InnoDB":
                _exec(conn, f"ALTER TABLE `{t}` ENGINE=InnoDB")
            else:
                print(f"  skip engine {t} (already InnoDB)")

        print("\n[2] Column type alignment")
        alters = [
            "ALTER TABLE user_skills MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY user_id INT UNSIGNED NOT NULL, MODIFY resume_id INT NULL, MODIFY job_id INT NULL",
            "ALTER TABLE skill_history MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY user_skill_id INT UNSIGNED NULL, MODIFY user_id INT UNSIGNED NOT NULL",
            "ALTER TABLE skill_gap_analyses MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY user_id INT UNSIGNED NOT NULL, MODIFY resume_id INT NOT NULL, "
            "MODIFY job_id INT NOT NULL, MODIFY match_id INT NULL",
            "ALTER TABLE skill_dependencies MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT",
            "ALTER TABLE learning_paths MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY user_id INT UNSIGNED NOT NULL, MODIFY job_id INT NULL, "
            "MODIFY resume_id INT NULL, MODIFY gap_analysis_id INT UNSIGNED NULL",
            "ALTER TABLE learning_tasks MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY path_id INT UNSIGNED NOT NULL, MODIFY user_id INT UNSIGNED NOT NULL",
            "ALTER TABLE learning_task_dependencies MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY path_id INT UNSIGNED NOT NULL, MODIFY task_id INT UNSIGNED NOT NULL, "
            "MODIFY depends_on_task_id INT UNSIGNED NOT NULL",
            "ALTER TABLE learning_records MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY task_id INT UNSIGNED NOT NULL, MODIFY path_id INT UNSIGNED NOT NULL, "
            "MODIFY user_id INT UNSIGNED NOT NULL",
            "ALTER TABLE learning_resources MODIFY id INT UNSIGNED NOT NULL AUTO_INCREMENT, "
            "MODIFY user_id INT UNSIGNED NOT NULL, MODIFY task_id INT UNSIGNED NULL",
        ]
        for sql in alters:
            _exec(conn, sql)

        print("\n[3] UNIQUE indexes")
        for table, name, ddl in [
            (
                "user_skills",
                "uk_user_skills_active",
                "ALTER TABLE user_skills ADD UNIQUE KEY uk_user_skills_active (active_unique_key)",
            ),
            (
                "skill_dependencies",
                "uk_skill_dep",
                "ALTER TABLE skill_dependencies ADD UNIQUE KEY uk_skill_dep (skill_canonical, depends_on_canonical)",
            ),
            (
                "learning_task_dependencies",
                "uk_ltd",
                "ALTER TABLE learning_task_dependencies ADD UNIQUE KEY uk_ltd (task_id, depends_on_task_id)",
            ),
        ]:
            if _has_index(conn, table, name):
                print(f"  skip index {name}")
            else:
                _exec(conn, ddl)

        print("\n[4] Foreign keys")
        # Note: fk_us_user ON DELETE CASCADE fails on MySQL 8.0.12 with generated
        # active_unique_key; RESTRICT is used as safe fallback.
        fks = [
            (
                "user_skills",
                "fk_us_user",
                "ALTER TABLE user_skills ADD CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE user_skills ADD CONSTRAINT fk_us_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "user_skills",
                "fk_us_resume",
                "ALTER TABLE user_skills ADD CONSTRAINT fk_us_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL",
                None,
            ),
            (
                "user_skills",
                "fk_us_job",
                "ALTER TABLE user_skills ADD CONSTRAINT fk_us_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL",
                None,
            ),
            (
                "skill_history",
                "fk_sh_skill",
                "ALTER TABLE skill_history ADD CONSTRAINT fk_sh_skill FOREIGN KEY (user_skill_id) REFERENCES user_skills (id) ON DELETE SET NULL",
                None,
            ),
            (
                "skill_history",
                "fk_sh_user",
                "ALTER TABLE skill_history ADD CONSTRAINT fk_sh_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE skill_history ADD CONSTRAINT fk_sh_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "skill_gap_analyses",
                "fk_sga_user",
                "ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "skill_gap_analyses",
                "fk_sga_resume",
                "ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE RESTRICT",
                None,
            ),
            (
                "skill_gap_analyses",
                "fk_sga_job",
                "ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE RESTRICT",
                None,
            ),
            (
                "skill_gap_analyses",
                "fk_sga_match",
                "ALTER TABLE skill_gap_analyses ADD CONSTRAINT fk_sga_match FOREIGN KEY (match_id) REFERENCES job_match_records (id) ON DELETE SET NULL",
                None,
            ),
            (
                "learning_paths",
                "fk_lp_user",
                "ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "learning_paths",
                "fk_lp_job",
                "ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_job FOREIGN KEY (job_id) REFERENCES job_positions (id) ON DELETE SET NULL",
                None,
            ),
            (
                "learning_paths",
                "fk_lp_resume",
                "ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_resume FOREIGN KEY (resume_id) REFERENCES resumes (id) ON DELETE SET NULL",
                None,
            ),
            (
                "learning_paths",
                "fk_lp_gap",
                "ALTER TABLE learning_paths ADD CONSTRAINT fk_lp_gap FOREIGN KEY (gap_analysis_id) REFERENCES skill_gap_analyses (id) ON DELETE SET NULL",
                None,
            ),
            (
                "learning_tasks",
                "fk_lt_path",
                "ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE",
                "ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE RESTRICT",
            ),
            (
                "learning_tasks",
                "fk_lt_user",
                "ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE learning_tasks ADD CONSTRAINT fk_lt_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "learning_task_dependencies",
                "fk_ltd_path",
                "ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE CASCADE",
                None,
            ),
            (
                "learning_task_dependencies",
                "fk_ltd_task",
                "ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE",
                None,
            ),
            (
                "learning_task_dependencies",
                "fk_ltd_dep",
                "ALTER TABLE learning_task_dependencies ADD CONSTRAINT fk_ltd_dep FOREIGN KEY (depends_on_task_id) REFERENCES learning_tasks (id) ON DELETE CASCADE",
                None,
            ),
            (
                "learning_records",
                "fk_lr_task",
                "ALTER TABLE learning_records ADD CONSTRAINT fk_lr_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE RESTRICT",
                None,
            ),
            (
                "learning_records",
                "fk_lr_path",
                "ALTER TABLE learning_records ADD CONSTRAINT fk_lr_path FOREIGN KEY (path_id) REFERENCES learning_paths (id) ON DELETE RESTRICT",
                None,
            ),
            (
                "learning_records",
                "fk_lr_user",
                "ALTER TABLE learning_records ADD CONSTRAINT fk_lr_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
                None,
            ),
            (
                "learning_resources",
                "fk_lres_user",
                "ALTER TABLE learning_resources ADD CONSTRAINT fk_lres_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE",
                "ALTER TABLE learning_resources ADD CONSTRAINT fk_lres_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE RESTRICT",
            ),
            (
                "learning_resources",
                "fk_lres_task",
                "ALTER TABLE learning_resources ADD CONSTRAINT fk_lres_task FOREIGN KEY (task_id) REFERENCES learning_tasks (id) ON DELETE SET NULL",
                None,
            ),
        ]
        for table, name, preferred, fallback in fks:
            _add_fk(conn, table, name, preferred, fallback)

        after = _counts(conn)
        print("\nAFTER counts:", after)
        if before != after:
            raise RuntimeError(f"ROW COUNT MISMATCH: before={before} after={after}")
        print("Row counts unchanged: OK")


if __name__ == "__main__":
    main()
