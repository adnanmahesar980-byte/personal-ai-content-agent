from __future__ import annotations

import sqlite3
from datetime import date
from uuid import uuid4

from app.database.sqlite import SQLiteDatabase


class DailyDraftQuotaError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class AutomaticDraftQuotaRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def reserve(
        self,
        project_id: int,
        commit_hash: str,
        force_approve: bool = False,
        approval_reason: str = "",
    ) -> dict[str, str | int]:
        today = date.today().isoformat()
        reason = approval_reason.strip()
        if force_approve and not reason:
            raise DailyDraftQuotaError(
                422,
                "draft_approval_reason_required",
                "Provide a reason to approve a second automatic draft today",
            )

        with self.database.transaction(immediate=True) as connection:
            self._expire_stale_reservations(connection)
            rows = connection.execute(
                """
                SELECT slot_number, project_id, commit_hash
                FROM automatic_draft_reservations
                WHERE local_date = ?
                ORDER BY slot_number
                """,
                (today,),
            ).fetchall()
            if any(
                row["project_id"] == project_id
                and row["commit_hash"] == commit_hash
                for row in rows
            ):
                raise DailyDraftQuotaError(
                    409,
                    "draft_generation_in_progress",
                    "A draft is already being generated for this commit",
                )

            if force_approve:
                if len(rows) == 0:
                    raise DailyDraftQuotaError(
                        409,
                        "extra_draft_requires_first_draft",
                        "The extra-draft approval applies only after today's first draft",
                    )
                if len(rows) >= 2 or any(row["slot_number"] == 2 for row in rows):
                    raise DailyDraftQuotaError(
                        429,
                        "daily_draft_limit_reached",
                        "The two-draft daily maximum has already been reached",
                    )
                slot_number = 2
            else:
                if rows:
                    raise DailyDraftQuotaError(
                        429,
                        "extra_draft_approval_required",
                        "Today's automatic draft limit is used; approve the second draft with a reason to continue",
                    )
                slot_number = 1

            reservation_id = str(uuid4())
            connection.execute(
                """
                INSERT INTO automatic_draft_reservations (
                    reservation_id,
                    local_date,
                    slot_number,
                    project_id,
                    commit_hash,
                    approval_reason,
                    status
                ) VALUES (?, ?, ?, ?, ?, ?, 'reserved')
                """,
                (
                    reservation_id,
                    today,
                    slot_number,
                    project_id,
                    commit_hash,
                    reason if force_approve else None,
                ),
            )
        return {
            "reservation_id": reservation_id,
            "local_date": today,
            "slot_number": slot_number,
            "approval_reason": reason,
        }

    def release(self, reservation_id: str) -> bool:
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                """
                DELETE FROM automatic_draft_reservations
                WHERE reservation_id = ? AND status = 'reserved'
                """,
                (reservation_id,),
            )
            return cursor.rowcount == 1

    def current_usage(self) -> dict[str, int | str | bool]:
        today = date.today().isoformat()
        with self.database.transaction(immediate=True) as connection:
            self._expire_stale_reservations(connection)
            rows = connection.execute(
                """
                SELECT slot_number
                FROM automatic_draft_reservations
                WHERE local_date = ?
                ORDER BY slot_number
                """,
                (today,),
            ).fetchall()
        used = len(rows)
        return {
            "local_date": today,
            "drafts_used": used,
            "standard_draft_used": any(row["slot_number"] == 1 for row in rows),
            "extra_draft_used": any(row["slot_number"] == 2 for row in rows),
            "extra_approval_available": used == 1
            and all(row["slot_number"] == 1 for row in rows),
            "standard_daily_limit": 1,
            "daily_maximum_with_approval": 2,
        }

    @staticmethod
    def _expire_stale_reservations(connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            DELETE FROM automatic_draft_reservations
            WHERE status = 'reserved'
              AND post_id IS NULL
              AND created_at < strftime(
                  '%Y-%m-%dT%H:%M:%fZ',
                  'now',
                  '-10 minutes'
              )
            """
        )
