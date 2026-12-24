from fastapi.testclient import TestClient

import main


def _snapshot():
    return {"ticker": "TEST", "company_info": {"ticker": "TEST", "name": "Test"}, "prices": [], "financial_data": {}, "source_information": {"provider": "test", "retrieved_at": "2026-01-01", "source_urls": [], "warnings": []}}


def _state():
    return {"results": {"fundamental": {"availability": "partial", "metrics": {"Revenue": 100}, "missing_information": [], "observations": [], "note": "test"}, "technical": None, "news": None, "risk": {"availability": "available", "annualized_volatility_pct": 1, "maximum_drawdown_pct": -2, "risk_factors": [], "uncertainty": [], "conflicting_findings": []}}, "agent_statuses": {"fundamental": {"status": "succeeded", "attempts": 1}}, "consolidated_report": "test", "ai_summary": None, "report_status": "deterministic_fallback"}


def test_research_returns_financial_health_and_preserves_other_sections(monkeypatch):
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: _snapshot())
    monkeypatch.setattr(main, "run_research", lambda snapshot: _state())
    monkeypatch.setattr(main, "analyze_growth", lambda history: {"availability": "available", "observations": [], "calculations": [], "trends": [], "consistency": [], "volatility": [], "streaks": [], "acceleration": [], "divergence": [], "seasonality": [], "profitability_transitions": [], "limitations": []})
    monkeypatch.setattr(main, "save_research", lambda *args, **kwargs: None)
    monkeypatch.setattr(main, "calculate_financial_health", lambda *args: {"availability": "partial", "score": 50, "coverage_pct": 60, "minimum_coverage_pct": 50, "minimum_dimensions": 3, "dimension_weights": {}, "dimensions": [], "metric_inputs": [], "trend_analysis": {}, "reasons": [], "limitations": [], "methodology": "test"})
    response = TestClient(main.app).post("/api/research", json={"ticker": "TEST"})
    assert response.status_code == 200
    body = response.json()
    assert body["financial_health"]["score"] == 50
    assert body["growth_analysis"]["availability"] == "available"
    assert body["risk_analysis"]["availability"] == "available"


def test_financial_health_failure_isolated_for_anonymous_and_authenticated_research(monkeypatch):
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: _snapshot())
    monkeypatch.setattr(main, "run_research", lambda snapshot: _state())
    monkeypatch.setattr(main, "analyze_growth", lambda history: {"availability": "unavailable", "observations": [], "calculations": [], "trends": [], "consistency": [], "volatility": [], "streaks": [], "acceleration": [], "divergence": [], "seasonality": [], "profitability_transitions": [], "limitations": []})
    monkeypatch.setattr(main, "save_research", lambda *args, **kwargs: None)
    monkeypatch.setattr(main, "calculate_financial_health", lambda *args: (_ for _ in ()).throw(RuntimeError("test failure")))
    client = TestClient(main.app)
    anonymous = client.post("/api/research", json={"ticker": "TEST"})
    assert anonymous.status_code == 200
    assert anonymous.json()["financial_health"]["availability"] == "unavailable"
    assert anonymous.json()["fundamental_analysis"]["metrics"]["Revenue"] == 100
    email = "health-isolation@example.com"
    client.post("/api/auth/register", json={"name": "Health", "email": email, "password": "password123"})
    token = client.post("/api/auth/login", json={"email": email, "password": "password123"}).json()["access_token"]
    authenticated = client.post("/api/research", json={"ticker": "TEST"}, headers={"Authorization": f"Bearer {token}"})
    assert authenticated.status_code == 200
    assert authenticated.json()["financial_health"]["score"] is None
