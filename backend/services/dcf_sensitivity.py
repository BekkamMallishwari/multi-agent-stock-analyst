"""Explicit WACC/terminal-growth sensitivity analysis for DCF results."""

from typing import Any

from services.dcf_valuation import calculate_dcf_valuation


def calculate_sensitivity(
    dcf_inputs: dict[str, Any],
    wacc_assumptions: dict[str, Any],
    forecast_assumptions: list[dict[str, Any]],
    wacc_values: list[float],
    terminal_growth_values: list[float],
) -> dict[str, Any]:
    """Calculate only caller-supplied sensitivity combinations."""

    base_wacc = wacc_assumptions.get("calculations", {}).get("wacc", {}).get("value")
    base_growth = wacc_assumptions.get("assumptions", {}).get("terminal_growth_rate", {}).get("value")
    base_growth = base_growth.get("value") if isinstance(base_growth, dict) else base_growth
    rows = []
    for wacc in wacc_values:
        row = []
        for growth in terminal_growth_values:
            if not isinstance(wacc, (int, float)) or not -1 < wacc < 1 or not isinstance(growth, (int, float)) or growth >= wacc:
                row.append({"status": "unavailable", "wacc": wacc, "terminal_growth_rate": growth, "errors": ["Invalid WACC or terminal growth combination."], "currency": dcf_inputs.get("currency")})
                continue
            modified = {**wacc_assumptions, "calculations": {**wacc_assumptions.get("calculations", {}), "wacc": {"value": wacc}}, "assumptions": {**wacc_assumptions.get("assumptions", {}), "terminal_growth_rate": {"value": growth}}}
            result = calculate_dcf_valuation(dcf_inputs, modified, forecast_assumptions)
            calculations = result.get("calculations", {})
            row.append({"status": result.get("status"), "wacc": wacc, "terminal_growth_rate": growth, "currency": result.get("currency"), "enterprise_value": calculations.get("enterprise_value", {}).get("value"), "equity_value": calculations.get("equity_value", {}).get("value"), "intrinsic_value_per_share": calculations.get("intrinsic_value_per_share", {}).get("value"), "errors": result.get("errors", []), "limitations": result.get("limitations", [])})
        rows.append(row)
    return {"status": "available", "base_case": {"wacc": base_wacc, "terminal_growth_rate": base_growth}, "wacc_values": wacc_values, "terminal_growth_values": terminal_growth_values, "matrix": rows, "currency": dcf_inputs.get("currency")}
