from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.api.errors import APIException
from app.config import PROJECT_REPORTS_DIR, PROJECT_ROOT
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository
from app.services.workspace_analyzer import (
    WorkspaceAnalysisError,
    WorkspaceAnalyzer,
    is_meaningful_progress,
)

_MAX_README_BYTES = 128_000
_MAX_REPORTED_SOURCE_FILES = 400


class WorkspaceService:
    def __init__(
        self,
        repository: WorkspaceAnalysisRepository,
        analyzer: WorkspaceAnalyzer,
        reports_directory: str | Path = PROJECT_REPORTS_DIR,
    ) -> None:
        self.repository = repository
        self.analyzer = analyzer
        self.reports_directory = Path(reports_directory)

    def analyze(self, workspace_path: str) -> dict[str, Any]:
        try:
            analysis = self.analyzer.analyze(workspace_path)
        except WorkspaceAnalysisError as error:
            raise APIException(
                422,
                "workspace_analysis_failed",
                str(error),
            ) from error
        previous = self.repository.get_by_workspace_path(analysis["workspace_path"])
        previous_analysis = previous["analysis"] if previous else {}
        previous_changes = previous_analysis.get("recent_changes", [])
        previous_hashes = {
            change.get("commit_hash")
            for change in previous_changes
            if isinstance(change, dict) and change.get("commit_hash")
        }
        if previous and not previous_hashes:
            previous_hashes = {
                change.get("commit_hash")
                for change in analysis.get("recent_changes", [])
                if change.get("commit_hash")
            }
        newly_detected_changes = (
            [
                change
                for change in analysis.get("recent_changes", [])
                if change.get("commit_hash") not in previous_hashes
                and is_meaningful_progress(change)
            ]
            if previous
            else []
        )
        pending_changes = previous_analysis.get("pending_meaningful_changes", [])
        pending_by_hash = {
            change.get("commit_hash"): change
            for change in pending_changes
            if isinstance(change, dict) and change.get("commit_hash")
        }
        pending_by_hash.update(
            {
                change["commit_hash"]: change
                for change in newly_detected_changes
            }
        )
        pending_meaningful_changes = list(pending_by_hash.values())
        analysis["pending_meaningful_changes"] = pending_meaningful_changes
        workspace = self.repository.save(
            analysis["workspace_path"],
            analysis["project_name"],
            analysis,
        )
        workspace["pending_meaningful_changes"] = pending_meaningful_changes
        return workspace

    def list(self) -> list[dict[str, Any]]:
        return self.repository.list()

    def active(self) -> dict[str, Any]:
        workspace = self.repository.get_active()
        if workspace is None:
            raise APIException(
                404,
                "workspace_not_analyzed",
                "Analyze a workspace from VS Code before using the dashboard",
            )
        return workspace

    def activate(self, project_id: int) -> dict[str, Any]:
        workspace = self.repository.activate(project_id)
        if workspace is None:
            raise APIException(
                404,
                "workspace_not_found",
                "The selected project has no analyzed workspace",
            )
        return workspace

    def report(self) -> dict[str, Any]:
        workspace = self.active()
        try:
            analysis = self.analyzer.analyze(workspace["workspace_path"])
        except WorkspaceAnalysisError as error:
            raise APIException(
                422,
                "workspace_analysis_failed",
                str(error),
            ) from error
        analysis["pending_meaningful_changes"] = workspace["analysis"].get(
            "pending_meaningful_changes",
            [],
        )
        workspace = self.repository.save(
            analysis["workspace_path"],
            analysis["project_name"],
            analysis,
        )
        readme, readme_warning = self._read_readme(workspace["workspace_path"])
        sections = self._report_sections(workspace, readme, readme_warning)
        generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        markdown = self._render_report(workspace["project_name"], generated_at, sections)
        report_path = self._report_path(
            workspace["project_name"],
            workspace["project_id"],
        )
        self._save_report(report_path, markdown)
        try:
            relative_report_path = report_path.resolve().relative_to(
                PROJECT_ROOT.resolve()
            ).as_posix()
        except ValueError:
            relative_report_path = report_path.name
        return {
            "project_name": workspace["project_name"],
            "report_path": relative_report_path,
            "markdown_url": "/api/workspaces/report/markdown",
            "sections": sections,
        }

    def markdown_report(self) -> str:
        workspace = self.active()
        report_path = self._report_path(
            workspace["project_name"],
            workspace["project_id"],
        )
        try:
            return report_path.read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise APIException(
                404,
                "project_report_not_found",
                "Generate a project report before downloading it",
            ) from error
        except OSError as error:
            raise APIException(
                500,
                "project_report_read_failed",
                "The project report could not be read",
            ) from error

    def markdown_report_filename(self) -> str:
        workspace = self.active()
        return self._report_path(
            workspace["project_name"],
            workspace["project_id"],
        ).name

    def _report_path(self, project_name: str, project_id: int) -> Path:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", project_name.strip().lower()).strip("-")
        slug = slug[:80] or "project"
        return self.reports_directory / f"{slug}_{project_id}_report.md"

    @staticmethod
    def _read_readme(workspace_path: str) -> tuple[str, str]:
        root = Path(workspace_path)
        candidates = [
            root / "README.md",
            root / "readme.md",
            root / "Readme.md",
        ]
        readme_path = next(
            (
                candidate
                for candidate in candidates
                if candidate.exists() or candidate.is_symlink()
            ),
            None,
        )
        if readme_path is None:
            return "", "No root README.md was found; some project details may be incomplete."
        if readme_path.is_symlink():
            return "", "README.md was a symlink and was excluded from the report."
        if not readme_path.is_file():
            return "", "No root README.md was found; some project details may be incomplete."
        try:
            if readme_path.stat().st_size > _MAX_README_BYTES:
                return "", "README.md exceeded the report size limit and was omitted."
            return readme_path.read_text(encoding="utf-8"), ""
        except (OSError, UnicodeDecodeError):
            return "", "README.md could not be read and was omitted from the report."

    @staticmethod
    def _report_sections(
        workspace: dict[str, Any],
        readme: str,
        readme_warning: str,
    ) -> list[dict[str, str]]:
        analysis = workspace["analysis"]
        architecture = analysis["architecture"]
        documentation = _parse_readme(readme)
        files = analysis.get("source_files", [])
        feature_text = _matching_readme_sections(
            documentation,
            r"feature|scope|capabilit|functionality|what it does",
        )
        setup_text = _matching_readme_sections(
            documentation,
            r"setup|install|getting started|quick ?start|run|development",
        )
        test_text = _matching_readme_sections(
            documentation,
            r"test|verification|quality|check|lint",
        )
        frontend_files = [
            path
            for path in files
            if any(
                part.lower() in {"frontend", "client", "web", "ui"}
                for part in Path(path).parts
            )
            or Path(path).suffix.lower() in {".html", ".css", ".jsx", ".tsx"}
        ]
        backend_files = [
            path
            for path in files
            if any(
                part.lower() in {"backend", "server", "api"}
                for part in Path(path).parts
            )
        ]
        test_files = [
            path
            for path in files
            if any(
                part.lower() in {"test", "tests", "spec", "specs"}
                for part in Path(path).parts
            )
            or re.search(r"(?:test|spec)", Path(path).stem, re.IGNORECASE)
        ]
        dependencies = architecture.get("dependency_names", [])
        technologies = analysis.get("technologies", [])

        purpose = _matching_readme_sections(
            documentation,
            r"purpose|overview|about|description|what is",
            include_overview=True,
        ) or analysis.get("summary", "No project purpose was detected.")
        features = feature_text or (
            "No dedicated features or scope section was found in README.md."
        )
        setup = setup_text or "No setup or run instructions were found in README.md."
        tests = test_text or "No test or verification section was found in README.md."
        if test_files:
            tests += "\n\nDetected test-related source files:\n" + "\n".join(
                f"- {path}" for path in test_files
            )
        if readme_warning:
            purpose += f"\n\nReport note: {readme_warning}"

        sections = [
            {"title": "Project purpose", "content": purpose},
            {"title": "Features and scope", "content": features},
            {
                "title": "Frontend",
                "content": _report_inventory(
                    frontend_files,
                    architecture.get("frontend_components", []),
                ),
            },
            {
                "title": "Backend and API",
                "content": _report_inventory(
                    backend_files or architecture.get("python_modules", []),
                    architecture.get("api_routes", []),
                ),
            },
            {
                "title": "Technologies and dependencies",
                "content": _report_inventory(technologies, dependencies),
            },
            {"title": "Setup and run instructions", "content": setup},
            {"title": "Tests and verification", "content": tests},
            {
                "title": "Source file inventory",
                "content": _report_inventory(
                    files[:_MAX_REPORTED_SOURCE_FILES],
                    [],
                    len(files) - _MAX_REPORTED_SOURCE_FILES,
                ),
            },
            {
                "title": "Recent development evidence",
                "content": _report_inventory(
                    [
                        f"{change['subject']} ({', '.join(change['changed_files'])})"
                        if change["changed_files"]
                        else change["subject"]
                        for change in analysis.get("recent_changes", [])
                    ],
                    [],
                ),
            },
        ]
        if readme:
            sections.append({"title": "README.md (full text)", "content": readme})
        return sections

    @staticmethod
    def _render_report(
        project_name: str,
        generated_at: str,
        sections: list[dict[str, str]],
    ) -> str:
        parts = [
            f"# Project Report: {project_name}",
            "",
            f"Generated: {generated_at}",
            "",
        ]
        for section in sections:
            parts.extend(
                (
                    f"## {section['title']}",
                    "",
                    section["content"].strip() or "No details detected.",
                    "",
                )
            )
        return "\n".join(parts).rstrip() + "\n"

    def _save_report(self, report_path: Path, content: str) -> None:
        temporary_path: Path | None = None
        try:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=report_path.parent,
                prefix=".project-report-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(content)
            os.replace(temporary_path, report_path)
        except OSError as error:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink()
            raise APIException(
                500,
                "project_report_save_failed",
                "The project report could not be saved in the data folder",
            ) from error


