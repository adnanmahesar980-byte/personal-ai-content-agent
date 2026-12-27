from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["service"]


def test_frontend_is_served():
    response = client.get("/")

    assert response.status_code == 200
    assert "Personal AI Content Agent" in response.text


def test_frontend_assets_are_served():
    script = client.get("/js/app.js")
    api_module = client.get("/js/api.js")
    stylesheet = client.get("/css/styles.css")

    assert script.status_code == 200
    assert api_module.status_code == 200
    assert 'from "./api.js"' in script.text
    assert "/api/workspaces" in script.text
    assert "focus_commit_hash" in script.text
    assert "/api/linkedin-posts" in script.text
    page = client.get("/").text
    assert "LinkedIn drafts" in page
    assert "watches trusted workspaces for Git changes" in page
    assert "a second requires your approval and a reason" in page
    assert "automatic" in page.lower()
    assert "Write a Post Manually" in page
    assert "Project report" not in page
    assert "/api/workspaces/report" not in script.text
    assert "Generate Post" in script.text
    assert "ai_consent" in script.text
    assert "/api/tasks" not in script.text
    assert "Daily Planning" not in client.get("/").text
    assert stylesheet.status_code == 200
    assert ".workspace" in stylesheet.text


def test_openapi_documents_health_endpoint():
    response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/health" in paths
    assert "/api/workspaces/report" in paths
