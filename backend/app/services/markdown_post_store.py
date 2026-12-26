import os
import re
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from app.api.errors import APIException
from app.config import LINKEDIN_POSTS_DIR


class MarkdownPostStore:
    def __init__(self, posts_directory: str | Path = LINKEDIN_POSTS_DIR) -> None:
        self.posts_directory = Path(posts_directory).resolve()
        self.storage_root = self.posts_directory.parent.resolve()

    def save(self, post: dict[str, Any]) -> str:
        destination = self._destination(post)
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = self._render(post)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=destination.parent,
                prefix=f".{destination.stem}-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
            os.replace(temporary_path, destination)
        except OSError as error:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()
            raise APIException(
                500,
                "markdown_post_save_failed",
                "The post could not be saved to its Markdown file",
            ) from error
        return destination.relative_to(self.storage_root).as_posix()

    def read(self, post: dict[str, Any]) -> str:
        path = self._destination(post)
        try:
            return path.read_text(encoding="utf-8")
        except OSError as error:
            raise APIException(
                404,
                "markdown_post_not_found",
                "The Markdown post file is unavailable",
            ) from error

    def exists(self, post: dict[str, Any]) -> bool:
        return self._destination(post).is_file()

    def absolute_path(self, post: dict[str, Any]) -> str:
        return str(self._destination(post))

    def delete(self, post: dict[str, Any]) -> None:
        path = self._destination(post)
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            raise APIException(
                500,
                "markdown_post_delete_failed",
                "The Markdown post file could not be deleted",
            ) from error

    def _destination(self, post: dict[str, Any]) -> Path:
        stored_path = post.get("markdown_path")
        if stored_path:
            destination = (self.storage_root / stored_path).resolve()
            try:
                destination.relative_to(self.posts_directory)
            except ValueError as error:
                raise APIException(
                    500,
                    "markdown_path_invalid",
                    "The Markdown post path is invalid",
                ) from error
            return destination

        project_slug = _slug(post.get("project_name") or "unassigned-project")
        reporting_date = post.get("reporting_date")
        try:
            folder_date = date.fromisoformat(str(reporting_date)).isoformat()
        except ValueError as error:
            raise APIException(
                500,
                "markdown_date_invalid",
                "The post date is invalid",
            ) from error
        feature_slug = _slug(post.get("title") or "meaningful-progress")
        filename = f"post_{folder_date}_{feature_slug}_{int(post['id']):03d}.md"
        destination = (
            self.posts_directory / project_slug / "LinkedIn post" / filename
        ).resolve()
        try:
            destination.relative_to(self.posts_directory)
        except ValueError as error:
            raise APIException(
                500,
                "markdown_path_invalid",
                "The Markdown post path is invalid",
            ) from error
        return destination

    @staticmethod
    def _render(post: dict[str, Any]) -> str:
        content = str(post["content"]).strip()
        status = str(post["status"])
        return (
            f"# {post['title']}\n\n"
            f"- Project: {post['project_name']}\n"
            f"- Category: {post['category']}\n"
            f"- Created: {post['created_at']}\n"
            f"- Status: {status}\n\n"
            f"## LinkedIn post\n\n{content}\n"
        )


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    slug = slug[:60] or "project"
    reserved_names = {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{index}" for index in range(1, 10)),
        *(f"lpt{index}" for index in range(1, 10)),
    }
    return f"{slug}-project" if slug in reserved_names else slug
