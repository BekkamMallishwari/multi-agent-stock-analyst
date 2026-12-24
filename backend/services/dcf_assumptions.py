"""Explicit DCF assumptions and WACC preparation.

This module does not source or invent market assumptions and does not perform
DCF valuation. Every assumption must be supplied by the caller with provenance.
"""

import math
from numbers import Real
from typing import Any


RATE_NAMES = {"risk_free_rate", "equity_risk_premium", "pre_tax_cost_of_debt", "tax_rate", "terminal_growth_rate"}
REQUIRED_WACC = {"risk_free_rate", "beta", "equity_risk_premium", "pre_tax_cost_of_debt", "tax_rate", "market_value_of_equity", "market_value_of_debt"}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _normalize(name: str, raw: Any, currency: str | None) -> tuple[dict[str, Any], str | None]:
    if isinstance(raw, dict):
        value = raw.get("value")
        unit = raw.get("unit")
        source = raw.get("source")
        retrieved_at = raw.get("retrieved_at")
        raw_currency = raw.get("currency")
        evidence = raw.get("evidence", [])
    else:
        value, unit, source, retrieved_at, raw_currency, evidence = raw, None, None, None, None, []
    numeric = _number(value)
    item = {
        "name": name,
        "value": numeric,
        "unit": unit,
        "source": source,
        "retrieved_at": retrieved_at,
        "currency": raw_currency or currency,
        "evidence": evidence,
    }
    if numeric is None:
        return item, "Value is missing or not a finite number."
    if name in RATE_NAMES:
        if unit not in {"decimal", "fraction"}:
            return item, "Rate must explicitly use the decimal unit."
        if not 0 <= numeric <= 1:
            return item, "Rate must be between 0 and 1 when expressed as a decimal."
    elif name == "beta":
        if unit not in {"multiple", "ratio"} or numeric < 0:
            return item, "Beta must be nonnegative and use the multiple unit."
    elif name in {"market_value_of_equity", "market_value_of_debt"}:
        if unit != "currency" or numeric < 0:
            return item, "Market capital values must be nonnegative and use the currency unit."
    elif name == "forecast_period":
        if unit != "years" or numeric < 1 or numeric != int(numeric):
            return item, "Forecast period must be a positive whole number of years."
    return item, None


def prepare_dcf_assumptions(inputs: dict[str, Any], *, currency: str | None = None) -> dict[str, Any]:
    """Validate explicit assumptions and calculate WACC when possible."""

    assumptions: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    for name in (
        "risk_free_rate", "beta", "equity_risk_premium", "pre_tax_cost_of_debt",
        "tax_rate", "market_value_of_equity", "market_value_of_debt",
        "forecast_period", "terminal_growth_rate",
    ):
        if name not in inputs:
            assumptions[name] = {"name": name, "value": None, "unit": None, "source": None, "retrieved_at": None, "currency": currency, "evidence": []}
            errors[name] = "Assumption was not supplied."
        else:
            assumptions[name], error = _normalize(name, inputs[name], currency)
            if error:
                errors[name] = error

    currencies = {item.get("currency") for item in assumptions.values() if item.get("currency")}
    if len(currencies) > 1:
        errors["currency"] = "Assumptions use inconsistent currencies."
    if currency and currencies and currencies != {currency}:
        errors["currency"] = "Assumption currency does not match the requested currency."

    values = {name: item.get("value") for name, item in assumptions.items()}
    calculations: dict[str, Any] = {}
    missing_wacc = [name for name in REQUIRED_WACC if values.get(name) is None or name in errors]
    total_capital = None
    if not missing_wacc:
        total_capital = values["market_value_of_equity"] + values["market_value_of_debt"]
        if total_capital <= 0:
            errors["total_capital"] = "Total capital must be greater than zero."
            missing_wacc.append("total_capital")
    if not missing_wacc:
        cost_of_equity = values["risk_free_rate"] + values["beta"] * values["equity_risk_premium"]
        after_tax_debt = values["pre_tax_cost_of_debt"] * (1 - values["tax_rate"])
        equity_weight = values["market_value_of_equity"] / total_capital
        debt_weight = values["market_value_of_debt"] / total_capital
        wacc = cost_of_equity * equity_weight + after_tax_debt * debt_weight
        calculations = {
            "cost_of_equity": {"value": cost_of_equity, "formula": "risk_free_rate + beta × equity_risk_premium", "unit": "decimal"},
            "after_tax_cost_of_debt": {"value": after_tax_debt, "formula": "pre_tax_cost_of_debt × (1 − tax_rate)", "unit": "decimal"},
            "equity_weight": {"value": equity_weight, "formula": "market_value_of_equity / total_capital", "unit": "decimal"},
            "debt_weight": {"value": debt_weight, "formula": "market_value_of_debt / total_capital", "unit": "decimal"},
            "wacc": {"value": wacc, "formula": "cost_of_equity × equity_weight + after_tax_cost_of_debt × debt_weight", "unit": "decimal"},
        }
    terminal = values.get("terminal_growth_rate")
    if terminal is not None and "terminal_growth_rate" not in errors and calculations.get("wacc"):
        if terminal >= calculations["wacc"]["value"]:
            errors["terminal_growth_rate"] = "Terminal growth rate must be below WACC."
    elif terminal is not None and "terminal_growth_rate" not in errors:
        errors["terminal_growth_rate"] = "Terminal growth rate cannot be validated until WACC is available."

    invalid_errors = [
        name for name, message in errors.items()
        if message != "Assumption was not supplied."
    ]
    if invalid_errors:
        status = "invalid"
    elif calculations.get("wacc") and not errors:
        status = "available"
    elif calculations.get("wacc"):
        status = "partially_available"
    else:
        status = "unavailable"
    return {
        "status": status,
        "currency": currency,
        "assumptions": assumptions,
        "calculations": calculations,
        "errors": errors,
        "limitations": ["Assumptions are caller-provided and are not verified market facts."],
    }
