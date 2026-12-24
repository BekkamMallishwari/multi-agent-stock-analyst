import pytest

from services.dcf_valuation import calculate_dcf_valuation


def assumption(value, unit="decimal"):
    return {"value": value, "unit": unit, "source": "explicit test input", "evidence": [{"source_id": "test-assumption"}]}


def inputs(cash=100, debt=50, shares=10):
    return {"currency": "USD", "annual": [{"reporting_period": "2025", "inputs": {"revenue": 1000, "cash": cash, "total_debt": debt, "shares_outstanding": shares}}]}


def wacc(growth=0.02):
    return {"assumptions": {"terminal_growth_rate": assumption(growth)}, "calculations": {"wacc": {"value": 0.10}}}


def forecast():
    return [{
        "revenue_growth": assumption(0.05), "operating_margin": assumption(0.20), "tax_rate": assumption(0.25),
        "depreciation_amortization": assumption(20, "currency"), "capital_expenditure": assumption(30, "currency"),
        "change_in_working_capital": assumption(10, "currency"),
    }]


def test_forecast_discounting_terminal_value_and_equity_bridge() -> None:
    result = calculate_dcf_valuation(inputs(), wacc(), forecast())

    year = result["forecast"][0]
    assert year["revenue"] == 1050
    assert year["nopat"] == 157.5
    assert year["unlevered_fcf"] == 137.5
    assert year["present_value"] == pytest.approx(125.0)
    assert result["calculations"]["terminal_value"]["value"] == pytest.approx(1753.125)
    assert result["calculations"]["enterprise_value"]["value"] == pytest.approx(1718.75)
    assert result["calculations"]["equity_value"]["value"] == pytest.approx(1768.75)
    assert result["calculations"]["intrinsic_value_per_share"]["value"] == pytest.approx(176.875)
    assert year["evidence"]
    assert year["formula"] == "NOPAT + D&A − CapEx − change in NWC"


def test_missing_forecast_inputs_are_unavailable_without_substitution() -> None:
    incomplete = forecast()[0].copy()
    del incomplete["change_in_working_capital"]
    result = calculate_dcf_valuation(inputs(), wacc(), [incomplete])
    assert result["status"] == "invalid"
    assert result["forecast"] == []
    assert any("change_in_working_capital" in item for item in result["errors"])


def test_negative_fcf_is_retained() -> None:
    assumptions = forecast()[0]
    assumptions["capital_expenditure"] = assumption(300, "currency")
    result = calculate_dcf_valuation(inputs(), wacc(), [assumptions])
    assert result["forecast"][0]["unlevered_fcf"] < 0
    assert result["forecast"][0]["limitations"]


def test_terminal_growth_validation_and_missing_wacc() -> None:
    assert calculate_dcf_valuation(inputs(), wacc(0.10), forecast())["status"] == "invalid"
    missing = calculate_dcf_valuation(inputs(), {"assumptions": {}, "calculations": {}}, forecast())
    assert missing["status"] == "invalid"
    assert missing["forecast"] == []


def test_missing_cash_debt_or_shares_is_partial_not_fabricated() -> None:
    result = calculate_dcf_valuation(inputs(cash=None, debt=None, shares=None), wacc(), forecast())
    assert result["status"] == "partially_available"
    assert result["calculations"]["enterprise_value"]["value"] is not None
    assert result["calculations"]["equity_value"]["value"] is None
    assert result["calculations"]["intrinsic_value_per_share"]["value"] is None
    assert result["limitations"]


def test_zero_shares_are_invalid_and_currency_is_preserved() -> None:
    result = calculate_dcf_valuation(inputs(shares=0), wacc(), forecast())
    assert result["status"] == "invalid"
    assert result["currency"] == "USD"
    assert any("Shares outstanding" in item for item in result["errors"])
