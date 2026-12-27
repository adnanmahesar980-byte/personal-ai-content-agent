import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


MIGRATION_PATTERN = re.compile(r"^(?P<version>\d+)_(?P<name>[a-zA-Z0-9_-]+)\.sql$")
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class SQLiteDatabase:
    def __init__(
        self,
        path: str | Path,
        migrations_dir: str | Path = MIGRATIONS_DIR,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.path = Path(path)
        self.migrations_dir = Path(migrations_dir)
        self.timeout_seconds = timeout_seconds

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(
            self.path,
            timeout=self.timeout_seconds,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            f"PRAGMA busy_timeout = {max(0, int(self.timeout_seconds * 1000))}"
        )
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._open()
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        connection = self._open()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def migrate(self) -> None:
        migrations = self._load_migrations()
        with self.transaction() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL DEFAULT (
                        strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    )
                )
                """
            )
            applied = {
                row["version"]
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                )
            }
            known_versions = {version for version, _name, _path in migrations}
            unknown_versions = applied - known_versions
            if unknown_versions:
                versions = ", ".join(str(version) for version in sorted(unknown_versions))
                raise RuntimeError(
                    f"Database has migrations unavailable in this source tree: {versions}"
                )

        for version, name, migration_path in migrations:
            with self.transaction() as connection:
                already_applied = connection.execute(
                    "SELECT 1 FROM schema_migrations WHERE version = ?",
                    (version,),
                ).fetchone()
                if already_applied:
                    continue
                for statement in _iter_sql_statements(
                    migration_path.read_text(encoding="utf-8")
                ):
                    connection.execute(statement)
                connection.execute(
                    "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                    (version, name),
                )

    def backup(self, destination: str | Path) -> Path:
        destination_path = Path(destination)
        if destination_path.resolve() == self.path.resolve():
            raise ValueError("Backup destination must differ from the database path")
        if destination_path.exists():
            raise FileExistsError(destination_path)
        destination_path.parent.mkdir(parents=True, exist_ok=True)

        source = self._open()
        target = sqlite3.connect(destination_path)
        try:
            source.backup(target)
        except Exception:
            target.close()
            source.close()
            destination_path.unlink(missing_ok=True)
            raise
        else:
            target.close()
            source.close()
        return destination_path

    def _load_migrations(self) -> list[tuple[int, str, Path]]:
        if not self.migrations_dir.is_dir():
            raise FileNotFoundError(
                f"Database migrations directory not found: {self.migrations_dir}"
            )
        migrations: list[tuple[int, str, Path]] = []
        seen_versions: set[int] = set()
        for path in sorted(self.migrations_dir.glob("*.sql")):
            match = MIGRATION_PATTERN.fullmatch(path.name)
            if not match:
                raise ValueError(f"Invalid migration filename: {path.name}")
            version = int(match.group("version"))
            if version in seen_versions:
                raise ValueError(f"Duplicate database migration version: {version}")
            seen_versions.add(version)
            migrations.append((version, path.name, path))
        if not migrations:
            raise FileNotFoundError(
                f"No SQL migrations found in {self.migrations_dir}"
            )
        return sorted(migrations, key=lambda migration: migration[0])


def _iter_sql_statements(script: str) -> Iterator[str]:
    statement = ""
    for line in script.splitlines():
        statement += line + "\n"
        if sqlite3.complete_statement(statement):
            if statement.strip():
                yield statement
            statement = ""
    if statement.strip():
        raise ValueError("Incomplete SQL statement in migration")
