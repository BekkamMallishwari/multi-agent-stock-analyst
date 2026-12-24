from services.financial_health import calculate_financial_health

def history(values, periods=("2022", "2023", "2024")):
    return {"annual": [{"reporting_period": p, "period_type": "annual", "metrics": {"revenue": v, "net_income": v / 10, "total_debt": 100 - v, "operating_cash_flow": v / 5}} for p, v in zip(periods, values)], "quarterly": []}

def test_improving_and_deteriorating_trends_are_distinct_from_current_score():
    improving = calculate_financial_health({"metrics": {"Net profit margin": -10}, "calculation_details": {}}, history([10, 20, 30]))
    assert next(x for x in improving["trend_analysis"]["trends"] if x["metric"] == "Revenue")["classification"] == "Improving"
    assert improving["score"] is not None
    deteriorating = calculate_financial_health({"metrics": {}, "calculation_details": {}}, history([30, 20, 10]))
    assert next(x for x in deteriorating["trend_analysis"]["trends"] if x["metric"] == "Revenue")["classification"] == "Deteriorating"

def test_stable_missing_and_insufficient_history():
    result = calculate_financial_health({}, {"annual": [{"reporting_period": "2020", "metrics": {"revenue": 1}}, {"reporting_period": "2022", "metrics": {"revenue": 1}}, {"reporting_period": "2023", "metrics": {"revenue": 1}}], "quarterly": []})
    trend = result["trend_analysis"]
    assert next(x for x in trend["trends"] if x["metric"] == "Revenue")["classification"] == "Stable"
    assert trend["missing_period_gaps"]
    assert all(x["metric"] != "Net income" for x in trend["trends"])

def test_no_history_is_unavailable():
    result = calculate_financial_health({}, None)
    assert result["trend_analysis"]["availability"] == "unavailable"
