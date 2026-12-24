import math
from datetime import date

from services.growth_analysis import analyze_growth

def records(values, frequency="annual", currency="USD", unit="currency"):
    out = []
    for i, value in enumerate(values):
        year = 2020 + i
        out.append({"reporting_period": str(year), "reporting_date": f"{year}-12-31", "fiscal_year": year, "metrics": {"revenue": value, "net_income": value}, "currency": currency, "units": {"revenue": unit, "net_income": unit}})
    return {frequency: out}

def test_insufficient_and_invalid_are_explicit():
    result = analyze_growth(records([1, None]))
    assert result["availability"] == "available"
    assert any(item["status"] == "unavailable" for item in result["calculations"])
    assert result["volatility"][0]["status"] == "unavailable"

def test_volatility_streak_and_acceleration():
    result = analyze_growth(records([100, 110, 130, 160]))
    assert result["volatility"][0]["status"] == "available"
    assert result["streaks"][0]["type"] == "growth"
    assert result["acceleration"][0]["signal"] == "accelerating"

def test_currency_unit_incompatibility():
    history = records([100, 110]); history["annual"][1]["currency"] = "EUR"
    assert any("incompatible" in x["reason"] for x in analyze_growth(history)["calculations"] if x.get("reason"))

def test_profitability_transition_and_divergence():
    history = records([100, 90, 80]); history["annual"][1]["metrics"]["net_income"] = -2; history["annual"][2]["metrics"]["net_income"] = -1
    result = analyze_growth(history)
    assert any(x.get("transition") == "profit_to_loss" for x in result["calculations"])
    assert result["divergence"][0]["status"] == "available"

def test_quarterly_missing_period_blocks_qoq_and_seasonality_threshold():
    history = {"quarterly": [{"reporting_period": "2023-Q1", "fiscal_year": 2023, "fiscal_quarter": 1, "metrics": {"revenue": 10}, "currency": "USD"}, {"reporting_period": "2023-Q3", "fiscal_year": 2023, "fiscal_quarter": 3, "metrics": {"revenue": 12}, "currency": "USD"}]}
    result = analyze_growth(history)
    assert not any(x.get("kind") == "qoq" for x in result["calculations"])
    assert result["seasonality"][0]["status"] == "unavailable"

def test_duplicate_period_is_reported():
    history = records([1, 2]); history["annual"][1]["fiscal_year"] = 2020
    assert any("Duplicate annual" in item for item in analyze_growth(history)["limitations"])


def test_annual_yoy_quarterly_qoq_and_same_quarter_yoy_are_numeric():
    history = {
        "annual": [
            {"reporting_period": "2023", "reporting_date": "2023-12-31", "fiscal_year": 2023, "metrics": {"revenue": 100}, "currency": "USD"},
            {"reporting_period": "2024", "reporting_date": "2024-12-31", "fiscal_year": 2024, "metrics": {"revenue": 125}, "currency": "USD"},
        ],
        "quarterly": [
            {"reporting_period": "2024-Q1", "fiscal_year": 2024, "fiscal_quarter": 1, "metrics": {"revenue": 100}, "currency": "USD"},
            {"reporting_period": "2024-Q2", "fiscal_year": 2024, "fiscal_quarter": 2, "metrics": {"revenue": 110}, "currency": "USD"},
            {"reporting_period": "2025-Q2", "fiscal_year": 2025, "fiscal_quarter": 2, "metrics": {"revenue": 132}, "currency": "USD"},
        ],
    }
    result = analyze_growth(history)
    values = {(x["kind"], x["current_period"]): x["value"] for x in result["calculations"] if x.get("status") == "available" and x.get("kind") in {"yoy", "qoq"}}
    assert values[("yoy", "2024")] == 25.0
    assert math.isclose(values[("qoq", "2024-Q2")], 10.0)
    assert math.isclose(values[("yoy", "2025-Q2")], 20.0)


def test_cagr_uses_elapsed_reporting_dates_and_gaps_break_quality_metrics():
    result = analyze_growth({"annual": [
        {"reporting_period": "2020", "reporting_date": "2020-01-01", "fiscal_year": 2020, "metrics": {"revenue": 100}, "currency": "USD"},
        {"reporting_period": "2022", "reporting_date": "2022-07-01", "fiscal_year": 2022, "metrics": {"revenue": 121}, "currency": "USD"},
    ]})
    cagr = next(x for x in result["calculations"] if x.get("kind") == "cagr" and x.get("metric") == "revenue")
    assert cagr["status"] == "available"
    elapsed_years = (date(2022, 7, 1) - date(2020, 1, 1)).days / 365.2425
    assert cagr["years"] == elapsed_years
    assert math.isclose(cagr["value"], ((121 / 100) ** (1 / cagr["years"]) - 1) * 100)
    assert result["consistency"][0]["status"] == "unavailable"


def test_profitability_transitions_are_in_final_response_for_annual_and_quarterly():
    result = analyze_growth({"annual": [
        {"reporting_period": "2023", "fiscal_year": 2023, "metrics": {"net_income": 10}, "currency": "USD"},
        {"reporting_period": "2024", "fiscal_year": 2024, "metrics": {"net_income": -2}, "currency": "USD"},
    ], "quarterly": [
        {"reporting_period": "2024-Q1", "fiscal_year": 2024, "fiscal_quarter": 1, "metrics": {"operating_income": -1}, "currency": "USD"},
        {"reporting_period": "2024-Q2", "fiscal_year": 2024, "fiscal_quarter": 2, "metrics": {"operating_income": 2}, "currency": "USD"},
    ]})
    assert {x["classification"] for x in result["profitability_transitions"]} == {"profit_to_loss", "loss_to_profit"}
