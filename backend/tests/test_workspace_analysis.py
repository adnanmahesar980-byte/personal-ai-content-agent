from fastapi.testclient import TestClient

from app.api.dependencies import get_database, get_workspace_service
from app.database import SQLiteDatabase
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository
from app.main import create_app
from app.services.workspace_analyzer import WorkspaceAnalyzer
from app.services.workspace_service import WorkspaceService


def build_client(tmp_path):
    database = SQLiteDatabase(tmp_path / "test.sqlite3")
    database.migrate()
    application = create_app(serve_frontend=False)
    application.dependency_overrides[get_database] = lambda: database
    application.dependency_overrides[get_workspace_service] = lambda: WorkspaceService(
        WorkspaceAnalysisRepository(database),
        WorkspaceAnalyzer(),
        tmp_path / "reports",
    )
    return TestClient(application)


def test_workspace_analysis_detects_stack_routes_and_activates_project(tmp_path):
    client = build_client(tmp_path)
    workspace = tmp_path / "linked-in-agent"
    (workspace / "backend").mkdir(parents=True)
    (workspace / "frontend" / "src").mkdir(parents=True)
    (workspace / "requirements.txt").write_text(
        "fastapi==0.115.12\npydantic==2.11.4\n",
        encoding="utf-8",
    )
    (workspace / "frontend" / "package.json").write_text(
        '{"dependencies":{"react":"^19.0.0","typescript":"^5.0.0"}}',
        encoding="utf-8",
    )
    (workspace / "backend" / "api.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n"
        "@app.post('/api/posts')\ndef create_post(): return None\n",
        encoding="utf-8",
    )
    (workspace / "frontend" / "src" / "Dashboard.tsx").write_text(
        "export function Dashboard() { return null; }\n",
        encoding="utf-8",
    )

    analyzed = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )

    assert analyzed.status_code == 200
    result = analyzed.json()
    assert result["project_name"] == "linked-in-agent"
    assert result["is_active"] is True
    assert "backend/api.py" in result["analysis"]["source_files"]
    assert "FastAPI" in result["analysis"]["technologies"]
    assert "React" in result["analysis"]["technologies"]
    assert "TypeScript" in result["analysis"]["technologies"]
    assert "POST /api/posts" in result["analysis"]["architecture"]["api_routes"]
    assert any(
        "Dashboard" in component
        for component in result["analysis"]["architecture"]["frontend_components"]
    )

    active = client.get("/api/workspaces/active")
    assert active.status_code == 200
    assert active.json()["project_id"] == result["project_id"]


def test_workspace_analysis_skips_sensitive_files_and_source_bodies(tmp_path):
    client = build_client(tmp_path)
    workspace = tmp_path / "safe-project"
    workspace.mkdir()
    (workspace / ".env").write_text("API_KEY=never-return-this", encoding="utf-8")
    (workspace / "credentials.json").write_text(
        '{"password":"never-return-this"}',
        encoding="utf-8",
    )
    (workspace / "app.py").write_text(
        "PRIVATE_TOKEN = 'never-return-this'\n"
        "def example(): return 'private source body'\n",
        encoding="utf-8",
    )

    response = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )

    assert response.status_code == 200
    assert "never-return-this" not in response.text
    assert "private source body" not in response.text
    assert "workspace_path" in response.json()


def test_workspace_analysis_requires_absolute_existing_directory(tmp_path):
    client = build_client(tmp_path)

    relative = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": "relative-project"},
    )
    missing = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(tmp_path / "missing")},
    )

    assert relative.status_code == 422
    assert missing.status_code == 422


def test_analysis_offers_only_new_meaningful_git_commits(tmp_path, monkeypatch):
    client = build_client(tmp_path)
    workspace = tmp_path / "progress-project"
    workspace.mkdir()
    (workspace / "app.py").write_text("app = True\n", encoding="utf-8")
    baseline_commit = {
        "commit_hash": "a" * 40,
        "subject": "feat: add initial feature",
        "changed_files": ["app.py"],
    }
    meaningful_commit = {
        "commit_hash": "b" * 40,
        "subject": "Integrate retrieval fallback",
        "changed_files": ["app.py"],
    }
    routine_commit = {
        "commit_hash": "c" * 40,
        "subject": "Update formatting",
        "changed_files": ["app.py"],
    }
    commits = [baseline_commit]
    monkeypatch.setattr(
        "app.services.workspace_analyzer.WorkspaceAnalyzer._recent_commits",
        staticmethod(lambda root: (commits, True)),
    )

    first_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert first_scan.status_code == 200
    assert first_scan.json()["pending_meaningful_changes"] == []

    commits.insert(0, meaningful_commit)
    second_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert second_scan.status_code == 200
    assert second_scan.json()["pending_meaningful_changes"] == [meaningful_commit]

    unchanged_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert unchanged_scan.status_code == 200
    assert unchanged_scan.json()["pending_meaningful_changes"] == [meaningful_commit]

    commits.insert(0, routine_commit)
    routine_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert routine_scan.status_code == 200
    assert routine_scan.json()["pending_meaningful_changes"] == [meaningful_commit]


