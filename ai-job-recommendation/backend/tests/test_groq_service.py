import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import settings
from app.main import app
from app.services import groq_service

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_local_database(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "")
    monkeypatch.setattr(settings, "ANON_KEY", "")
    monkeypatch.setattr(settings, "SERVICE_KEY", "")


def test_ask_ai_uses_groq_sdk_pattern(monkeypatch):
    mock_groq_client = MagicMock()
    mock_groq_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Hello! How can I help with your job search?", executed_tools=[]))]
    )
    monkeypatch.setattr(groq_service, "client", mock_groq_client)
    monkeypatch.setattr(groq_service, "MODEL", "openai/gpt-oss-120b")

    reply = groq_service.ask_ai("Hi there!", use_web_search=True)

    assert reply == "Hello! How can I help with your job search?"
    mock_groq_client.chat.completions.create.assert_called_once()
    call_kwargs = mock_groq_client.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "openai/gpt-oss-120b"
    assert call_kwargs["temperature"] == 0.5
    assert call_kwargs["tools"] == [{"type": "browser_search"}]
    assert call_kwargs["messages"][0]["role"] == "system"
    assert call_kwargs["messages"][1] == {"role": "user", "content": "Hi there!"}


def test_ask_ai_raises_when_api_key_missing(monkeypatch):
    monkeypatch.setattr(groq_service, "client", None)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(groq_service.GroqServiceError, match="GROQ_API_KEY"):
        groq_service.ask_ai("Hello")


def test_validate_discovered_job_enforces_full_time_and_valid_urls():
    # Valid full-time job passes
    valid = groq_service.validate_discovered_job(
        {
            "title": "Python Backend Engineer",
            "company": "Acme Tech",
            "location": "Chennai, India",
            "description": "Build FastAPI services with Python and PostgreSQL.",
            "skills": ["Python", "FastAPI"],
            "job_type": "Full-time",
            "application_url": "https://careers.acmetech.in/jobs/python-engineer",
            "source": "https://careers.acmetech.in",
        }
    )
    assert valid is not None
    assert valid["employment_type"] == "FULL_TIME"
    assert valid["job_type"] == "Full-time"

    # Rejects missing employment type
    assert (
        groq_service.validate_discovered_job(
            {
                "title": "Python Engineer",
                "company": "Acme Tech",
                "application_url": "https://careers.acmetech.in/jobs/1",
            }
        )
        is None
    )
    # Rejects internship / part-time / contract / apprentice / graduate trainee
    for bad_type in ("Internship", "Part-time", "Freelance", "Contract", "Apprenticeship", "Graduate Trainee"):
        assert (
            groq_service.validate_discovered_job(
                {
                    "title": f"Python {bad_type}",
                    "company": "Acme Tech",
                    "job_type": bad_type,
                    "application_url": "https://careers.acmetech.in/jobs/2",
                }
            )
            is None
        )


    # Rejects invalid / private / placeholder URLs
    for bad_url in ("", "not-a-url", "http://127.0.0.1/job", "https://example.com/job", "javascript:alert(1)"):
        assert (
            groq_service.validate_discovered_job(
                {
                    "title": "Python Engineer",
                    "company": "Acme Tech",
                    "job_type": "Full-time",
                    "application_url": bad_url,
                }
            )
            is None
        )


def test_ai_chat_endpoint_requires_auth():
    res = client.post("/api/ai/chat", json={"message": "Hello"})
    assert res.status_code == 401


def test_ai_chat_endpoint_returns_reply_and_handles_errors(monkeypatch):
    login_res = client.post("/api/auth/demo-login", json={"role": "student"})
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['token']}"}

    empty_res = client.post("/api/ai/chat", json={"message": "   "}, headers=headers)
    assert empty_res.status_code == 422

    monkeypatch.setattr(
        "app.api.routes.ask_ai_with_sources",
        lambda msg, use_web_search=False: {"reply": f"Advice for: {msg}", "sources": []},
    )
    ok_res = client.post("/api/ai/chat", json={"message": "  Review my Python skills  "}, headers=headers)
    assert ok_res.status_code == 200
    assert ok_res.json() == {"reply": "Advice for: Review my Python skills", "sources": []}

    def raise_runtime(_msg, use_web_search=False):
        raise groq_service.GroqServiceError("GROQ_API_KEY is not configured", status_code=503)

    monkeypatch.setattr("app.api.routes.ask_ai_with_sources", raise_runtime)
    err_503 = client.post("/api/ai/chat", json={"message": "Hi"}, headers=headers)
    assert err_503.status_code == 503


