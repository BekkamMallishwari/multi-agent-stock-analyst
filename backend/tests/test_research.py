from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pandas as pd

import main
from agents import risk_agent, supervisor, technical_agent
from services import stock_data
from services.stock_data import StockDataError


def _snapshot() -> dict:
    today = datetime.now(timezone.utc)
    prices = [
        {
            "date": (today - timedelta(days=59 - index)).isoformat(),
            "open": 100.0 + index,
            "high": 101.0 + index,
            "low": 99.0 + index,
            "close": 100.0 + index,
            "adj_close": 100.0 + index,
            "volume": 1000,
        }
        for index in range(60)
    ]
    return {
        "ticker": "TEST",
        "company_info": {"ticker": "TEST", "name": "Test Company"},
        "prices": prices,
        "financial_data": {
            "totalRevenue": 1000.0,
            "profitMargins": 0.1,
            "totalDebt": 100.0,
            "income_statement": {},
            "balance_sheet": {},
            "cash_flow": {},
        },
        "news": [
            {
                "title": "Test Company reports strong growth",
                "publisher": "Example Publisher",
                "url": "https://example.com/news",
                "published_at": today.isoformat(),
            }
        ],
        "source_information": {
            "provider": "Yahoo Finance via yfinance",
            "retrieved_at": today.isoformat(),
            "source_urls": ["https://finance.yahoo.com/quote/TEST"],
            "warnings": [],
        },
    }


def test_technical_agent_calculates_indicators_and_labels_interpretation() -> None:
    result = technical_agent.analyze(_snapshot())

    indicators = result["calculated_indicators"]
    assert indicators["sma_20"] == 149.5
    assert indicators["ema_12"] > indicators["ema_26"]
    assert indicators["rsi_14"] == 100.0
    assert "macd" in indicators
    assert indicators["annualized_volatility_pct"] > 0
    assert result["interpretation"].startswith("Rule-based interpretation:")
    assert "calculation" in " ".join(result["calculation_notes"]).lower()


def test_risk_agent_calculates_maximum_drawdown() -> None:
    snapshot = _snapshot()
    snapshot["prices"] = [
        {"date": "2026-01-01", "close": 100.0, "adj_close": 100.0},
        {"date": "2026-01-02", "close": 120.0, "adj_close": 120.0},
        {"date": "2026-01-03", "close": 90.0, "adj_close": 90.0},
        {"date": "2026-01-04", "close": 100.0, "adj_close": 100.0},
    ]

    result = risk_agent.analyze(snapshot, None, None, None)

    assert result["maximum_drawdown_pct"] == -25.0
    assert result["annualized_volatility_pct"] is not None
    assert any("Fewer than 60" in warning for warning in result["uncertainty"])


def test_agents_report_unavailable_data_without_crashing() -> None:
    snapshot = _snapshot()
    snapshot["prices"] = []
    snapshot["financial_data"] = {}
    snapshot["news"] = []

    technical = technical_agent.analyze(snapshot)
    risk = risk_agent.analyze(snapshot, None, technical, None)

    assert technical["availability"] == "unavailable"
    assert risk["availability"] == "partial"
    assert risk["maximum_drawdown_pct"] is None
    assert any("Insufficient price history" in item for item in risk["uncertainty"])


def test_supervisor_retries_failed_agent_and_collects_other_results(monkeypatch) -> None:
    attempts = 0

    def fail_agent(snapshot: dict) -> dict:
        nonlocal attempts
        attempts += 1
        raise RuntimeError("private provider details")

    monkeypatch.setattr(supervisor.fundamental_agent, "analyze", fail_agent)
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "Evidence summary.")

    result = supervisor.run_research(_snapshot())

    assert attempts == 2
    assert result["agent_statuses"]["fundamental"] == {
        "status": "failed",
        "attempts": 2,
    }
    assert result["agent_statuses"]["technical"]["status"] == "succeeded"
    assert result["results"]["fundamental"] is None
    assert "analysis failed" in result["consolidated_report"]
    assert result["ai_summary"] == "Evidence summary."


