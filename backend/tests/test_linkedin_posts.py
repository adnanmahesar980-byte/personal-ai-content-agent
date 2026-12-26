from datetime import date

import httpx
import pytest

from app.api.dependencies import get_database, get_linkedin_post_service
from app.api.errors import APIException
from app.database import SQLiteDatabase
from app.database.repositories.linkedin_posts import LinkedInPostRepository
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository
from app.main import create_app
from app.services.ai_post_generator import AIPostGenerator
from app.services.linkedin_post_service import LinkedInPostService
from app.services.markdown_post_store import MarkdownPostStore
from fastapi.testclient import TestClient


class StubAIPostGenerator:
    def __init__(self):
        self.calls = []

    def generate(
        self,
        analysis,
        category,
        user_context="",
        output_language="english",
        focus_change=None,
    ):
        self.calls.append(
            (
                self.evidence_for(
                    analysis,
                    user_context,
                    output_language,
                    focus_change,
                ),
                category,
                user_context,
                output_language,
                focus_change,
            )
        )
        return {
            "title": f"Evidence-backed {category} post",
            "content": "A verified technical milestone. #SoftwareEngineering",
        }

    @staticmethod
    def evidence_for(
        analysis,
        user_context="",
        output_language="english",
        focus_change=None,
    ):
        return AIPostGenerator.evidence_for(
            analysis,
            user_context,
            output_language,
            focus_change,
        )


def build_client(tmp_path):
    database = SQLiteDatabase(tmp_path / "test.sqlite3")
    database.migrate()
    markdown_store = MarkdownPostStore(tmp_path / "markdown")
    generator = StubAIPostGenerator()
    application = create_app(serve_frontend=False)
    application.dependency_overrides[get_database] = lambda: database
    application.dependency_overrides[get_linkedin_post_service] = lambda: LinkedInPostService(
        LinkedInPostRepository(database),
        WorkspaceAnalysisRepository(database),
        markdown_store,
        generator,
    )
    client = TestClient(application)
    workspace = tmp_path / "sample-project"
    workspace.mkdir()
    (workspace / "requirements.txt").write_text(
        "fastapi==1.0\npydantic==2.0\n",
        encoding="utf-8",
    )
    (workspace / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n"
        "@app.get('/health')\ndef health(): return {'status': 'ok'}\n",
        encoding="utf-8",
    )
    analyzed = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(workspace)},
    )
    assert analyzed.status_code == 200
    return client, generator, markdown_store


def test_manual_linkedin_post_edit_markdown_status_and_delete(tmp_path):
    client, _generator, markdown_store = build_client(tmp_path)
    created = client.post(
        "/api/linkedin-posts",
        json={
            "title": "A development update",
            "category": "progress",
            "content": "A locally saved post I will publish myself.",
        },
    )

    assert created.status_code == 201
    post = created.json()
    assert post["status"] == "draft"
    assert post["project_name"] == "sample-project"
    assert post["can_regenerate"] is False
    markdown_files = list(markdown_store.posts_directory.rglob("*.md"))
    assert len(markdown_files) == 1
    assert markdown_files[0].parent.name == "LinkedIn post"
    assert markdown_files[0].parent.parent.parent == markdown_store.posts_directory
    assert markdown_files[0].parent.parent.name == "sample-project"
    report_date = markdown_files[0].stem.split("_")[1]
    assert date.fromisoformat(report_date).isoformat() == report_date

    edited = client.patch(
        f"/api/linkedin-posts/{post['id']}",
        json={
            "title": "An edited update",
            "content": "Updated post text for LinkedIn.",
        },
    )
    assert edited.status_code == 200
    assert edited.json()["content"] == "Updated post text for LinkedIn."

    markdown = client.get(post["markdown_url"])
    assert markdown.status_code == 200
    assert "# An edited update" in markdown.text
    assert "Updated post text for LinkedIn." in markdown.text

    saved = client.put(
        f"/api/linkedin-posts/{post['id']}/status",
        json={"status": "saved_for_later"},
    )
    assert saved.status_code == 200

    posted = client.put(
        f"/api/linkedin-posts/{post['id']}/status",
        json={"status": "posted"},
    )
    assert posted.status_code == 200
    assert posted.json()["posted_at"]

    immutable = client.patch(
        f"/api/linkedin-posts/{post['id']}",
        json={"content": "Trying to change a post already marked posted."},
    )
    assert immutable.status_code == 409

    deleted = client.delete(f"/api/linkedin-posts/{post['id']}")
    assert deleted.status_code == 204
    assert client.get(post["markdown_url"]).status_code == 404


