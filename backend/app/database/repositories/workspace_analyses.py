import json
from typing import Any

from app.database.sqlite import SQLiteDatabase


class WorkspaceAnalysisRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def save(
        self,
        workspace_path: str,
        project_name: str,
        analysis: dict[str, Any],
    ) -> dict[str, Any]:
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT project_id FROM workspace_analyses WHERE workspace_path = ?",
                (workspace_path,),
            ).fetchone()
            if existing:
                project_id = existing["project_id"]
            else:
                project = connection.execute(
                    "SELECT id FROM projects WHERE name = ?",
                    (project_name,),
                ).fetchone()
                if project:
                    project_id = project["id"]
                else:
                    cursor = connection.execute(
                        "INSERT INTO projects (name, description) VALUES (?, ?)",
                        (project_name, analysis["summary"]),
                    )
                    project_id = cursor.lastrowid

            connection.execute("UPDATE workspace_analyses SET is_active = 0")
            connection.execute(
                """
                INSERT INTO workspace_analyses (
                    project_id, workspace_path, analysis_json, is_active
                ) VALUES (?, ?, ?, 1)
                ON CONFLICT (workspace_path) DO UPDATE SET
                    project_id = excluded.project_id,
                    analysis_json = excluded.analysis_json,
                    is_active = 1,
                    analyzed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                """,
                (
                    project_id,
                    workspace_path,
                    json.dumps(analysis, ensure_ascii=True),
                ),
            )
            row = connection.execute(
                self._joined_query("WHERE wa.workspace_path = ?"),
                (workspace_path,),
            ).fetchone()
            return self._decode_row(row)

    def list(self) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            rows = connection.execute(
                self._joined_query("ORDER BY wa.analyzed_at DESC, wa.id DESC")
            ).fetchall()
        return [self._decode_row(row) for row in rows]

    def get_active(self) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                self._joined_query(
                    "WHERE wa.is_active = 1 ORDER BY wa.analyzed_at DESC, wa.id DESC LIMIT 1"
                )
            ).fetchone()
        return self._decode_row(row) if row else None

    def get_by_workspace_path(self, workspace_path: str) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                self._joined_query("WHERE wa.workspace_path = ?"),
                (workspace_path,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def remove_pending_change(self, project_id: int, commit_hash: str) -> bool:
        with self.database.transaction() as connection:
            row = connection.execute(
                """
                SELECT id, analysis_json
                FROM workspace_analyses
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                return False
            analysis = json.loads(row["analysis_json"])
            pending = analysis.get("pending_meaningful_changes", [])
            remaining = [
                change
                for change in pending
                if change.get("commit_hash") != commit_hash
            ]
            if len(remaining) == len(pending):
                return False
            analysis["pending_meaningful_changes"] = remaining
            connection.execute(
                """
                UPDATE workspace_analyses
                SET analysis_json = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (json.dumps(analysis, ensure_ascii=True), row["id"]),
            )
            return True

    def activate(self, project_id: int) -> dict[str, Any] | None:
        with self.database.transaction() as connection:
            row = connection.execute(
                """
                SELECT id
                FROM workspace_analyses
                WHERE project_id = ?
                ORDER BY analyzed_at DESC, id DESC
                LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            if row is None:
                return None
            connection.execute("UPDATE workspace_analyses SET is_active = 0")
            connection.execute(
                """
                UPDATE workspace_analyses
                SET is_active = 1,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (row["id"],),
            )
            active = connection.execute(
                self._joined_query("WHERE wa.id = ?"),
                (row["id"],),
            ).fetchone()
        return self._decode_row(active) if active else None

    @staticmethod
    def _joined_query(where_clause: str) -> str:
        return f"""
            SELECT
                wa.id AS analysis_id,
                wa.project_id,
                wa.workspace_path,
                wa.analysis_json,
                wa.is_active,
                wa.approved_at,
                wa.analyzed_at,
                p.name AS project_name,
                p.description AS project_description
            FROM workspace_analyses wa
            JOIN projects p ON p.id = wa.project_id
            {where_clause}
        """

    @staticmethod
    def _decode_row(row: Any) -> dict[str, Any]:
        result = dict(row)
        result["analysis"] = json.loads(result.pop("analysis_json"))
        result["is_active"] = bool(result["is_active"])
        return result
