from agents.fundamental_agent import analyze


def snapshot(financial_data: dict) -> dict:
    return {
        "ticker": "TEST",
        "financial_data": financial_data,
        "source_information": {
            "provider": "Yahoo Finance via yfinance",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "source_urls": ["https://finance.yahoo.com/quote/TEST"],
        },
    }


def test_calculates_profitability_liquidity_leverage_and_cash_flow_ratios() -> None:
    result = analyze(snapshot({
        "totalRevenue": 1_000.0,
        "income_statement": {
            "Total Revenue": 1_000.0,
            "Gross Profit": 400.0,
            "Operating Income": 200.0,
            "Net Income": 100.0,
            "Interest Expense": -20.0,
        },
        "balance_sheet": {
            "Stockholders Equity": 500.0,
            "Total Assets": 2_000.0,
            "Current Assets": 600.0,
            "Current Liabilities": 300.0,
            "Inventory": 100.0,
            "Total Debt": 250.0,
        },
        "cash_flow": {
            "Operating Cash Flow": 150.0,
            "Capital Expenditure": -50.0,
        },
        "income_statement_periods": {"Net Income": "2025"},
    }))

    metrics = result["metrics"]
    assert metrics["Gross profit margin"] == 40.0
    assert metrics["Operating profit margin"] == 20.0
    assert metrics["Net profit margin"] == 10.0
    assert metrics["Return on equity (ROE)"] == 20.0
    assert metrics["Return on assets (ROA)"] == 5.0
    assert metrics["Current ratio"] == 2.0
    assert metrics["Quick ratio"] == 5 / 3
    assert metrics["Debt-to-equity ratio"] == 0.5
    assert metrics["Interest coverage ratio"] == 10.0
    assert metrics["Operating cash flow"] == 150.0
    assert metrics["Free cash flow"] == 100.0
    assert result["calculation_details"]["Net profit margin"]["unit"] == "%"


def test_zero_denominators_are_unavailable_not_zero() -> None:
    result = analyze(snapshot({
        "income_statement": {"Gross Profit": 10.0, "Net Income": 0.0},
        "balance_sheet": {"Stockholders Equity": 0.0, "Current Assets": 10.0, "Current Liabilities": 0.0},
        "cash_flow": {},
    }))

    assert "Gross profit margin" not in result["metrics"]
    assert "Return on equity (ROE)" not in result["metrics"]
    assert "Current ratio" not in result["metrics"]
    assert "Gross profit margin" in result["missing_information"]


def test_negative_financial_values_are_retained_when_mathematically_valid() -> None:
    result = analyze(snapshot({
        "income_statement": {"Total Revenue": 100.0, "Net Income": -10.0},
        "balance_sheet": {"Total Assets": 200.0, "Stockholders Equity": 50.0},
        "cash_flow": {},
    }))

    assert result["metrics"]["Net profit margin"] == -10.0
    assert result["metrics"]["Return on assets (ROA)"] == -5.0


def test_invalid_statement_values_are_not_used_and_periods_are_preserved() -> None:
    result = analyze(snapshot({
        "income_statement": {"Total Revenue": "not-a-number", "Net Income": float("nan")},
        "income_statement_periods": {"Total Revenue": "FY2025"},
        "balance_sheet": {},
        "cash_flow": {},
    }))

    assert "Net profit margin" not in result["metrics"]
    assert "Revenue" in result["missing_information"]
    assert result["reporting_periods"]["Total Revenue"] == "FY2025"


def test_findings_include_evidence_and_legacy_fields_remain_available() -> None:
    result = analyze(snapshot({"totalRevenue": 100.0, "income_statement": {}, "balance_sheet": {}, "cash_flow": {}}))

    assert result["metrics"]["Revenue"] == 100.0
    assert result["availability"] == "partial"
    assert result["findings"]
    revenue = next(item for item in result["findings"] if item["claim"] == "Revenue")
    assert revenue["evidence"][0]["url"] == "https://finance.yahoo.com/quote/TEST"
