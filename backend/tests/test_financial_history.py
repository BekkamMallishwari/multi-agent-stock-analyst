import pandas as pd

from services.financial_history import normalize_financial_history


def frames():
    return {
        "annual": {
            "income_statement": pd.DataFrame(
                {"2024": [1000, 200], "2025": [1200, 240]},
                index=["Total Revenue", "Operating Income"],
            ),
            "balance_sheet": pd.DataFrame(
                {"2024": [500], "2025": [600]}, index=["Total Assets"]
            ),
        },
        "quarterly": {
            "income_statement": pd.DataFrame(
                {"2025-03-31": [300], "2025-06-30": [350]}, index=["Operating Revenue"]
            ),
        },
    }


def test_preserves_multiple_annual_and_quarterly_periods_separately() -> None:
    result = normalize_financial_history(
        frames(), currency="USD", provider="Test provider", retrieved_at="2026-01-01T00:00:00Z"
    )

    assert [item["reporting_period"] for item in result["annual"]] == ["2024", "2025"]
    assert [item["reporting_period"] for item in result["quarterly"]] == ["2025-03-31", "2025-06-30"]
    assert all(item["period_type"] == "annual" for item in result["annual"])
    assert result["annual"][0]["metrics"]["revenue"] == 1000.0
    assert result["annual"][0]["source_labels"]["revenue"] == "Total Revenue"


def test_missing_fields_and_unavailable_shares_are_not_invented() -> None:
    result = normalize_financial_history(
        {"annual": {"income_statement": pd.DataFrame({"2025": [100]}, index=["Total Revenue"])}},
        currency="USD", provider="Test provider", retrieved_at="now",
    )

    record = result["annual"][0]
    assert "revenue" in record["metrics"]
    assert "shares_outstanding" not in record["metrics"]
    assert "cash" not in record["metrics"]


def test_provider_aliases_invalid_values_and_duplicate_periods_are_safe() -> None:
    duplicate_statement = pd.DataFrame(
        {"2025": [100, 100, "bad"]},
        index=["Total Revenue", "Revenue", "Total Assets"],
    )
    result = normalize_financial_history(
        {"annual": {"income_statement": duplicate_statement}},
        currency="USD", provider="Test provider", retrieved_at="now",
    )

    record = result["annual"][0]
    assert record["metrics"]["revenue"] == 100.0
    assert record["source_labels"]["revenue"] == "Total Revenue"
    assert "total_assets" not in record["metrics"]


def test_currency_mapping_does_not_mix_currency_periods() -> None:
    statement = pd.DataFrame({"2024": [100], "2025": [110]}, index=["Total Revenue"])
    result = normalize_financial_history(
        {"annual": {"income_statement": statement}},
        currency={"2024": "USD", "2025": "EUR"}, provider="Test provider", retrieved_at="now",
    )

    assert [(item["reporting_period"], item["currency"]) for item in result["annual"]] == [("2024", "USD"), ("2025", "EUR")]


def test_empty_and_missing_statement_sets_report_limitations() -> None:
    result = normalize_financial_history(
        {"annual": {"income_statement": pd.DataFrame()}, "quarterly": {}},
        currency=None, provider="Test provider", retrieved_at="now",
    )

    assert result["annual"] == []
    assert result["quarterly"] == []
    assert result["limitations"]


def test_extracts_all_growth_metrics_for_annual_and_quarterly_periods() -> None:
    statement = pd.DataFrame(
        {
            "2024": [1000, 100, 200, 2.0, 1.8],
            "2025": [1200, 120, 240, 2.4, 2.1],
        },
        index=["Total Revenue", "Net Income", "Operating Income", "Diluted EPS", "Basic EPS"],
    )
    quarterly = pd.DataFrame(
        {"2025-03-31": [300, 30, 60, 0.6, 0.5], "2025-06-30": [330, 33, 66, 0.66, 0.55]},
        index=statement.index,
    )
    result = normalize_financial_history(
        {"annual": {"income_statement": statement}, "quarterly": {"income_statement": quarterly}},
        currency="USD", provider="Test", retrieved_at="now",
    )

    for record in result["annual"] + result["quarterly"]:
        assert record["metrics"] == {
            "revenue": record["metrics"]["revenue"],
            "net_income": record["metrics"]["net_income"],
            "operating_income": record["metrics"]["operating_income"],
            "diluted_eps": record["metrics"]["diluted_eps"],
            "basic_eps": record["metrics"]["basic_eps"],
        }
        assert record["currency"] == "USD"


def test_invalid_values_are_omitted_and_conflicting_aliases_are_limited() -> None:
    frame = pd.DataFrame(
        {"2025": [float("nan"), 10, "bad", 1.25]},
        index=["Total Revenue", "Revenue", "Net Income", "Basic EPS"],
    )
    result = normalize_financial_history(
        {"annual": {"income_statement": frame}}, currency=None, provider="Test", retrieved_at="now"
    )
    record = result["annual"][0]
    assert record["metrics"] == {"revenue": 10.0, "basic_eps": 1.25}
    assert record["source_labels"]["revenue"] == "Revenue"
    assert "net_income" not in record["metrics"]
