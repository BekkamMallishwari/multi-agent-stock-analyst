import pytest

from agents.fundamental_agent import analyze
from schemas import FinancialHealthScore
from services.financial_health import calculate_financial_health
from services.export import report_markdown, report_pdf


def snap(income=None, balance=None, cash=None, **extra):
    return {"ticker": "TEST", "financial_data": {"income_statement": income or {}, "balance_sheet": balance or {}, "cash_flow": cash or {}, **extra}, "source_information": {"provider": "test", "retrieved_at": "2026-01-01", "source_urls": ["https://example.test"]}}


def test_financial_ratios_use_explicit_average_balances_and_propagate_period_evidence():
    result = analyze(snap(
        {"Total Revenue": 1_000, "Cost Of Revenue": 600, "Operating Income": 100, "Net Income": 50},
        {"Total Assets": 2_000, "Beginning Total Assets": 1_000, "Inventory": 300, "Beginning Inventory": 100, "Total Debt": 400, "Cash And Cash Equivalents": 100, "Stockholders Equity": 500},
        {"Operating Cash Flow": 200},
        income_statement_periods={"Total Revenue": "FY2025"},
    ))
    assert result["metrics"]["Asset turnover"] == 1000 / 1500
    assert result["metrics"]["Inventory turnover"] == 600 / 200
    assert result["metrics"]["Cash-to-debt ratio"] == .25
    assert result["metrics"]["Net debt"] == 300
    assert result["metrics"]["Cash-flow-to-debt ratio"] == .5
    assert result["reporting_periods"]["Total Revenue"] == "FY2025"
    assert result["findings"]
    assert result["calculation_details"]["Asset turnover"]["limitation"] == "average of beginning and ending balances"


def test_missing_average_balance_and_invalid_denominators_remain_unavailable():
    result = analyze(snap({"Total Revenue": 100, "Cost Of Revenue": 50, "Net Income": 10}, {"Total Assets": 200, "Inventory": 20, "Total Debt": 0, "Stockholders Equity": -10}, {"Operating Cash Flow": 10}))
    assert "Asset turnover" not in result["metrics"]
    assert "Inventory turnover" not in result["metrics"]
    assert "Cash-to-debt ratio" not in result["metrics"]
    assert "Cash-flow-to-debt ratio" not in result["metrics"]
    assert "Return on equity (ROE)" not in result["metrics"]


def test_current_score_covers_five_dimensions_and_normalizes_partial_weights():
    metrics = {"Gross profit margin": 40, "Current ratio": 2, "Debt-to-equity ratio": .5, "Cash-flow-to-debt ratio": .4, "Asset turnover": .8, "Operating cash flow": 100}
    result = calculate_financial_health({"metrics": metrics, "calculation_details": {}, "findings": []})
    assert set(result["dimension_weights"]) == {"Profitability", "Liquidity", "Leverage and solvency", "Operational efficiency", "Financial stability"}
    assert sum(result["dimension_weights"].values()) == 1
    assert result["availability"] == "available"
    assert 0 <= result["score"] <= 100
    leverage = next(d for d in result["dimensions"] if d["name"] == "Leverage and solvency")
    assert "Cash-flow-to-debt ratio" in [i["metric"] for i in leverage["components"][0]["inputs"]]
    assert leverage["components"][0]["contribution"] is not None


def test_missing_metrics_are_not_zero_and_insufficient_coverage_is_unavailable():
    result = calculate_financial_health({"metrics": {"Revenue": 100}, "calculation_details": {}})
    assert result["score"] is None
    assert result["availability"] == "unavailable"
    assert all(item["value"] is None for item in result["metric_inputs"] if item["metric"] != "Revenue")


def test_trends_cover_income_cash_flow_debt_liquidity_eps_and_correlation_groups():
    rows = []
    for period, value in (("2021", 10), ("2022", 20), ("2023", 30)):
        rows.append({"reporting_period": period, "metrics": {"revenue": value, "net_income": -value, "operating_income": value, "operating_cash_flow": value, "total_debt": 100 - value, "current_assets": value, "current_liabilities": 50, "diluted_eps": value / 10}})
    result = calculate_financial_health({}, {"annual": rows, "quarterly": []}, growth_analysis={"availability": "unavailable"}, risk_analysis=None)
    trend = result["trend_analysis"]
    names = {item["metric"] for item in trend["trends"]}
    assert {"Revenue", "Net income", "Operating income", "Operating cash flow", "Total debt", "Current assets", "Current liabilities", "Diluted EPS"} <= names
    assert next(x for x in trend["trends"] if x["metric"] == "Net income")["classification"] == "Deteriorating"
    assert trend["correlated_groups"]
    assert result["score"] is None


def test_trend_irregular_periods_and_insufficient_observations_are_explicit():
    result = calculate_financial_health({}, {"annual": [{"reporting_period": "2020", "metrics": {"revenue": 1}}, {"reporting_period": "2022", "metrics": {"revenue": 2}}], "quarterly": []})
    assert result["trend_analysis"]["availability"] == "unavailable"
    assert result["trend_analysis"]["missing_period_gaps"]


def test_contract_and_legacy_exports_are_safe():
    payload = calculate_financial_health({}, None)
    validated = FinancialHealthScore.model_validate(payload)
    assert validated.trend_analysis["availability"] == "unavailable"
    with pytest.raises(Exception):
        FinancialHealthScore.model_validate({"availability": "available", "score": "bad"})
    legacy = {"ticker": "TEST", "company_info": {}, "prices": [], "source_information": {}, "agent_statuses": {}}
    assert "legacy" in report_markdown(legacy).lower() or "unavailable" in report_markdown(legacy).lower()
    assert report_pdf(legacy).startswith(b"%PDF-1.4")