def _parse_readme(content: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title = "Overview"
    current_lines: list[str] = []
    heading_seen = False
    for line in content.splitlines():
        heading = re.match(r"^\s{0,3}(#{1,3})\s+(.+?)\s*#*\s*$", line)
        if heading:
            sections.append((current_title, "\n".join(current_lines).strip()))
            current_title = (
                "Overview"
                if not heading_seen and len(heading.group(1)) == 1
                else heading.group(2)
            )
            heading_seen = True
            current_lines = []
        else:
            current_lines.append(line)
    sections.append((current_title, "\n".join(current_lines).strip()))
    return [(title, text) for title, text in sections if text]


def _matching_readme_sections(
    sections: list[tuple[str, str]],
    pattern: str,
    include_overview: bool = False,
) -> str:
    matches = [
        f"### {title}\n{text}"
        for title, text in sections
        if re.search(pattern, title, re.IGNORECASE)
        or (include_overview and title == "Overview")
    ]
    return "\n\n".join(matches)


def _report_inventory(
    first: list[str],
    second: list[str],
    omitted: int = 0,
) -> str:
    items = dict.fromkeys(value for value in [*first, *second] if value)
    lines = [f"- {value}" for value in items]
    if omitted > 0:
        lines.append(f"- {omitted} additional entries omitted from this section.")
    return "\n".join(lines) if lines else "No details were detected."
