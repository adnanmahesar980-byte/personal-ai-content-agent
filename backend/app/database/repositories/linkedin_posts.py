from __future__ import annotations

import json
from datetime import date
from typing import Any

from app.database.sqlite import SQLiteDatabase


class LinkedInPostRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def create(
        self,
        project_id: int,
        title: str,
        category: str,
        content: str,
        evidence: dict[str, Any],
        quota_reservation_id: str | None = None,
    ) -> dict[str, Any] | None:
        with self.database.transaction() as connection:
            project = connection.execute(
                "SELECT name FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if project is None:
                return None
            cursor = connection.execute(
                """
                INSERT INTO linkedin_post_drafts (
                    reporting_date,
                    project_id,
                    project_name,
                    title,
                    category,
                    content,
                    evidence_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    date.today().isoformat(),
                    project_id,
                    project["name"],
                    title,
                    category,
                    content,
                    json.dumps(evidence, ensure_ascii=True),
                ),
            )
            post_id = cursor.lastrowid
            if quota_reservation_id is not None:
                quota_cursor = connection.execute(
                    """
                    UPDATE automatic_draft_reservations
                    SET status = 'consumed',
                        post_id = ?
                    WHERE reservation_id = ? AND status = 'reserved'
                    """,
                    (post_id, quota_reservation_id),
                )
                if quota_cursor.rowcount != 1:
                    raise RuntimeError("The daily draft quota reservation is no longer available")
            row = connection.execute(
                self._query("WHERE draft.id = ?"),
                (post_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def list(self) -> list[dict[str, Any]]:
        with self.database.connection() as connection:
            return [
                self._decode_row(row)
                for row in connection.execute(
                    self._query("ORDER BY draft.created_at DESC, draft.id DESC")
                ).fetchall()
            ]

    def get(self, post_id: int) -> dict[str, Any] | None:
        with self.database.connection() as connection:
            row = connection.execute(
                self._query("WHERE draft.id = ?"),
                (post_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def update_content(
        self,
        post_id: int,
        title: str | None,
        content: str | None,
        evidence: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT status FROM linkedin_post_drafts WHERE id = ?",
                (post_id,),
            ).fetchone()
            if existing is None:
                return None
            if existing["status"] == "posted":
                raise ValueError("A post marked as posted cannot be edited")
            connection.execute(
                """
                UPDATE linkedin_post_drafts
                SET title = COALESCE(?, title),
                    content = COALESCE(?, content),
                    evidence_json = COALESCE(?, evidence_json),
                    status = 'draft',
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (
                    title,
                    content,
                    json.dumps(evidence, ensure_ascii=True) if evidence is not None else None,
                    post_id,
                ),
            )
            row = connection.execute(
                self._query("WHERE draft.id = ?"),
                (post_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def set_markdown_path(
        self,
        post_id: int,
        markdown_path: str,
    ) -> dict[str, Any] | None:
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE linkedin_post_drafts
                SET markdown_path = ?
                WHERE id = ?
                """,
                (markdown_path, post_id),
            )
            row = connection.execute(
                self._query("WHERE draft.id = ?"),
                (post_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def update_status(self, post_id: int, status: str) -> dict[str, Any] | None:
        if status not in {"draft", "saved_for_later", "posted"}:
            raise ValueError("Unsupported LinkedIn post status")
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE linkedin_post_drafts
                SET status = ?,
                    posted_at = CASE
                        WHEN ? = 'posted' THEN COALESCE(
                            posted_at,
                            strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                        )
                        ELSE NULL
                    END,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
                """,
                (status, status, post_id),
            )
            row = connection.execute(
                self._query("WHERE draft.id = ?"),
                (post_id,),
            ).fetchone()
        return self._decode_row(row) if row else None

    def delete(self, post_id: int) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "DELETE FROM linkedin_post_drafts WHERE id = ?",
                (post_id,),
            )
            return cursor.rowcount > 0

    @staticmethod
    def _query(where_clause: str) -> str:
        return f"""
            SELECT
                draft.*,
                COALESCE(project.name, draft.project_name) AS resolved_project_name
            FROM linkedin_post_drafts AS draft
            LEFT JOIN projects AS project ON project.id = draft.project_id
            {where_clause}
        """

    @staticmethod
    def _decode_row(row: Any) -> dict[str, Any]:
        result = dict(row)
        result["project_name"] = result.pop("resolved_project_name")
        return result
