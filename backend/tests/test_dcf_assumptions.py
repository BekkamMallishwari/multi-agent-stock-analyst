from services.dcf_assumptions import prepare_dcf_assumptions


def item(value, unit, currency="USD"):
    return {"value": value, "unit": unit, "source": "user configuration", "retrieved_at": "2026-01-01T00:00:00Z", "currency": currency, "evidence": [{"source_id": "assumption:test"}]}


def complete():
    return {
        "risk_free_rate": item(0.04, "decimal"), "beta": item(1.1, "multiple"),
        "equity_risk_premium": item(0.05, "decimal"), "pre_tax_cost_of_debt": item(0.06, "decimal"),
        "tax_rate": item(0.25, "decimal"), "market_value_of_equity": item(900, "currency"),
        "market_value_of_debt": item(100, "currency"), "forecast_period": item(5, "years"),
        "terminal_growth_rate": item(0.02, "decimal"),
    }


def test_wacc_formulas_and_provenance() -> None:
    result = prepare_dcf_assumptions(complete(), currency="USD")

    assert result["status"] == "available"
    assert result["calculations"]["cost_of_equity"]["value"] == 0.095
    assert result["calculations"]["after_tax_cost_of_debt"]["value"] == 0.045
    assert result["calculations"]["equity_weight"]["value"] == 0.9
    assert result["calculations"]["debt_weight"]["value"] == 0.1
    assert abs(result["calculations"]["wacc"]["value"] - 0.09) < 1e-12
    assert result["assumptions"]["beta"]["source"] == "user configuration"
    assert result["assumptions"]["risk_free_rate"]["evidence"]


def test_missing_required_assumptions_are_unavailable_without_defaults() -> None:
    result = prepare_dcf_assumptions({"risk_free_rate": item(0.04, "decimal")})

    assert result["status"] == "unavailable"
    assert result["calculations"] == {}
    assert "beta" in result["errors"]
    assert result["assumptions"]["equity_risk_premium"]["value"] is None


def test_invalid_units_ranges_and_beta_are_rejected() -> None:
    inputs = complete()
    inputs["risk_free_rate"] = item(4, "percent")
    inputs["beta"] = item(-1, "multiple")

    result = prepare_dcf_assumptions(inputs, currency="USD")

    assert result["status"] == "invalid"
    assert "risk_free_rate" in result["errors"]
    assert "beta" in result["errors"]


def test_zero_total_capital_and_negative_market_values_are_rejected() -> None:
    zero = complete()
    zero["market_value_of_equity"] = item(0, "currency")
    zero["market_value_of_debt"] = item(0, "currency")
    assert prepare_dcf_assumptions(zero, currency="USD")["status"] == "invalid"

    negative = complete()
    negative["market_value_of_debt"] = item(-1, "currency")
    result = prepare_dcf_assumptions(negative, currency="USD")
    assert result["status"] == "invalid"
    assert "market_value_of_debt" in result["errors"]


def test_currency_mismatch_is_rejected() -> None:
    inputs = complete()
    inputs["market_value_of_debt"] = item(100, "currency", "EUR")
    result = prepare_dcf_assumptions(inputs, currency="USD")

    assert result["status"] == "invalid"
    assert "currency" in result["errors"]


def test_terminal_growth_must_be_below_wacc() -> None:
    inputs = complete()
    inputs["terminal_growth_rate"] = item(0.10, "decimal")
    result = prepare_dcf_assumptions(inputs, currency="USD")

    assert result["status"] == "invalid"
    assert "terminal_growth_rate" in result["errors"]


def test_nonfinite_and_missing_terminal_growth_are_deterministic() -> None:
    inputs = complete()
    inputs["tax_rate"] = item(float("nan"), "decimal")
    result = prepare_dcf_assumptions(inputs, currency="USD")
    assert result["status"] == "invalid"
    assert "tax_rate" in result["errors"]

    inputs = complete()
    del inputs["terminal_growth_rate"]
    result = prepare_dcf_assumptions(inputs, currency="USD")
    assert result["status"] == "partially_available"
    assert result["assumptions"]["terminal_growth_rate"]["value"] is None
