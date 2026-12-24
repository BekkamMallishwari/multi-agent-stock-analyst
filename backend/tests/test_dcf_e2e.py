from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import main
from agents import supervisor
from database import Base, ResearchReport, ResearchTask


def fixture_snapshot() -> dict:
    return {
        "ticker": "TEST",
        "company_info": {"ticker": "TEST", "name": "Deterministic Company", "currency": "USD"},
        "prices": [{"date": "2026-01-01", "close": 100.0, "adj_close": 100.0}],
        "financial_data": {"income_statement": {}, "balance_sheet": {}, "cash_flow": {}},
        "financial_history": {
            "provider": "Deterministic fixture",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "limitations": [],
            "annual": [
                {"reporting_period": "2024", "period_type": "annual", "currency": "USD", "provider": "Deterministic fixture", "retrieved_at": "2026-01-01T00:00:00Z", "metrics": {"revenue": 900, "cash": 90, "total_debt": 40, "shares_outstanding": 10}, "limitations": []},
                {"reporting_period": "2025", "period_type": "annual", "currency": "USD", "provider": "Deterministic fixture", "retrieved_at": "2026-01-01T00:00:00Z", "metrics": {"revenue": 1000, "cash": 100, "total_debt": 50, "shares_outstanding": 10}, "limitations": []},
            ],
            "quarterly": [],
        },
        "news": [],
        "source_information": {"provider": "Deterministic fixture", "retrieved_at": "2026-01-01T00:00:00Z", "source_urls": ["https://example.com/fixture"], "warnings": []},
    }


def assumptions() -> dict:
    def item(value, unit):
        return {"value": value, "unit": unit, "source": "deterministic test input", "retrieved_at": "2026-01-01T00:00:00Z", "currency": "USD", "evidence": [{"source_id": "fixture-assumption"}]}
    return {
        "risk_free_rate": item(0.04, "decimal"), "beta": item(1.0, "multiple"), "equity_risk_premium": item(0.05, "decimal"),
        "pre_tax_cost_of_debt": item(0.06, "decimal"), "tax_rate": item(0.25, "decimal"),
        "market_value_of_equity": item(900, "currency"), "market_value_of_debt": item(100, "currency"),
        "forecast_period": item(2, "years"), "terminal_growth_rate": item(0.02, "decimal"),
    }


def forecasts() -> list[dict]:
    def item(value, unit):
        return {"value": value, "unit": unit, "source": "deterministic test input", "retrieved_at": "2026-01-01T00:00:00Z", "currency": "USD", "evidence": [{"source_id": "fixture-forecast"}]}
    return [{"revenue_growth": item(0.05, "decimal"), "operating_margin": item(0.2, "decimal"), "tax_rate": item(0.25, "decimal"), "depreciation_amortization": item(20, "currency"), "capital_expenditure": item(30, "currency"), "change_in_working_capital": item(10, "currency")}, {"revenue_growth": item(0.04, "decimal"), "operating_margin": item(0.2, "decimal"), "tax_rate": item(0.25, "decimal"), "depreciation_amortization": item(20, "currency"), "capital_expenditure": item(30, "currency"), "change_in_working_capital": item(10, "currency")}]


def client_for(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'dcf-e2e.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    main.app.dependency_overrides[main.get_db] = override_db
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: fixture_snapshot())
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "not valid grounded JSON")
    return TestClient(main.app), engine, factory


def test_authenticated_dcf_api_persistence_retrieval_exports_and_ownership(tmp_path, monkeypatch) -> None:
    client, engine, factory = client_for(tmp_path, monkeypatch)
    try:
        client.post("/api/auth/register", json={"name": "One", "email": "one@dcf.test", "password": "password one"})
        token_one = client.post("/api/auth/login", json={"email": "one@dcf.test", "password": "password one"}).json()["access_token"]
        client.post("/api/auth/register", json={"name": "Two", "email": "two@dcf.test", "password": "password two"})
        token_two = client.post("/api/auth/login", json={"email": "two@dcf.test", "password": "password two"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token_one}"}
        created = client.post("/api/research", json={"ticker": "TEST", "dcf_assumptions": assumptions(), "dcf_forecast": forecasts(), "dcf_sensitivity_wacc": [0.08, 0.10], "dcf_sensitivity_growth": [0.02, 0.10]}, headers=headers)
        assert created.status_code == 200
        body = created.json()
        assert body["dcf_valuation"]["status"] == "available"
        assert body["dcf_valuation"]["sensitivity"]["base_case"]["wacc"] == 0.0855
        assert body["dcf_valuation"]["sensitivity"]["matrix"][0][1]["status"] == "unavailable"

        with factory() as session:
            task = session.scalar(select(ResearchTask).where(ResearchTask.user_id.is_not(None)))
            report = session.scalar(select(ResearchReport).where(ResearchReport.research_task_id == task.id))
            assert report.dcf_json["calculations"]["enterprise_value"]["value"] is not None

        report_id = client.get("/api/research/history", headers=headers).json()["items"][0]["id"]
        retrieved = client.get(f"/api/research/history/{report_id}", headers=headers)
        assert retrieved.json()["dcf_valuation"]["calculations"]["intrinsic_value_per_share"]["value"] is not None
        markdown = client.get(f"/api/research/history/{report_id}/export/markdown", headers=headers)
        assert "## DCF valuation" in markdown.text
        assert "sensitivity" in markdown.text.lower()
        pdf = client.get(f"/api/research/history/{report_id}/export/pdf", headers=headers)
        assert pdf.content.startswith(b"%PDF-1.4")
        assert b"DCF valuation" in pdf.content
        assert client.get(f"/api/research/history/{report_id}", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.get(f"/api/research/history/{report_id}/export/pdf", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_dcf_optional_and_invalid_scenarios_do_not_block_research(tmp_path, monkeypatch) -> None:
    client, engine, factory = client_for(tmp_path, monkeypatch)
    try:
        ordinary = client.post("/api/research", json={"ticker": "TEST"})
        assert ordinary.status_code == 200
        assert ordinary.json()["dcf_valuation"] is None

        invalid = client.post("/api/research", json={"ticker": "TEST", "dcf_assumptions": {}, "dcf_forecast": forecasts()})
        assert invalid.status_code == 200
        assert invalid.json()["dcf_valuation"]["status"] == "invalid"

        missing_bridge = client.post("/api/research", json={"ticker": "TEST", "dcf_assumptions": assumptions(), "dcf_forecast": forecasts()})
        assert missing_bridge.status_code == 200
        assert missing_bridge.json()["dcf_valuation"]["status"] == "available"
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