def test_research_api_returns_structured_results(monkeypatch) -> None:
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: _snapshot())
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "Evidence summary.")
    client = TestClient(main.app)

    response = client.post("/api/research", json={"ticker": "test"})

    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "TEST"
    assert body["company_info"]["name"] == "Test Company"
    assert body["fundamental_analysis"]["metrics"]["Revenue"] == 1000.0
    assert body["technical_analysis"]["calculated_indicators"]["rsi_14"] == 100.0
    assert body["news_and_sentiment"]["articles"][0]["url"] == "https://example.com/news"
    assert body["risk_analysis"]["maximum_drawdown_pct"] == 0.0
    assert body["agent_statuses"]["risk"]["attempts"] == 1
    assert body["source_information"]["provider"] == "Yahoo Finance via yfinance"
    assert body["ai_summary"] == "Evidence summary."


def test_research_api_reports_invalid_ticker(monkeypatch) -> None:
    def no_data(ticker: str) -> dict:
        raise StockDataError("No stock data was found for this ticker.", status_code=404)

    monkeypatch.setattr(main, "fetch_stock_data", no_data)
    client = TestClient(main.app)

    response = client.post("/api/research", json={"ticker": "NOTREAL"})

    assert response.status_code == 404
    assert response.json()["detail"] == "No stock data was found for this ticker."


def test_search_api_returns_ticker_matches(monkeypatch) -> None:
    monkeypatch.setattr(
        main,
        "search_tickers",
        lambda query: [
            {"ticker": "AAPL", "name": "Apple Inc.", "exchange": "NMS"}
        ],
    )
    client = TestClient(main.app)

    response = client.get("/api/search", params={"q": "Apple"})

    assert response.status_code == 200
    assert response.json() == [
        {"ticker": "AAPL", "name": "Apple Inc.", "exchange": "NMS"}
    ]


def test_stock_data_service_normalizes_provider_results(monkeypatch) -> None:
    class FakeTicker:
        news = [
            {
                "content": {
                    "title": "Company reports earnings",
                    "pubDate": "2026-12-20T12:00:00Z",
                    "canonicalUrl": {"url": "https://example.com/earnings"},
                    "provider": {"displayName": "Example News"},
                }
            }
        ]

        def get_info(self) -> dict:
            return {
                "longName": "Example Company",
                "marketCap": 1234,
                "trailingPE": 12.5,
            }

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame(
                {
                    "Open": [10.0],
                    "High": [12.0],
                    "Low": [9.0],
                    "Close": [11.0],
                    "Adj Close": [10.5],
                    "Volume": [100],
                },
                index=pd.to_datetime(["2026-12-22"]),
            )

        income_stmt = pd.DataFrame({"2026": [500.0]}, index=["Total Revenue"])
        balance_sheet = pd.DataFrame()
        cashflow = pd.DataFrame()

    monkeypatch.setattr(stock_data.yf, "Ticker", lambda symbol: FakeTicker())

    result = stock_data.fetch_stock_data("exmp")

    assert result["ticker"] == "EXMP"
    assert result["company_info"]["name"] == "Example Company"
    assert result["prices"][0]["close"] == 11.0
    assert result["financial_data"]["income_statement"]["Total Revenue"] == 500.0
    assert result["news"][0]["url"] == "https://example.com/earnings"
    assert result["source_information"]["retrieved_at"]


def test_stock_data_service_distinguishes_invalid_ticker(monkeypatch) -> None:
    class FakeTicker:
        news = []
        income_stmt = pd.DataFrame()
        balance_sheet = pd.DataFrame()
        cashflow = pd.DataFrame()

        def get_info(self) -> dict:
            return {}

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(stock_data.yf, "Ticker", lambda symbol: FakeTicker())

    try:
        stock_data.fetch_stock_data("NOTREAL")
    except StockDataError as error:
        assert error.status_code == 404
    else:
        raise AssertionError("Expected an invalid-ticker error.")
