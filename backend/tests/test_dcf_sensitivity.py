from services.dcf_sensitivity import calculate_sensitivity
from tests.test_dcf_valuation import forecast, inputs, wacc


def test_sensitivity_matrix_marks_invalid_combinations_and_preserves_base_case() -> None:
    result = calculate_sensitivity(inputs(), wacc(), forecast(), [0.08, 0.10], [0.02, 0.10])

    assert result["base_case"] == {"wacc": 0.10, "terminal_growth_rate": 0.02}
    assert result["matrix"][0][0]["status"] in {"available", "partially_available"}
    assert result["matrix"][0][1]["status"] == "unavailable"
    assert result["matrix"][1][0]["enterprise_value"] is not None


def test_sensitivity_reuses_currency_and_handles_missing_equity_bridge() -> None:
    result = calculate_sensitivity(inputs(cash=None, debt=None, shares=None), wacc(), forecast(), [0.10], [0.02])

    cell = result["matrix"][0][0]
    assert cell["currency"] == "USD"
    assert cell["enterprise_value"] is not None
    assert cell["equity_value"] is None
    assert cell["intrinsic_value_per_share"] is None