def test_analysis_uses_diff_stats_for_short_commit_subjects(tmp_path, monkeypatch):
    client = build_client(tmp_path)
    workspace = tmp_path / "short-subject-project"
    workspace.mkdir()
    (workspace / "app.py").write_text("app = True\n", encoding="utf-8")
    baseline_commit = {
        "commit_hash": "1" * 40,
        "subject": "feat: establish baseline",
        "changed_files": ["app.py"],
    }
    substantial_short_commit = {
        "commit_hash": "2" * 40,
        "subject": "update",
        "changed_files": ["backend/api.py"],
        "diff_stats": {"files_changed": 1, "insertions": 8, "deletions": 4},
    }
    small_routine_commit = {
        "commit_hash": "3" * 40,
        "subject": "update",
        "changed_files": ["backend/api.py"],
        "diff_stats": {"files_changed": 1, "insertions": 2, "deletions": 1},
    }
    commits = [baseline_commit]
    monkeypatch.setattr(
        "app.services.workspace_analyzer.WorkspaceAnalyzer._recent_commits",
        staticmethod(lambda root: (commits, True)),
    )
    first_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert first_scan.status_code == 200
    commits[:] = [
        substantial_short_commit,
        small_routine_commit,
        baseline_commit,
    ]

    next_scan = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )

    assert next_scan.status_code == 200
    assert next_scan.json()["pending_meaningful_changes"] == [
        substantial_short_commit
    ]


def test_project_report_covers_readme_architecture_and_saves_per_project_markdown(
    tmp_path,
):
    client = build_client(tmp_path)
    workspace = tmp_path / "report-project"
    (workspace / "backend" / "tests").mkdir(parents=True)
    (workspace / "frontend" / "src").mkdir(parents=True)
    (workspace / "README.md").write_text(
        "# Report Project\n\nA local reporting dashboard.\n\n"
        "## Features\n- Review project progress.\n\n"
        "## Setup\nRun `python scripts\\run_dev.py`.\n\n"
        "## Tests\nRun `python -m pytest`.\n",
        encoding="utf-8",
    )
    (workspace / "backend" / "api.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n"
        "@app.get('/api/report')\ndef report(): return {}\n",
        encoding="utf-8",
    )
    (workspace / "backend" / "tests" / "test_api.py").write_text(
        "def test_report(): pass\n",
        encoding="utf-8",
    )
    (workspace / "frontend" / "src" / "App.tsx").write_text(
        "export function App() { return null; }\n",
        encoding="utf-8",
    )
    analyzed = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert analyzed.status_code == 200

    report = client.post("/api/workspaces/report")

    assert report.status_code == 200
    sections = {section["title"]: section["content"] for section in report.json()["sections"]}
    assert "A local reporting dashboard." in sections["Project purpose"]
    assert "Review project progress." in sections["Features and scope"]
    assert "frontend/src/App.tsx" in sections["Frontend"]
    assert "GET /api/report" in sections["Backend and API"]
    assert "Run `python -m pytest`." in sections["Tests and verification"]
    project_id = analyzed.json()["project_id"]
    report_filename = f"report-project_{project_id}_report.md"
    assert (tmp_path / "reports" / report_filename).is_file()
    downloaded = client.get(report.json()["markdown_url"])
    assert downloaded.status_code == 200
    assert downloaded.headers["content-disposition"].endswith(
        f'filename="{report_filename}"'
    )
    assert "# Project Report: report-project" in downloaded.text

    second_workspace = tmp_path / "report project"
    second_workspace.mkdir()
    (second_workspace / "README.md").write_text(
        "# Another project\n\nA separate sample project.\n",
        encoding="utf-8",
    )
    second_analyzed = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(second_workspace)},
    )
    assert second_analyzed.status_code == 200
    second_report = client.post("/api/workspaces/report")
    assert second_report.status_code == 200
    second_project_id = second_analyzed.json()["project_id"]
    second_report_filename = f"report-project_{second_project_id}_report.md"
    assert second_project_id != project_id
    assert second_report_filename != report_filename
    assert (tmp_path / "reports" / second_report_filename).is_file()
    assert (tmp_path / "reports" / report_filename).is_file()

    activated = client.put(f"/api/workspaces/{project_id}/activate")
    assert activated.status_code == 200
    first_download = client.get(report.json()["markdown_url"])
    assert first_download.headers["content-disposition"].endswith(
        f'filename="{report_filename}"'
    )
    assert "# Project Report: report-project" in first_download.text