def test_ai_generation_requires_meaningful_commit_and_per_request_consent(
    tmp_path,
    monkeypatch,
):
    client, generator, _markdown_store = build_client(tmp_path)
    commit = {
        "commit_hash": "a" * 40,
        "subject": "feat: implement retrieval fallback",
        "changed_files": ["backend/app/retrieval.py"],
    }
    other_commit = {
        "commit_hash": "c" * 40,
        "subject": "Add rate limiting",
        "changed_files": ["backend/app/api.py"],
    }
    baseline_commit = {
        "commit_hash": "b" * 40,
        "subject": "feat: add initial retrieval",
        "changed_files": ["backend/app/retrieval.py"],
    }
    changes = [baseline_commit]
    monkeypatch.setattr(
        "app.services.workspace_analyzer.WorkspaceAnalyzer._recent_commits",
        staticmethod(lambda root: (changes, True)),
    )
    baseline = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(tmp_path / "sample-project")},
    )
    assert baseline.status_code == 200
    assert baseline.json()["pending_meaningful_changes"] == []
    old_commit_attempt = client.post(
        "/api/linkedin-posts/generate",
        json={
            "category": "feature",
            "project_id": baseline.json()["project_id"],
            "focus_commit_hash": baseline_commit["commit_hash"],
            "ai_consent": True,
        },
    )
    assert old_commit_attempt.status_code == 422
    assert generator.calls == []
    changes.insert(0, commit)
    changes.insert(0, other_commit)
    analyzed = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(tmp_path / "sample-project")},
    )
    assert analyzed.status_code == 200
    assert {
        change["commit_hash"]
        for change in analyzed.json()["pending_meaningful_changes"]
    } == {commit["commit_hash"], other_commit["commit_hash"]}

    consent_required = client.post(
        "/api/linkedin-posts/generate",
        json={
            "category": "feature",
            "project_id": analyzed.json()["project_id"],
            "focus_commit_hash": commit["commit_hash"],
            "ai_consent": False,
        },
    )
    assert consent_required.status_code == 403
    assert generator.calls == []

    unsupported_language = client.post(
        "/api/linkedin-posts/generate",
        json={
            "category": "feature",
            "output_language": "french",
            "project_id": analyzed.json()["project_id"],
            "focus_commit_hash": commit["commit_hash"],
            "ai_consent": True,
        },
    )
    assert unsupported_language.status_code == 422
    assert generator.calls == []

    generated = client.post(
        "/api/linkedin-posts/generate",
        json={
            "category": "feature",
            "output_language": "english",
            "project_id": analyzed.json()["project_id"],
            "focus_commit_hash": commit["commit_hash"],
            "ai_consent": True,
            "user_context": "I confirmed this milestone.",
        },
    )
    assert generated.status_code == 201
    post = generated.json()
    assert post["can_regenerate"] is True
    assert post["title"] == "Evidence-backed feature post"
    assert post["output_language"] == "english"
    assert post["focus_commit_hash"] == commit["commit_hash"]
    assert post["markdown_absolute_path"].endswith(
        post["markdown_path"].replace("/", "\\")
    )
    assert "workspace_path" not in generator.calls[0][0]
    assert generator.calls[0][2] == "I confirmed this milestone."
    assert generator.calls[0][3] == "english"
    assert generator.calls[0][4]["subject"] == commit["subject"]
    assert generator.calls[0][0]["recent_commits"] == [commit["subject"]]

    rescanned = client.post(
        "/api/workspaces/analyze",
        json={"workspace_path": str(tmp_path / "sample-project")},
    )
    assert rescanned.status_code == 200
    assert rescanned.json()["pending_meaningful_changes"] == [other_commit]

    duplicate = client.post(
        "/api/linkedin-posts/generate",
        json={
            "category": "feature",
            "project_id": rescanned.json()["project_id"],
            "focus_commit_hash": commit["commit_hash"],
            "ai_consent": True,
        },
    )
    assert duplicate.status_code == 409
    assert len(generator.calls) == 1

    regenerated = client.post(
        f"/api/linkedin-posts/{post['id']}/regenerate",
        json={
            "ai_consent": True,
            "output_language": "english",
            "focus_commit_hash": commit["commit_hash"],
        },
    )
    assert regenerated.status_code == 200
    assert generator.calls[1][3] == "english"
    assert "A verified technical milestone." in client.get(post["markdown_url"]).text


