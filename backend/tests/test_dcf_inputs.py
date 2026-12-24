from services.dcf_inputs import prepare_dcf_inputs


def period(period_type, date, currency="USD", **metrics):
    return {
        "period_type": period_type,
        "reporting_period": date,
        "currency": currency,
        "provider": "Test provider",
        "retrieved_at": "2026-01-01T00:00:00Z",
        "metrics": metrics,
        "limitations": [],
    }


def snapshot(annual, quarterly=None, prices=None, currency="USD"):
    return {
        "company_info": {"currency": currency},
        "prices": prices or [{"date": "2026-01-01", "close": 100.0}],
        "financial_history": {
            "provider": "Test provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "annual": annual,
            "quarterly": quarterly or [],
            "limitations": [],
        },
    }


def test_complete_inputs_and_formula_provenance() -> None:
    result = prepare_dcf_inputs(snapshot([period(
        "annual", "2025", revenue=1000, operating_income=200, net_income=100,
        depreciation_amortization=50, capital_expenditure=-60, operating_cash_flow=140,
        cash=300, total_debt=200, accounts_receivable=100, inventory=50,
        accounts_payable=80, tax_expense=25, pretax_income=125, shares_outstanding=10,
    )]))

    record = result["annual"][0]
    assert record["derived"]["effective_tax_rate"]["value"] == 0.2
    assert record["derived"]["net_working_capital"]["value"] == 70
    assert record["derived"]["historical_free_cash_flow"]["value"] == 80
    assert record["derived"]["historical_free_cash_flow"]["formula"] == "operating_cash_flow + capital_expenditure"
    assert record["derived"]["historical_free_cash_flow"]["evidence"]
    assert result["current_market_price"]["value"] == 100.0


def test_annual_and_quarterly_records_remain_separate() -> None:
    result = prepare_dcf_inputs(snapshot(
        [period("annual", "2024", revenue=100)],
        [period("quarterly", "2025-03-31", revenue=30)],
    ))

    assert len(result["annual"]) == 1
    assert len(result["quarterly"]) == 1
    assert result["annual"][0]["period_type"] == "annual"
    assert result["quarterly"][0]["period_type"] == "quarterly"
    assert result["working_capital_changes"]["annual"] == []


def test_tax_rate_zero_denominator_is_invalid_and_negative_values_are_retained() -> None:
    result = prepare_dcf_inputs(snapshot([period(
        "annual", "2025", tax_expense=-10, pretax_income=0,
        operating_cash_flow=-20, capital_expenditure=-5,
    )]))

    tax = result["annual"][0]["derived"]["effective_tax_rate"]
    fcf = result["annual"][0]["derived"]["historical_free_cash_flow"]
    assert tax["status"] == "invalid"
    assert fcf["status"] == "available"
    assert fcf["value"] == -25


def test_missing_working_capital_components_are_not_treated_as_zero() -> None:
    result = prepare_dcf_inputs(snapshot([period(
        "annual", "2025", accounts_receivable=100, inventory=20,
    )]))

    working_capital = result["annual"][0]["derived"]["net_working_capital"]
    assert working_capital["status"] == "partially_available"
    assert working_capital["value"] is None
    assert "accounts_payable" in " ".join(working_capital["limitations"])


def test_working_capital_changes_require_aligned_periods_and_matching_currency() -> None:
    result = prepare_dcf_inputs(snapshot([
        period("annual", "2024", "USD", accounts_receivable=100, inventory=20, accounts_payable=50),
        period("annual", "2025", "USD", accounts_receivable=130, inventory=30, accounts_payable=60),
    ]))
    change = result["working_capital_changes"]["annual"][0]
    assert change["status"] == "available"
    assert change["value"] == 30

    mismatch = prepare_dcf_inputs(snapshot([
        period("annual", "2024", "USD", accounts_receivable=100, inventory=20, accounts_payable=50),
        period("annual", "2025", "EUR", accounts_receivable=130, inventory=30, accounts_payable=60),
    ]))
    assert mismatch["working_capital_changes"]["annual"][0]["status"] == "invalid"


def test_missing_cash_shares_and_wacc_are_explicitly_unavailable() -> None:
    result = prepare_dcf_inputs(snapshot([period("annual", "2025", revenue=100)]))

    assert result["annual"][0]["inputs"]["cash"] is None
    assert result["annual"][0]["inputs"]["shares_outstanding"] is None
    assert result["wacc_inputs"]["status"] == "unavailable"
    assert result["wacc_inputs"]["limitations"]


def test_empty_legacy_snapshot_remains_safe() -> None:
    result = prepare_dcf_inputs({"financial_data": {}, "prices": [], "company_info": {}})

    assert result["annual"] == []
    assert result["quarterly"] == []
    assert result["current_market_price"] is None
    assert result["limitations"]
