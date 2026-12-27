from fastapi.testclient import TestClient

from repolens.main import app
from repolens.settings import get_settings


def test_health_reports_providers_without_leaking_keys(make_settings):
    app.dependency_overrides[get_settings] = lambda: make_settings(GROQ_API_KEY="fake-groq-key")
    try:
        response = TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.clear()

    providers = {p["name"]: p for p in response.json()["providers"]}
    assert response.status_code == 200
    assert providers["groq"]["usable"] is True
    assert providers["nvidia"]["reason"] == "NVIDIA_API_KEY is not set in .env"
    assert (providers["ollama"]["reason"], providers["ollama"]["enabled"]) == ("disabled in config.yaml", False)
    assert "fake-groq-key" not in response.text
