import ast
import json
import os
import re
import subprocess
import tomllib
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any


_EXCLUDED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".idea",
    ".vscode",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "__pycache__",
    ".aws",
    ".ssh",
    ".secrets",
    "secrets",
    "node_modules",
    "venv",
    ".venv",
    ".next",
    ".tox",
    ".cache",
    "target",
    "dist",
    "build",
    "coverage",
    "data",
}
_SENSITIVE_NAMES = {
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials",
    "credentials.json",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
}
_SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".pkey"}
_SOURCE_SUFFIXES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".html": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".cs": "C#",
}
_MAX_FILES = 400
_MAX_DIRECTORIES = 1200
_MAX_FILE_BYTES = 512_000
_MAX_GIT_COMMITS = 30
_MIN_MEANINGFUL_DIFF_LINES = 12
_PROGRESS_FILE_SUFFIXES = {
    ".cfg",
    ".css",
    ".html",
    ".ini",
    ".js",
    ".jsx",
    ".json",
    ".md",
    ".py",
    ".rs",
    ".sql",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yml",
    ".yaml",
}
_LOCKFILE_NAMES = {
    "cargo.lock",
    "package-lock.json",
    "poetry.lock",
    "pnpm-lock.yaml",
    "requirements.lock",
    "uv.lock",
    "yarn.lock",
}
_SECRET_PATTERN = re.compile(
    r"(?i)(api[_ -]?key|access[_ -]?token|refresh[_ -]?token|"
    r"password|passwd|client[_ -]?secret|secret|authorization)"
    r"(\s*[:=]\s*)([^\s,;]+)"
)
_TOKEN_PATTERN = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{15,}|"
    r"AKIA[0-9A-Z]{16}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|"
    r"gsk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|"
    r"Bearer\s+[A-Za-z0-9._~-]{12,}|"
    r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})\b"
)
_TRIVIAL_COMMIT = re.compile(
    r"^(?:updates?|fixes?|wip|changes?|misc(?:ellaneous)?|minor changes?|"
    r"initial commit|first commit)(?:\s*[:.-].*)?$",
    re.IGNORECASE,
)
_MEANINGFUL_PROGRESS_SUBJECT = re.compile(
    r"\b(?:feat(?:ure)?|implement(?:s|ed|ing)?|integrat(?:e|es|ed|ing)|"
    r"add(?:s|ed|ing)?|introduc(?:e|es|ed|ing)|build(?:s|ing)?|deliver(?:s|ed|ing)?|"
    r"refactor(?:s|ed|ing)?|architect(?:ure|ural)?|optim(?:ize|izes|ized|izing|ise|ises|ised|ising)|"
    r"improv(?:e|es|ed|ing)|enhanc(?:e|es|ed|ing)|fallback|rate[- ]limit(?:ing)?|"
    r"\brag\b|retrieval|accuracy|automation|support(?:s|ed|ing)?|"
    r"extend(?:s|ed|ing)?|document(?:ation)?|secure|security|performance|complete(?:s|d|ing)?)\b",
    re.IGNORECASE,
)
_JS_COMPONENT = re.compile(
    r"(?:export\s+)?(?:default\s+)?(?:function|class)\s+([A-Z][A-Za-z0-9_]*)"
    r"|(?:export\s+)?(?:const|let)\s+([A-Z][A-Za-z0-9_]*)\s*="
)
_JS_IMPORT = re.compile(
    r"(?:from\s*|import\s*)['\"]([@A-Za-z0-9_./-]+)['\"]"
)
_JS_ROUTE = re.compile(
    r"\b(?:app|router)\.(get|post|put|patch|delete)\s*\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)


class WorkspaceAnalysisError(Exception):
    pass


def is_meaningful_progress(change: dict[str, Any]) -> bool:
    subject = str(change.get("subject", "")).strip()
    changed_files = change.get("changed_files", [])
    if not subject or not isinstance(changed_files, list) or not changed_files:
        return False
    has_meaningful_subject = bool(
        _MEANINGFUL_PROGRESS_SUBJECT.search(subject)
        and not _TRIVIAL_COMMIT.fullmatch(subject)
    )
    return has_meaningful_subject or _has_substantial_diff(change)


def _has_substantial_diff(change: dict[str, Any]) -> bool:
    stats = change.get("diff_stats")
    changed_files = change.get("changed_files")
    if not isinstance(stats, dict) or not isinstance(changed_files, list):
        return False
    insertions = stats.get("insertions")
    deletions = stats.get("deletions")
    if not isinstance(insertions, int) or not isinstance(deletions, int):
        return False
    if insertions + deletions < _MIN_MEANINGFUL_DIFF_LINES:
        return False
    return any(
        Path(path).suffix.lower() in _PROGRESS_FILE_SUFFIXES
        and Path(path).name.lower() not in _LOCKFILE_NAMES
        for path in changed_files
        if isinstance(path, str)
    )


class WorkspaceAnalyzer:
    def analyze(self, workspace_path: str | Path) -> dict[str, Any]:
        root = self.validate_path(workspace_path)
        file_paths, scan_limited = self._list_source_files(root)
        languages = Counter(path.suffix.lower() for path in file_paths)
        python_modules: list[str] = []
        frontend_components: list[str] = []
        imports: set[str] = set()
        api_routes: list[str] = []
        module_dependencies: list[str] = []
        analysis_warnings: list[str] = []
        for relative in file_paths:
            if relative.suffix.lower() == ".py":
                parsed = self._inspect_python_file(
                    root / relative,
                    relative,
                    imports,
                    python_modules,
                    api_routes,
                    module_dependencies,
                )
            elif relative.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"}:
                parsed = self._inspect_javascript_file(
                    root / relative,
                    relative,
                    imports,
                    frontend_components,
                    api_routes,
                    module_dependencies,
                )
            else:
                parsed = True
            if not parsed:
                analysis_warnings.append(
                    "Some source files could not be decoded or parsed; their component metadata may be incomplete."
                )

        dependencies, manifest_warnings = self._dependencies(root, file_paths)
        analysis_warnings.extend(manifest_warnings)
        if scan_limited:
            analysis_warnings.append(
                "Some files were omitted because they exceeded scan size or workspace limits."
            )
        technologies = self._technologies(
            dependencies,
            imports,
            {self._language_name(suffix) for suffix in languages},
        )
        recent_changes, git_history_available = self._recent_commits(root)
        meaningful_changes = [
            change
            for change in recent_changes
            if is_meaningful_progress(change)
        ]
        commits = [change["subject"] for change in meaningful_changes]
        folders = sorted(
            {
                part
                for path in file_paths
                for part in path.parts[:2]
                if len(path.parts) > 1
            }
        )[:40]
        language_counts = {
            self._language_name(suffix): count
            for suffix, count in sorted(languages.items())
        }
        name = root.name or str(root)
        summary = self._summary(name, technologies, language_counts)

        return {
            "project_name": name,
            "workspace_path": str(root),
            "summary": summary,
            "technologies": technologies,
            "architecture": {
                "languages": language_counts,
                "top_level_folders": folders,
                "python_modules": sorted(set(python_modules))[:80],
                "frontend_components": sorted(set(frontend_components))[:80],
                "api_routes": sorted(set(api_routes))[:80],
                "module_dependencies": sorted(set(module_dependencies))[:120],
                "dependency_names": dependencies[:100],
            },
            "source_files": [path.as_posix() for path in file_paths],
            "recent_commits": commits[:20],
            "recent_changes": meaningful_changes[:20],
            "milestones": commits[:20],
            "git_history_available": git_history_available,
            "files_analyzed": len(file_paths),
            "analysis_warnings": sorted(set(analysis_warnings)),
            "analysis_scope": (
                "Bounded file names, dependency manifests, Python imports and route "
                "declarations, JavaScript/TypeScript component names, and redacted Git "
                "subjects, changed paths, and diff statistics. Source file bodies are "
                "not retained or sent to the AI provider."
            ),
        }

    @staticmethod
    def validate_path(path: str | Path) -> Path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            raise WorkspaceAnalysisError("Workspace path must be absolute")
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise WorkspaceAnalysisError("Workspace path is unavailable") from error
        if not resolved.is_dir():
            raise WorkspaceAnalysisError("Workspace path must be a directory")
        return resolved

    def _list_source_files(self, root: Path) -> tuple[list[Path], bool]:
        relative_files: list[Path] = []
        visited_directories = 0
        scan_limited = False

        def raise_walk_error(_error: OSError) -> None:
            raise WorkspaceAnalysisError("Workspace could not be scanned safely")

        try:
            for current, directories, filenames in os.walk(
                root,
                topdown=True,
                followlinks=False,
                onerror=raise_walk_error,
            ):
                current_path = Path(current)
                visited_directories += 1
                if visited_directories > _MAX_DIRECTORIES:
                    scan_limited = True
                    break
                depth = len(current_path.relative_to(root).parts)
                directories[:] = sorted(
                    directory
                    for directory in directories
                    if directory.lower() not in _EXCLUDED_DIRECTORIES
                    and not (current_path / directory).is_symlink()
                    and depth < 12
                )
                for filename in filenames:
                    candidate = current_path / filename
                    relative = candidate.relative_to(root)
                    if candidate.is_symlink() or self._is_sensitive(relative):
                        continue
                    if relative.suffix.lower() not in _SOURCE_SUFFIXES:
                        continue
                    try:
                        if candidate.stat().st_size > _MAX_FILE_BYTES:
                            scan_limited = True
                            continue
                    except OSError:
                        scan_limited = True
                        continue
                    relative_files.append(relative)
                    if len(relative_files) >= _MAX_FILES:
                        return sorted(relative_files), True
        except OSError as error:
            raise WorkspaceAnalysisError("Workspace could not be scanned safely") from error
        return sorted(relative_files), scan_limited

    @staticmethod
    def _is_sensitive(relative: Path) -> bool:
        path = PurePosixPath(relative.as_posix())
        name = path.name.lower()
        parts = {part.lower() for part in path.parts}
        if name in _SENSITIVE_NAMES or Path(name).suffix.lower() in _SENSITIVE_SUFFIXES:
            return True
        if name.startswith(".env") or any(
            part in {".aws", ".ssh", ".secrets", "secrets"} for part in parts
        ):
            return True
        return any(marker in name for marker in ("credential", "secret", "token"))

    @staticmethod
    def _inspect_python_file(
        source_path: Path,
        relative_path: Path,
        imports: set[str],
        modules: list[str],
        routes: list[str],
        module_dependencies: list[str],
    ) -> bool:
        try:
            tree = ast.parse(source_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, SyntaxError):
            return False
        modules.append(relative_path.with_suffix("").as_posix())
        module_name = relative_path.with_suffix("").as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported = alias.name
                    imports.add(imported.split(".", maxsplit=1)[0])
                    module_dependencies.append(f"{module_name} -> {imported}")
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".", maxsplit=1)[0])
                module_dependencies.append(
                    f"{module_name} -> {'.' * node.level}{node.module}"
                )
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for decorator in node.decorator_list:
                    if not isinstance(decorator, ast.Call):
                        continue
                    function = decorator.func
                    if not isinstance(function, ast.Attribute):
                        continue
                    if function.attr.lower() not in {
                        "get", "post", "put", "patch", "delete", "route"
                    }:
                        continue
                    if decorator.args and isinstance(decorator.args[0], ast.Constant):
                        route = decorator.args[0].value
                        if isinstance(route, str):
                            routes.append(f"{function.attr.upper()} {route}")
        return True

    @staticmethod
    def _inspect_javascript_file(
        source_path: Path,
        relative_path: Path,
        imports: set[str],
        components: list[str],
        routes: list[str],
        module_dependencies: list[str],
    ) -> bool:
        try:
            source = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        module_name = relative_path.with_suffix("").as_posix()
        for match in _JS_COMPONENT.finditer(source):
            component_name = match.group(1) or match.group(2)
            if component_name:
                components.append(f"{component_name} ({module_name})")
        for imported in _JS_IMPORT.findall(source):
            package = imported.split("/", maxsplit=1)[0]
            if package.startswith("@"):
                package = "/".join(imported.split("/")[:2])
            imports.add(package)
            if imported.startswith("."):
                module_dependencies.append(f"{module_name} -> {imported}")
        for method, route in _JS_ROUTE.findall(source):
            routes.append(f"{method.upper()} {route}")
        return True

    @staticmethod
    def _dependencies(
        root: Path,
        source_files: list[Path],
    ) -> tuple[list[str], list[str]]:
        names: set[str] = set()
        warnings: list[str] = []
        package_manifests = {root / "package.json"}
        for source_file in source_files:
            directory = root / source_file.parent
            while directory != root:
                package_manifests.add(directory / "package.json")
                directory = directory.parent
        for package_json in sorted(package_manifests):
            package_text = _read_small_manifest(package_json)
            if package_text is None:
                if package_json.exists() and not package_json.is_symlink():
                    warnings.append("A package.json manifest was too large or could not be read.")
                continue
            try:
                manifest = json.loads(package_text)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                manifest = None
            if isinstance(manifest, dict):
                for section in ("dependencies", "devDependencies"):
                    values = manifest.get(section, {})
                    if isinstance(values, dict):
                        names.update(str(name) for name in values)
            else:
                warnings.append("A package.json manifest could not be parsed.")

        pyproject = root / "pyproject.toml"
        pyproject_text = _read_small_manifest(pyproject)
        if pyproject_text is not None:
            try:
                manifest = tomllib.loads(pyproject_text)
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
                manifest = None
            if isinstance(manifest, dict):
                project = manifest.get("project", {})
                if isinstance(project, dict):
                    dependencies = project.get("dependencies", [])
                    if isinstance(dependencies, list):
                        names.update(_normalise_requirement(item) for item in dependencies)
            elif pyproject.exists():
                warnings.append("A pyproject.toml manifest could not be parsed.")

        for filename in ("requirements.txt", "requirements-dev.txt"):
            requirements = root / filename
            requirements_text = _read_small_manifest(requirements)
            if requirements_text is None:
                if requirements.exists() and not requirements.is_symlink():
                    warnings.append(f"{filename} was too large or could not be read.")
                continue
            lines = requirements_text.splitlines()
            names.update(
                _normalise_requirement(line)
                for line in lines
                if line.strip() and not line.lstrip().startswith("#")
            )
        return sorted(name for name in names if name), warnings

    @staticmethod
    def _technologies(
        dependencies: list[str],
        imports: set[str],
        languages: set[str],
    ) -> list[str]:
        known = {
            "fastapi": "FastAPI",
            "flask": "Flask",
            "django": "Django",
            "react": "React",
            "next": "Next.js",
            "vue": "Vue",
            "svelte": "Svelte",
            "express": "Express",
            "pytest": "pytest",
            "sqlalchemy": "SQLAlchemy",
            "pydantic": "Pydantic",
            "langchain": "LangChain",
            "openai": "OpenAI API",
            "groq": "Groq API",
            "chromadb": "ChromaDB",
            "faiss-cpu": "FAISS",
            "transformers": "Hugging Face Transformers",
            "tailwindcss": "Tailwind CSS",
            "typescript": "TypeScript",
        }
        found = {known[name.lower()] for name in dependencies if name.lower() in known}
        found.update(
            known[name.lower()]
            for name in imports
            if name.lower() in known
        )
        found.update(languages)
        return sorted(found)

    @staticmethod
    def _recent_commits(root: Path) -> tuple[list[dict[str, Any]], bool]:
        try:
            repository = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            repository_root = Path(repository.stdout.strip()).resolve(strict=True)
        except subprocess.CalledProcessError:
            return [], False
        except subprocess.TimeoutExpired as error:
            raise WorkspaceAnalysisError(
                "Git repository validation exceeded its time limit"
            ) from error
        except (OSError, RuntimeError):
            return [], False
        if repository_root != root:
            return [], False

        try:
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "log",
                    "--all",
                    f"-n{_MAX_GIT_COMMITS}",
                    "--format=%H%x00%s",
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
        except subprocess.CalledProcessError:
            return [], False
        except subprocess.TimeoutExpired as error:
            raise WorkspaceAnalysisError("Git history analysis exceeded its time limit") from error
        except OSError:
            return [], False
        commits: list[dict[str, Any]] = []
        for line in result.stdout.splitlines():
            fields = line.split("\0", maxsplit=1)
            if len(fields) != 2:
                continue
            commit_hash, subject = fields
            try:
                paths = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(root),
                        "diff-tree",
                        "--root",
                        "--no-commit-id",
                        "--name-only",
                        "-r",
                        "-z",
                        commit_hash,
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                )
            except subprocess.TimeoutExpired as error:
                raise WorkspaceAnalysisError(
                    "Git change analysis exceeded its time limit"
                ) from error
            except (subprocess.CalledProcessError, OSError):
                changed_files = []
            else:
                changed_files = [
                    path.replace("\\", "/")
                    for path in paths.stdout.split("\0")
                    if path and not _is_sensitive_path(path)
                ][:40]
            try:
                numstat = subprocess.run(
                    [
                        "git",
                        "-C",
                        str(root),
                        "show",
                        "--format=",
                        "--numstat",
                        "--no-ext-diff",
                        "--no-textconv",
                        commit_hash,
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                )
            except subprocess.TimeoutExpired as error:
                raise WorkspaceAnalysisError(
                    "Git diff-stat analysis exceeded its time limit"
                ) from error
            except (subprocess.CalledProcessError, OSError):
                diff_stats = {
                    "files_changed": 0,
                    "insertions": 0,
                    "deletions": 0,
                }
            else:
                stat_paths: set[str] = set()
                insertions = 0
                deletions = 0
                for stat_line in numstat.stdout.splitlines():
                    fields = stat_line.split("\t", maxsplit=2)
                    if len(fields) != 3 or _is_sensitive_path(fields[2]):
                        continue
                    stat_paths.add(fields[2].replace("\\", "/"))
                    if fields[0].isdigit() and fields[1].isdigit():
                        insertions += int(fields[0])
                        deletions += int(fields[1])
                diff_stats = {
                    "files_changed": len(stat_paths),
                    "insertions": insertions,
                    "deletions": deletions,
                }
            commits.append(
                {
                    "commit_hash": commit_hash,
                    "subject": _redact_commit(subject.strip()),
                    "changed_files": changed_files,
                    "diff_stats": diff_stats,
                }
            )
        return commits, True

    @staticmethod
    def _language_name(suffix: str) -> str:
        return _SOURCE_SUFFIXES.get(suffix, suffix.lstrip(".").upper() or "Other")

    @staticmethod
    def _summary(
        project_name: str,
        technologies: list[str],
        language_counts: dict[str, int],
    ) -> str:
        language_names = ", ".join(sorted(language_counts)) or "no recognized source files"
        technology_names = ", ".join(technologies) or "not detected"
        return (
            f"{project_name} contains {language_names}. "
            f"Detected frameworks and libraries: {technology_names}."
        )


def _normalise_requirement(value: Any) -> str:
    requirement = str(value).split(";", maxsplit=1)[0].strip()
    match = re.match(r"[A-Za-z0-9_.-]+", requirement)
    return match.group(0) if match else ""


def _read_small_manifest(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        if path.stat().st_size > _MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _redact_commit(subject: str) -> str:
    redacted = _SECRET_PATTERN.sub(r"\1\2[REDACTED]", subject)
    return _TOKEN_PATTERN.sub("[REDACTED]", redacted)[:300]


def _is_sensitive_path(path: str) -> bool:
    normalized = PurePosixPath(path.replace("\\", "/"))
    segments = {part.lower() for part in normalized.parts}
    name = normalized.name.lower()
    return (
        name in _SENSITIVE_NAMES
        or name.startswith(".env")
        or normalized.suffix.lower() in _SENSITIVE_SUFFIXES
        or any(part in {".aws", ".ssh", ".secrets", "secrets"} for part in segments)
        or any(marker in name for marker in ("credential", "secret", "token"))
    )
