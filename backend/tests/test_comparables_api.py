from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

import main
from database import Base, ResearchReport
from services.export import export_payload, report_markdown, report_pdf


def snapshot(ticker: str) -> dict:
    return {
        "ticker": ticker,
        "company_info": {"ticker": ticker, "name": f"{ticker} Co", "currency": "USD", "sector": "Technology", "industry": "Software"},
        "prices": [{"date": "2025-12-31", "close": 100.0}],
        "financial_data": {
            "trailingPE": 20.0, "forwardPE": 18.0, "enterpriseToEbitda": 12.0,
            "priceToSalesTrailing12Months": 4.0, "priceToBook": 8.0,
            "totalRevenue": 500.0, "netIncomeToCommon": 100.0, "totalDebt": 20.0,
        },
        "financial_history": {
            "provider": "fixture", "retrieved_at": "2026-01-01T00:00:00Z", "limitations": [],
            "annual": [{
                "reporting_period": "2025-12-31", "period_type": "annual", "currency": "USD",
                "provider": "fixture", "retrieved_at": "2026-01-01T00:00:00Z",
                "metrics": {"operating_income": 120.0, "cash": 50.0, "total_debt": 20.0, "shares_outstanding": 100.0, "equity": 400.0, "revenue": 500.0, "net_income": 100.0, "ebitda": 150.0},
                "limitations": [],
            }], "quarterly": [],
        },
        "news": [],
        "source_information": {"provider": "fixture", "retrieved_at": "2026-01-01T00:00:00Z", "source_urls": ["https://example.test/fixture"], "warnings": []},
    }


def research_state():
    return {
        "results": {
            "fundamental": {"availability": "available", "metrics": {}, "missing_information": [], "observations": [], "note": "fixture"},
            "technical": {"availability": "unavailable", "calculated_indicators": {}, "interpretation": "fixture", "calculation_notes": []},
            "news": {"availability": "unavailable", "articles": [], "method": "fixture", "note": "fixture"},
            "risk": {"availability": "unavailable", "annualized_volatility_pct": None, "maximum_drawdown_pct": None, "risk_factors": [], "uncertainty": [], "conflicting_findings": []},
        },
        "agent_statuses": {name: {"status": "succeeded", "attempts": 1} for name in ("fundamental", "technical", "news", "risk")},
        "consolidated_report": "fixture report", "ai_summary": None, "report_status": "deterministic_fallback",
    }


def test_research_api_comparable_valuation_is_optional_and_typed(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'comparables-api.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: snapshot(ticker))
    monkeypatch.setattr(main, "run_research", lambda value: research_state())
    main.app.dependency_overrides[main.get_db] = override_db
    try:
        client = TestClient(main.app)
        omitted = client.post("/api/research", json={"ticker": "TEST"})
        assert omitted.status_code == 200
        assert omitted.json()["comparable_valuation"] is None

        response = client.post("/api/research", json={"ticker": "TEST", "comparable_peer_tickers": [" peer1 ", "PEER2"]})
        assert response.status_code == 200
        body = response.json()
        comparable = body["comparable_valuation"]
        assert comparable["status"] == "partial"
        assert [peer["company"]["ticker"] for peer in comparable["peers"]] == ["PEER1", "PEER2"]
        assert comparable["implied_valuations"]
        assert comparable["statistics"][0]["currency"] == "USD"
        with factory() as session:
            report = session.scalar(select(ResearchReport).order_by(ResearchReport.id.desc()))
            assert report.comparable_json["status"] == "partial"
            payload = export_payload(report)
            markdown = report_markdown(payload)
            pdf = report_pdf(payload)
            assert "## Comparable company valuation" in markdown
            assert "Relative valuation indications" in markdown
            assert pdf.startswith(b"%PDF-1.4")
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_comparable_api_rejects_duplicate_and_malformed_peers(monkeypatch):
    client = TestClient(main.app)
    duplicate = client.post("/api/research", json={"ticker": "TEST", "comparable_peer_tickers": ["MSFT", "msft"]})
    malformed = client.post("/api/research", json={"ticker": "TEST", "comparable_peer_tickers": ["BAD;DROP"]})
    assert duplicate.status_code == 422
    assert malformed.status_code == 422


def test_comparable_failures_partial_results_and_user_ownership(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'comparables-owner.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    def failing_fetcher(ticker):
        if ticker == "BAD":
            from services.stock_data import StockDataError
            raise StockDataError("provider failure", status_code=502)
        return snapshot(ticker)

    monkeypatch.setattr(main, "fetch_stock_data", failing_fetcher)
    monkeypatch.setattr(main, "run_research", lambda value: research_state())
    main.app.dependency_overrides[main.get_db] = override_db
    try:
        client = TestClient(main.app)
        first = client.post("/api/auth/register", json={"name": "One", "email": "one@e2e.test", "password": "password one"})
        second = client.post("/api/auth/register", json={"name": "Two", "email": "two@e2e.test", "password": "password two"})
        token_one = client.post("/api/auth/login", json={"email": "one@e2e.test", "password": "password one"}).json()["access_token"]
        token_two = client.post("/api/auth/login", json={"email": "two@e2e.test", "password": "password two"}).json()["access_token"]
        response = client.post(
            "/api/research",
            json={"ticker": "TEST", "comparable_peer_tickers": ["GOOD", "BAD"]},
            headers={"Authorization": f"Bearer {token_one}"},
        )
        assert response.status_code == 200
        comparable = response.json()["comparable_valuation"]
        assert comparable["status"] == "partial"
        assert comparable["retrieval_failures"][0]["ticker"] == "BAD"
        report_id = client.get("/api/research/history", headers={"Authorization": f"Bearer {token_one}"}).json()["items"][0]["id"]
        detail = client.get(f"/api/research/history/{report_id}", headers={"Authorization": f"Bearer {token_one}"})
        assert detail.status_code == 200
        assert detail.json()["comparable_valuation"]["retrieval_failures"][0]["ticker"] == "BAD"
        assert client.get(f"/api/research/history/{report_id}", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
        assert client.get(f"/api/research/history/{report_id}/export/markdown", headers={"Authorization": f"Bearer {token_two}"}).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_anonymous_research_and_legacy_report_without_comparables(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'comparables-legacy.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with factory() as session:
            yield session

    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: snapshot(ticker))
    monkeypatch.setattr(main, "run_research", lambda value: research_state())
    main.app.dependency_overrides[main.get_db] = override_db
    try:
        client = TestClient(main.app)
        response = client.post("/api/research", json={"ticker": "TEST"})
        assert response.status_code == 200
        assert response.json()["comparable_valuation"] is None
        report_id = 1
        # The normal legacy path is represented by a report whose nullable
        # comparable column remains NULL; export must still succeed.
        from database import ResearchReport
        with factory() as session:
            report = session.get(ResearchReport, report_id)
            assert report.comparable_json is None
            assert "Unavailable; no comparable valuation" in report_markdown(export_payload(report))
            assert report_pdf(export_payload(report)).startswith(b"%PDF-1.4")
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
