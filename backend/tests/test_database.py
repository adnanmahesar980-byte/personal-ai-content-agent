import shutil
import sqlite3
from pathlib import Path

import pytest

from app.database import SQLiteDatabase


@pytest.fixture
def database(tmp_path):
    database = SQLiteDatabase(tmp_path / "test.sqlite3")
    database.migrate()
    return database


def test_migrations_are_idempotent_and_create_linkedin_agent_tables(database):
    database.migrate()

    with database.connection() as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        versions = connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()
        post_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(linkedin_post_drafts)")
        }

    assert {
        "projects",
        "activity_sources",
        "activity_logs",
        "linkedin_post_drafts",
        "workspace_analyses",
        "automatic_draft_reservations",
    }.issubset(tables)
    assert {"title", "project_id", "category", "markdown_path", "evidence_json"} <= post_columns
    assert [row["version"] for row in versions] == [1, 2, 3, 4]


def test_transaction_rolls_back_and_legacy_foreign_keys_remain_enforced(database):
    with pytest.raises(sqlite3.IntegrityError):
        with database.transaction() as connection:
            connection.execute(
                "INSERT INTO projects (name) VALUES (?)", ("Rollback project",)
            )
            connection.execute(
                "INSERT INTO tasks (title, project_id) VALUES (?, ?)",
                ("Invalid foreign key", 9999),
            )

    with database.connection() as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM projects"
        ).fetchone()[0] == 0


def test_new_migration_preserves_existing_productivity_and_post_data(tmp_path):
    migration_directory = tmp_path / "old-migrations"
    migration_directory.mkdir()
    source_directory = Path(__file__).parents[1] / "app" / "database" / "migrations"
    for name in ("001_initial_schema.sql", "002_linkedin_post_drafts.sql"):
        shutil.copyfile(source_directory / name, migration_directory / name)

    database_path = tmp_path / "existing.sqlite3"
    old_database = SQLiteDatabase(database_path, migration_directory)
    old_database.migrate()
    with old_database.transaction() as connection:
        project = connection.execute(
            "INSERT INTO projects (name) VALUES (?)",
            ("Legacy project",),
        )
        project_id = project.lastrowid
        connection.execute(
            "INSERT INTO tasks (project_id, title) VALUES (?, ?)",
            (project_id, "Keep this legacy task"),
        )
        connection.execute(
            "INSERT INTO linkedin_post_drafts (reporting_date, content) VALUES (?, ?)",
            ("2026-12-25", "Keep this legacy post"),
        )

    SQLiteDatabase(database_path).migrate()
    with SQLiteDatabase(database_path).connection() as connection:
        task = connection.execute("SELECT title FROM tasks").fetchone()
        post = connection.execute(
            "SELECT content FROM linkedin_post_drafts"
        ).fetchone()
        versions = connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()

    assert task["title"] == "Keep this legacy task"
    assert post["content"] == "Keep this legacy post"
    assert [row["version"] for row in versions] == [1, 2, 3, 4]


def test_backup_is_a_restorable_database_copy(database, tmp_path):
    with database.transaction() as connection:
        connection.execute("INSERT INTO projects (name) VALUES (?)", ("Backup test",))
    backup_path = database.backup(tmp_path / "backups" / "copy.sqlite3")

    with sqlite3.connect(backup_path) as connection:
        row = connection.execute("SELECT name FROM projects").fetchone()

    assert row == ("Backup test",)


def test_backup_refuses_to_overwrite_existing_file(database, tmp_path):
    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"keep")

    with pytest.raises(FileExistsError):
        database.backup(destination)

    assert destination.read_bytes() == b"keep"
