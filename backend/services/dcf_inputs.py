"""Validated input preparation for a future DCF calculation.

This module intentionally stops at historical input collection and derived
historical metrics. It does not forecast, calculate WACC, or estimate value.
"""

import math
from numbers import Real
from typing import Any

from agents.models import EvidenceReference


INPUT_FIELDS = (
    "revenue", "operating_income", "net_income", "depreciation_amortization",
    "capital_expenditure", "operating_cash_flow", "cash", "total_debt",
    "accounts_receivable", "inventory", "accounts_payable", "tax_expense",
    "pretax_income", "shares_outstanding",
)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _evidence(period: dict[str, Any], field: str) -> list[dict[str, Any]]:
    return [EvidenceReference(
        source_id=f"financial_history:{period.get('period_type')}:{period.get('reporting_period')}:{field}",
        provider=period.get("provider"),
        retrieved_at=period.get("retrieved_at"),
        locator=f"{period.get('period_type')}.{period.get('reporting_period')}.{field}",
    ).model_dump(mode="json")]


def _derived(
    period: dict[str, Any],
    name: str,
    formula: str,
    fields: list[str],
    unit: str,
) -> dict[str, Any]:
    metrics = period.get("metrics", {})
    inputs = {field: metrics.get(field) for field in fields}
    evidence = [item for field in fields for item in _evidence(period, field)]
    missing = [field for field, value in inputs.items() if _number(value) is None]
    denominator_zero = name == "effective_tax_rate" and _number(inputs.get("pretax_income")) == 0
    if denominator_zero:
        status = "invalid"
        value = None
        limitations = ["Pretax income is zero; effective tax rate is undefined."]
    elif missing:
        status = "unavailable" if len(missing) == len(fields) else "partially_available"
        value = None
        limitations = [f"Missing required input: {field}." for field in missing]
    else:
        status = "available"
        value = None
        if name == "effective_tax_rate":
            value = inputs["tax_expense"] / inputs["pretax_income"]
        elif name == "net_working_capital":
            value = inputs["accounts_receivable"] + inputs["inventory"] - inputs["accounts_payable"]
        elif name == "historical_free_cash_flow":
            value = inputs["operating_cash_flow"] + inputs["capital_expenditure"]
        limitations = []
    return {
        "name": name,
        "status": status,
        "value": value,
        "formula": formula,
        "inputs": inputs,
        "reporting_period": period.get("reporting_period"),
        "period_type": period.get("period_type"),
        "unit": unit,
        "currency": period.get("currency"),
        "evidence": evidence,
        "limitations": limitations,
    }


def _prepare_period(period: dict[str, Any]) -> dict[str, Any]:
    metrics = period.get("metrics", {})
    inputs = {field: _number(metrics.get(field)) for field in INPUT_FIELDS}
    return {
        "reporting_period": period.get("reporting_period"),
        "period_type": period.get("period_type"),
        "currency": period.get("currency"),
        "provider": period.get("provider"),
        "retrieved_at": period.get("retrieved_at"),
        "inputs": inputs,
        "input_status": {
            field: "available" if value is not None else "unavailable"
            for field, value in inputs.items()
        },
        "derived": {
            "effective_tax_rate": _derived(period, "effective_tax_rate", "tax_expense / pretax_income", ["tax_expense", "pretax_income"], "decimal"),
            "net_working_capital": _derived(period, "net_working_capital", "accounts_receivable + inventory - accounts_payable", ["accounts_receivable", "inventory", "accounts_payable"], "currency"),
            "historical_free_cash_flow": _derived(period, "historical_free_cash_flow", "operating_cash_flow + capital_expenditure", ["operating_cash_flow", "capital_expenditure"], "currency"),
        },
        "limitations": list(period.get("limitations", [])),
    }


def _working_capital_changes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    for previous, current in zip(records, records[1:]):
        prior = previous["derived"]["net_working_capital"]
        now = current["derived"]["net_working_capital"]
        currency_matches = previous.get("currency") == current.get("currency")
        if prior["status"] != "available" or now["status"] != "available":
            status = "unavailable"
            value = None
            limitations = ["Both aligned periods require complete net working capital inputs."]
        elif not currency_matches:
            status = "invalid"
            value = None
            limitations = ["Currency differs between aligned periods; change was not calculated."]
        else:
            status = "available"
            value = now["value"] - prior["value"]
            limitations = []
        changes.append({
            "from_period": previous.get("reporting_period"),
            "to_period": current.get("reporting_period"),
            "period_type": current.get("period_type"),
            "currency": current.get("currency"),
            "status": status,
            "value": value,
            "formula": "current net working capital - prior net working capital",
            "inputs": {"prior": prior.get("value"), "current": now.get("value")},
            "evidence": prior.get("evidence", []) + now.get("evidence", []),
            "limitations": limitations,
        })
    return changes


def prepare_dcf_inputs(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Prepare validated historical DCF inputs without performing valuation."""

    history = snapshot.get("financial_history") or {}
    output: dict[str, Any] = {
        "currency": snapshot.get("company_info", {}).get("currency"),
        "current_market_price": None,
        "annual": [],
        "quarterly": [],
        "working_capital_changes": {"annual": [], "quarterly": []},
        "wacc_inputs": {"status": "unavailable", "limitations": ["WACC inputs are not collected in this phase."]},
        "limitations": list(history.get("limitations", [])),
    }
    prices = [item for item in snapshot.get("prices", []) if _number(item.get("close")) is not None]
    if prices:
        output["current_market_price"] = {
            "value": _number(prices[-1]["close"]),
            "currency": output["currency"],
            "reporting_period": prices[-1].get("date"),
            "evidence": [{"source_id": "market_prices:latest_close", "provider": history.get("provider"), "retrieved_at": history.get("retrieved_at"), "locator": "prices.latest.close"}],
        }
    else:
        output["limitations"].append("Current market price is unavailable.")
    for period_type in ("annual", "quarterly"):
        records = [_prepare_period(period) for period in history.get(period_type, [])]
        output[period_type] = records
        output["working_capital_changes"][period_type] = _working_capital_changes(records)
    return output
