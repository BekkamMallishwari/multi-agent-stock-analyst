"""Deterministic discounted-cash-flow valuation.

All forecast assumptions are explicit caller inputs. This service does not
source, infer, or invent financial assumptions.
"""

import math
from numbers import Real
from typing import Any


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _assumption_value(value: Any) -> float | None:
    if isinstance(value, dict):
        return _number(value.get("value"))
    return _number(value)


def _evidence(*items: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            result.extend(item.get("evidence", []))
    return result


def _invalid_result(errors: list[str], limitations: list[str], currency: str | None) -> dict[str, Any]:
    return {
        "status": "invalid" if errors else "unavailable",
        "currency": currency,
        "forecast": [],
        "calculations": {},
        "errors": errors,
        "limitations": limitations,
    }


def calculate_dcf_valuation(
    dcf_inputs: dict[str, Any],
    wacc_assumptions: dict[str, Any],
    forecast_assumptions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate deterministic DCF values from explicit validated inputs."""

    currency = dcf_inputs.get("currency")
    errors: list[str] = []
    limitations: list[str] = []
    currencies = {wacc_assumptions.get("currency")} if wacc_assumptions.get("currency") else set()
    for year_assumptions in forecast_assumptions:
        for raw in year_assumptions.values():
            if isinstance(raw, dict) and raw.get("currency"):
                currencies.add(raw["currency"])
    if currency and currencies and currencies != {currency}:
        errors.append("DCF inputs and forecast assumptions use inconsistent currencies.")
    calculations = wacc_assumptions.get("calculations", {})
    wacc = _assumption_value(calculations.get("wacc"))
    terminal_growth = _assumption_value(wacc_assumptions.get("assumptions", {}).get("terminal_growth_rate"))
    if wacc is None:
        errors.append("WACC is unavailable.")
    if terminal_growth is None:
        errors.append("Terminal growth rate is unavailable.")
    elif wacc is not None and terminal_growth >= wacc:
        errors.append("Terminal growth rate must be below WACC.")
    if wacc is not None and (wacc <= -1 or wacc >= 1):
        errors.append("WACC must be a finite decimal between -1 and 1.")

    annual = dcf_inputs.get("annual", [])
    if not annual:
        errors.append("No annual DCF input history is available.")
        return _invalid_result(errors, limitations, currency)
    latest = annual[-1]
    base = latest.get("inputs", {})
    base_revenue = _number(base.get("revenue"))
    if base_revenue is None:
        errors.append("Latest annual revenue is unavailable.")
    if not forecast_assumptions:
        errors.append("No explicit forecast assumptions were supplied.")
    if errors:
        return _invalid_result(errors, limitations, currency)

    expected_period = wacc_assumptions.get("assumptions", {}).get("forecast_period", {}).get("value")
    if expected_period is not None and len(forecast_assumptions) != int(expected_period):
        errors.append("Forecast assumption count does not match the explicit forecast period.")
        return _invalid_result(errors, limitations, currency)

    current_revenue = base_revenue
    forecast: list[dict[str, Any]] = []
    pv_forecast = 0.0
    for year, assumptions in enumerate(forecast_assumptions, 1):
        required = ("revenue_growth", "operating_margin", "tax_rate", "depreciation_amortization", "capital_expenditure", "change_in_working_capital")
        missing = [name for name in required if _assumption_value(assumptions.get(name)) is None]
        if missing:
            errors.extend([f"Forecast year {year} is missing {name}." for name in missing])
            continue
        growth = _assumption_value(assumptions["revenue_growth"])
        margin = _assumption_value(assumptions["operating_margin"])
        tax_rate = _assumption_value(assumptions["tax_rate"])
        da = _assumption_value(assumptions["depreciation_amortization"])
        capex = _assumption_value(assumptions["capital_expenditure"])
        change_nwc = _assumption_value(assumptions["change_in_working_capital"])
        if not 0 <= tax_rate <= 1:
            errors.append(f"Forecast year {year} tax rate must be between 0 and 1.")
            continue
        current_revenue *= 1 + growth
        operating_income = current_revenue * margin
        nopat = operating_income * (1 - tax_rate)
        unlevered_fcf = nopat + da - capex - change_nwc
        discount_factor = (1 + wacc) ** year
        present_value = unlevered_fcf / discount_factor
        pv_forecast += present_value
        forecast.append({
            "year": year,
            "currency": currency,
            "revenue": current_revenue,
            "operating_income": operating_income,
            "nopat": nopat,
            "depreciation_amortization": da,
            "capital_expenditure": capex,
            "change_in_working_capital": change_nwc,
            "unlevered_fcf": unlevered_fcf,
            "discount_factor": discount_factor,
            "present_value": present_value,
            "formula": "NOPAT + D&A − CapEx − change in NWC",
            "assumptions": assumptions,
            "evidence": _evidence(*assumptions.values()),
            "limitations": ["Negative forecast free cash flow is retained without adjustment."] if unlevered_fcf < 0 else [],
        })
    if errors:
        return _invalid_result(errors, limitations, currency)

    final_fcf = forecast[-1]["unlevered_fcf"]
    terminal_value = final_fcf * (1 + terminal_growth) / (wacc - terminal_growth)
    terminal_pv = terminal_value / ((1 + wacc) ** len(forecast))
    enterprise_value = pv_forecast + terminal_pv
    cash = _number(base.get("cash"))
    debt = _number(base.get("total_debt"))
    shares = _number(base.get("shares_outstanding"))
    missing_bridge = [name for name, value in (("cash", cash), ("total_debt", debt), ("shares_outstanding", shares)) if value is None]
    if missing_bridge:
        limitations.extend([f"{name} is unavailable; equity value per share cannot be completed." for name in missing_bridge])
        equity_value = None
        per_share = None
    else:
        equity_value = enterprise_value + cash - debt
        if shares <= 0:
            errors.append("Shares outstanding must be greater than zero.")
            per_share = None
        else:
            per_share = equity_value / shares
    return {
        "status": "invalid" if errors else "partially_available" if missing_bridge else "available",
        "currency": currency,
        "forecast": forecast,
        "calculations": {
            "present_value_of_forecast_cash_flows": {"value": pv_forecast, "formula": "sum of discounted annual unlevered FCF", "unit": "currency"},
            "terminal_value": {"value": terminal_value, "formula": "final forecast FCF × (1 + terminal growth) / (WACC − terminal growth)", "unit": "currency"},
            "present_value_of_terminal_value": {"value": terminal_pv, "formula": "terminal value / (1 + WACC)^forecast period", "unit": "currency"},
            "enterprise_value": {"value": enterprise_value, "formula": "PV forecast cash flows + PV terminal value", "unit": "currency"},
            "equity_value": {"value": equity_value, "formula": "enterprise value + cash − total debt", "unit": "currency"},
            "intrinsic_value_per_share": {"value": per_share, "formula": "equity value / shares outstanding", "unit": "currency per share"},
        },
        "inputs": {"base_period": latest.get("reporting_period"), "base_revenue": base_revenue, "cash": cash, "total_debt": debt, "shares_outstanding": shares, "wacc": wacc, "terminal_growth_rate": terminal_growth},
        "limitations": limitations,
        "errors": errors,
    }
