from types import SimpleNamespace

from fastapi.testclient import TestClient

import main
from services import gemini_service

client = TestClient(main.app)


def test_health_check() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_react_frontend() -> None:
    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_test_gemini_returns_response(monkeypatch) -> None:
    monkeypatch.setattr(main, "generate_response", lambda prompt: f"Reply to: {prompt}")

    response = client.post(
        "/api/test-gemini",
        json={"prompt": "Say hello."},
    )

    assert response.status_code == 200
    assert response.json() == {"response": "Reply to: Say hello."}


def test_test_gemini_rejects_invalid_prompt() -> None:
    response = client.post("/api/test-gemini", json={"prompt": "   "})

    assert response.status_code == 422


def test_research_rejects_invalid_ticker_format() -> None:
    response = client.post("/api/research", json={"ticker": "AAPL;DROP"})

    assert response.status_code == 422


def test_search_rejects_blank_query() -> None:
    response = client.get("/api/search", params={"q": "   "})

    assert response.status_code == 422


def test_test_gemini_reports_missing_api_key(monkeypatch) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    response = client.post(
        "/api/test-gemini",
        json={"prompt": "Say hello."},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "GOOGLE_API_KEY is not configured for the backend."


def test_test_gemini_reports_provider_error(monkeypatch) -> None:
    def fail_request(prompt: str) -> str:
        raise gemini_service.GeminiAPIError("provider details should not be exposed")

    monkeypatch.setattr(main, "generate_response", fail_request)

    response = client.post(
        "/api/test-gemini",
        json={"prompt": "Say hello."},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Gemini could not process the request. Please try again later."
    )


def test_gemini_service_uses_environment_configuration(monkeypatch) -> None:
    client_options = {}

    class FakeChatGoogleGenerativeAI:
        def __init__(self, *, model: str, api_key: str) -> None:
            client_options.update(model=model, api_key=api_key)

        def invoke(self, prompt: str) -> SimpleNamespace:
            client_options["prompt"] = prompt
            return SimpleNamespace(text="Gemini response")

    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(
        gemini_service,
        "ChatGoogleGenerativeAI",
        FakeChatGoogleGenerativeAI,
    )

    response = gemini_service.generate_response("Test prompt")

    assert response == "Gemini response"
    assert client_options == {
        "model": "test-model",
        "api_key": "test-key",
        "prompt": "Test prompt",
    }