def test_manual_linkedin_post_rejects_blank_and_oversized_content(tmp_path):
    client, _generator, _markdown_store = build_client(tmp_path)
    blank = client.post(
        "/api/linkedin-posts",
        json={"title": "Blank", "category": "progress", "content": "   "},
    )
    oversized = client.post(
        "/api/linkedin-posts",
        json={
            "title": "Too large",
            "category": "progress",
            "content": "x" * 3001,
        },
    )

    assert blank.status_code == 422
    assert oversized.status_code == 422


def test_ai_generator_uses_selected_language_for_multilingual_context(monkeypatch):
    request_body = {}
    response_payload = {
        "choices": [
            {
                "message": {
                    "content": (
                        '{"title":"تکنیکی ترقی","content":"ایک مصدقہ پیش رفت۔",'
                        '"questions":[]}'
                    )
                }
            }
        ]
    }

    def fake_post(url, headers, json, timeout):
        request_body.update(json)
        return httpx.Response(
            200,
            json=response_payload,
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("app.services.ai_post_generator.httpx.post", fake_post)
    generator = AIPostGenerator(
        api_base_url="https://example.test/v1",
        api_key="test-key",
        model="test-model",
    )

    generated = generator.generate(
        {
            "project_name": "sample-project",
            "summary": "A verified project summary.",
            "technologies": [],
            "architecture": {},
            "recent_commits": [],
            "recent_changes": [],
            "milestones": [],
        },
        "progress",
        "یہ فیچر بنایا ہے",
        "urdu",
        {
            "commit_hash": "a" * 40,
            "subject": "Integrate retrieval fallback",
            "changed_files": ["backend/retrieval.py"],
        },
    )

    system_prompt = request_body["messages"][0]["content"]
    assert "natural Urdu using Urdu script" in system_prompt
    provider_evidence = request_body["messages"][1]["content"]
    assert "commit_hash" not in provider_evidence
    assert "Integrate retrieval fallback" in provider_evidence
    assert generated["title"] == "تکنیکی ترقی"


def test_ai_generator_rejects_wrong_script_for_selected_language(monkeypatch):
    response_payload = {
        "choices": [
            {
                "message": {
                    "content": (
                        '{"title":"Project progress","content":"A verified update.",'
                        '"questions":[]}'
                    )
                }
            }
        ]
    }
    monkeypatch.setattr(
        "app.services.ai_post_generator.httpx.post",
        lambda url, headers, json, timeout: httpx.Response(
            200,
            json=response_payload,
            request=httpx.Request("POST", url),
        ),
    )
    generator = AIPostGenerator(
        api_base_url="https://example.test/v1",
        api_key="test-key",
        model="test-model",
    )

    with pytest.raises(APIException) as error:
        generator.generate(
            {
                "project_name": "sample-project",
                "summary": "A verified project summary.",
                "technologies": [],
                "architecture": {},
                "recent_commits": [],
                "recent_changes": [],
                "milestones": [],
            },
            "progress",
            output_language="hindi",
            focus_change={
                "commit_hash": "b" * 40,
                "subject": "Implement retrieval fallback",
                "changed_files": ["backend/retrieval.py"],
            },
        )

    assert error.value.code == "ai_post_language_mismatch"


def test_markdown_store_reads_existing_undated_post_path(tmp_path):
    markdown_store = MarkdownPostStore(tmp_path / "markdown")
    legacy_file = markdown_store.posts_directory / "sample-project" / "post_001.md"
    legacy_file.parent.mkdir(parents=True)
    legacy_file.write_text("# Existing post\n", encoding="utf-8")

    post = {
        "id": 1,
        "project_name": "sample-project",
        "markdown_path": "markdown/sample-project/post_001.md",
    }

    assert markdown_store.read(post) == "# Existing post\n"
