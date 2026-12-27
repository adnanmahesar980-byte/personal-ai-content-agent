from __future__ import annotations

import json
from typing import Any

from app.api.errors import APIException
from app.database.repositories.draft_quota import (
    AutomaticDraftQuotaRepository,
    DailyDraftQuotaError,
)
from app.database.repositories.linkedin_posts import LinkedInPostRepository
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository
from app.services.ai_post_generator import AIPostGenerator
from app.services.markdown_post_store import MarkdownPostStore
from app.services.workspace_analyzer import is_meaningful_progress


class LinkedInPostService:
    def __init__(
        self,
        repository: LinkedInPostRepository,
        workspace_repository: WorkspaceAnalysisRepository,
        markdown_store: MarkdownPostStore,
        generator: AIPostGenerator,
    ) -> None:
        self.repository = repository
        self.workspace_repository = workspace_repository
        self.markdown_store = markdown_store
        self.generator = generator
        self.draft_quota = AutomaticDraftQuotaRepository(repository.database)

    def list(self) -> list[dict[str, Any]]:
        return [self._response(self._ensure_markdown(post)) for post in self.repository.list()]

    def create_manual(
        self,
        title: str,
        category: str,
        content: str,
    ) -> dict[str, Any]:
        workspace = self._active_workspace()
        post = self.repository.create(
            workspace["project_id"],
            title,
            category,
            content,
            {"source": "user-authored"},
        )
        if post is None:
            raise APIException(404, "workspace_project_not_found", "Project not found")
        return self._response(self._ensure_markdown(post, refresh=True))

    def generate(
        self,
        category: str,
        output_language: str,
        project_id: int,
        focus_commit_hash: str,
        ai_consent: bool,
        user_context: str,
        force_approve: bool = False,
        approval_reason: str = "",
    ) -> dict[str, Any]:
        if not ai_consent:
            raise APIException(
                403,
                "ai_sharing_consent_required",
                "Confirm that you want to send the project summary and commit metadata to the configured AI provider",
            )
        workspace = self._active_workspace()
        if workspace["project_id"] != project_id:
            raise APIException(
                409,
                "workspace_changed",
                "The selected project changed. Analyze it again before generating a draft",
            )
        analysis = workspace["analysis"]
        if self._focus_commit_has_post(focus_commit_hash):
            raise APIException(
                409,
                "meaningful_change_already_drafted",
                "A LinkedIn draft already exists for this meaningful project change",
            )
        focus_change = self._focus_change(analysis, focus_commit_hash)
        try:
            reservation = self.draft_quota.reserve(
                project_id,
                focus_commit_hash,
                force_approve,
                approval_reason,
            )
        except DailyDraftQuotaError as error:
            raise APIException(error.status_code, error.code, str(error)) from error

        post_created = False
        try:
            generated = self.generator.generate(
                analysis,
                category,
                user_context,
                output_language,
                focus_change,
            )
            evidence = self.generator.evidence_for(
                analysis,
                user_context,
                output_language,
                focus_change,
            )
            evidence["automatic_draft_policy"] = {
                "local_date": reservation["local_date"],
                "slot_number": reservation["slot_number"],
                "approval_reason": reservation["approval_reason"] or None,
            }
            try:
                post = self.repository.create(
                    workspace["project_id"],
                    generated["title"],
                    category,
                    generated["content"],
                    evidence,
                    quota_reservation_id=str(reservation["reservation_id"]),
                )
            except RuntimeError as error:
                raise APIException(
                    500,
                    "draft_quota_commit_failed",
                    "The saved draft's daily quota could not be recorded",
                ) from error
            if post is None:
                raise APIException(
                    404,
                    "workspace_project_not_found",
                    "Project not found",
                )
            post_created = True
            response = self._response(self._ensure_markdown(post, refresh=True))
        finally:
            if not post_created:
                self.draft_quota.release(str(reservation["reservation_id"]))
        self.workspace_repository.remove_pending_change(
            project_id,
            focus_commit_hash,
        )
        return response

    def automatic_draft_usage(self) -> dict[str, int | str | bool]:
        return self.draft_quota.current_usage()

    def get(self, post_id: int) -> dict[str, Any]:
        post = self.repository.get(post_id)
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        return self._response(self._ensure_markdown(post))

    def update_content(
        self,
        post_id: int,
        title: str | None,
        content: str | None,
    ) -> dict[str, Any]:
        if title is None and content is None:
            raise APIException(422, "post_update_empty", "Provide a title or post content to update")
        self.get(post_id)
        try:
            post = self.repository.update_content(post_id, title, content)
        except ValueError as error:
            raise APIException(409, "linkedin_post_already_posted", str(error)) from error
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        return self._response(self._ensure_markdown(post, refresh=True))

    def update_status(self, post_id: int, status: str) -> dict[str, Any]:
        try:
            post = self.repository.update_status(post_id, status)
        except ValueError as error:
            raise APIException(422, "linkedin_post_status_invalid", str(error)) from error
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        return self._response(self._ensure_markdown(post, refresh=True))

    def regenerate(
        self,
        post_id: int,
        ai_consent: bool,
        user_context: str,
        output_language: str,
        focus_commit_hash: str | None = None,
    ) -> dict[str, Any]:
        if not ai_consent:
            raise APIException(
                403,
                "ai_sharing_consent_required",
                "Confirm that you want to send the saved project evidence to the configured AI provider",
            )
        post = self.repository.get(post_id)
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        if post["status"] == "posted":
            raise APIException(
                409,
                "linkedin_post_already_posted",
                "A post marked as posted cannot be regenerated",
            )
        try:
            evidence = json.loads(post["evidence_json"])
        except (json.JSONDecodeError, TypeError) as error:
            raise APIException(
                409,
                "linkedin_post_evidence_unavailable",
                "Saved project evidence is unavailable for this post",
            ) from error
        if not isinstance(evidence, dict) or "summary" not in evidence:
            raise APIException(
                409,
                "linkedin_post_evidence_unavailable",
                "This post has no analyzed project evidence and cannot be regenerated",
            )
        focus = evidence.get("focus_change")
        if (
            not isinstance(focus, dict)
            or not isinstance(focus.get("commit_hash"), str)
            or not is_meaningful_progress(focus)
            or (focus_commit_hash and focus_commit_hash != focus["commit_hash"])
        ):
            raise APIException(
                409,
                "linkedin_post_focus_unavailable",
                "The meaningful project change for this draft is unavailable",
            )
        context = user_context.strip() or evidence.get("user_confirmed_context", "")
        language = output_language
        focus_change = {
            "commit_hash": focus["commit_hash"],
            "subject": focus["subject"],
            "changed_files": focus["changed_files"],
        }
        generated = self.generator.generate(
            evidence,
            post["category"],
            context,
            language,
            focus_change,
        )
        updated_evidence = self.generator.evidence_for(
            evidence,
            context,
            language,
            focus_change,
        )
        updated = self.repository.update_content(
            post_id,
            generated["title"],
            generated["content"],
            updated_evidence,
        )
        if updated is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        return self._response(self._ensure_markdown(updated, refresh=True))

    def markdown(self, post_id: int) -> str:
        post = self.repository.get(post_id)
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        self._ensure_markdown(post)
        return self.markdown_store.read(post)

    def delete(self, post_id: int) -> None:
        post = self.repository.get(post_id)
        if post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        self.markdown_store.delete(post)
        if not self.repository.delete(post_id):
            raise APIException(404, "linkedin_post_not_found", "Post not found")

    def _active_workspace(self) -> dict[str, Any]:
        workspace = self.workspace_repository.get_active()
        if workspace is None:
            raise APIException(
                409,
                "workspace_not_analyzed",
                "Analyze a workspace from VS Code before creating a post",
            )
        return workspace

    @staticmethod
    def _focus_change(
        analysis: dict[str, Any],
        commit_hash: str,
    ) -> dict[str, Any]:
        pending_changes = analysis.get("pending_meaningful_changes", [])
        change = next(
            (
                item
                for item in pending_changes
                if item.get("commit_hash") == commit_hash
            ),
            None,
        )
        if (
            change is None
            or not is_meaningful_progress(change)
        ):
            raise APIException(
                422,
                "meaningful_progress_required",
                "Select a newly detected meaningful project change before generating a draft",
            )
        return change

    def _focus_commit_has_post(self, commit_hash: str) -> bool:
        for post in self.repository.list():
            try:
                evidence = json.loads(post["evidence_json"])
            except (json.JSONDecodeError, TypeError):
                continue
            focus = evidence.get("focus_change") if isinstance(evidence, dict) else None
            if isinstance(focus, dict) and focus.get("commit_hash") == commit_hash:
                return True
        return False

    def _ensure_markdown(
        self,
        post: dict[str, Any],
        refresh: bool = False,
    ) -> dict[str, Any]:
        if not refresh and post.get("markdown_path") and self.markdown_store.exists(post):
            return post
        markdown_path = self.markdown_store.save(post)
        updated_post = self.repository.set_markdown_path(post["id"], markdown_path)
        if updated_post is None:
            raise APIException(404, "linkedin_post_not_found", "Post not found")
        return updated_post

    def _response(self, post: dict[str, Any]) -> dict[str, Any]:
        try:
            evidence = json.loads(post["evidence_json"])
        except (json.JSONDecodeError, TypeError):
            evidence = {}
        focus_change = evidence.get("focus_change") if isinstance(evidence, dict) else None
        return {
            "id": post["id"],
            "project_id": post["project_id"],
            "project_name": post["project_name"],
            "title": post["title"],
            "category": post["category"],
            "output_language": evidence.get("output_language"),
            "focus_commit_hash": (
                focus_change.get("commit_hash")
                if isinstance(focus_change, dict)
                else None
            ),
            "focus_subject": (
                focus_change.get("subject")
                if isinstance(focus_change, dict)
                and isinstance(focus_change.get("subject"), str)
                else None
            ),
            "focus_changed_files": (
                focus_change.get("changed_files", [])
                if isinstance(focus_change, dict)
                and isinstance(focus_change.get("changed_files"), list)
                else []
            ),
            "content": post["content"],
            "markdown_path": post["markdown_path"],
            "markdown_absolute_path": self.markdown_store.absolute_path(post),
            "markdown_url": f"/api/linkedin-posts/{post['id']}/markdown",
            "can_regenerate": (
                isinstance(evidence, dict)
                and "summary" in evidence
                and isinstance(evidence.get("focus_change"), dict)
            ),
            "status": post["status"],
            "posted_at": post["posted_at"],
            "created_at": post["created_at"],
            "updated_at": post["updated_at"],
        }
