import math
from numbers import Real
from typing import Any

from agents.evidence import evidence_from_snapshot
from agents.models import AgentFinding


_METRICS = {
    "Revenue": ("Total Revenue", "totalRevenue"),
    "Net income": ("Net Income", "netIncomeToCommon"),
    "Gross profit": ("Gross Profit", "grossProfits"),
    "Operating income": ("Operating Income",),
    "Free cash flow": ("Free Cash Flow", "freeCashflow"),
    "Total debt": ("Total Debt", "totalDebt"),
    "Cash and cash equivalents": ("Cash And Cash Equivalents", "Total Cash"),
    "Total stockholders' equity": ("Stockholders Equity", "Total Stockholder Equity"),
    "Diluted EPS": ("Diluted EPS",),
}
_RATIOS = {
    "Trailing P/E": "trailingPE",
    "Forward P/E": "forwardPE",
    "Price-to-book": "priceToBook",
    "Price-to-sales": "priceToSalesTrailing12Months",
    "Profit margin": "profitMargins",
    "Operating margin": "operatingMargins",
    "Return on equity": "returnOnEquity",
    "Debt-to-equity": "debtToEquity",
    "Current ratio": "currentRatio",
    "Quick ratio": "quickRatio",
    "Enterprise value / EBITDA": "enterpriseToEbitda",
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _first(data: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _number(data.get(key))
        if value is not None:
            return value
    return None


def _coalesce(first: float | None, second: float | None) -> float | None:
    return first if first is not None else second


def _safe_ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator


def _average_balance(balance: dict[str, Any], *names: str) -> tuple[float | None, str]:
    """Return an average only when both explicitly reported balances exist."""
    current = _first(balance, *names)
    beginning = _first(balance, *(f"Beginning {name}" for name in names), *(f"Previous {name}" for name in names))
    if current is not None and beginning is not None and current >= 0 and beginning >= 0:
        return (current + beginning) / 2, "average of beginning and ending balances"
    return None, "average balance unavailable: both beginning and ending balances are required"


def analyze(snapshot: dict[str, Any]) -> dict[str, Any]:
    financial_data = snapshot.get("financial_data", {})
    statements = [
        financial_data.get("income_statement", {}),
        financial_data.get("balance_sheet", {}),
        financial_data.get("cash_flow", {}),
    ]

    metrics: dict[str, float] = {}
    for label, keys in _METRICS.items():
        value = next(
            (
                source[key]
                for key in keys
                for source in [financial_data, *statements]
                if isinstance(source.get(key), (int, float))
                and not isinstance(source.get(key), bool)
            ),
            None,
        )
        if value is not None:
            metrics[label] = float(value)
    for label, key in _RATIOS.items():
        value = financial_data.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            metrics[label] = float(value)

    income = financial_data.get("income_statement", {})
    balance = financial_data.get("balance_sheet", {})
    cash_flow = financial_data.get("cash_flow", {})
    revenue = _coalesce(_first(financial_data, "totalRevenue"), _first(income, "Total Revenue", "Operating Revenue"))
    gross_profit = _coalesce(_first(financial_data, "grossProfits"), _first(income, "Gross Profit"))
    operating_income = _first(income, "Operating Income", "Operating Income Loss")
    net_income = _coalesce(_first(financial_data, "netIncomeToCommon"), _first(income, "Net Income", "Net Income Common Stockholders"))
    equity = _first(balance, "Stockholders Equity", "Stockholders Equity Including Minority Interest", "Total Stockholder Equity")
    assets = _first(balance, "Total Assets")
    average_assets, average_assets_note = _average_balance(balance, "Total Assets")
    current_assets = _first(balance, "Current Assets", "Total Current Assets")
    current_liabilities = _first(balance, "Current Liabilities", "Total Current Liabilities")
    inventory = _first(balance, "Inventory", "Inventory Net")
    average_inventory, average_inventory_note = _average_balance(balance, "Inventory", "Inventory Net")
    cost_of_revenue = _first(income, "Cost Of Revenue", "Cost of Revenue", "Cost Of Goods Sold")
    debt = _coalesce(_first(financial_data, "totalDebt"), _first(balance, "Total Debt", "Long Term Debt", "Current Debt"))
    interest_expense = _first(income, "Interest Expense", "Interest Expense Non Operating")
    operating_cash_flow = _coalesce(_first(financial_data, "operatingCashflow"), _first(cash_flow, "Operating Cash Flow", "Total Cash From Operating Activities"))
    capital_expenditure = _first(cash_flow, "Capital Expenditure", "Capital Expenditures")
    cash = _coalesce(_first(financial_data, "cash", "totalCash"), _first(balance, "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments", "Total Cash"))

    calculated_inputs = {
        "Gross profit margin": (gross_profit, revenue, 100.0),
        "Operating profit margin": (operating_income, revenue, 100.0),
        "Net profit margin": (net_income, revenue, 100.0),
        "Return on equity (ROE)": (net_income, equity if equity is not None and equity > 0 else None, 100.0),
        "Return on assets (ROA)": (net_income, assets, 100.0),
        "Current ratio": (current_assets, current_liabilities, 1.0),
        "Quick ratio": (None if current_assets is None or inventory is None else current_assets - inventory, current_liabilities, 1.0),
        "Debt-to-equity ratio": (debt, equity, 1.0),
        "Interest coverage ratio": (operating_income, None if interest_expense is None else abs(interest_expense), 1.0),
        "Cash-to-current-liabilities ratio": (cash, current_liabilities, 1.0),
        "Cash-to-debt ratio": (cash, debt, 1.0),
        "Net debt": (None if debt is None or cash is None else debt - cash, 1.0, 1.0),
        "Asset turnover": (revenue, average_assets, 1.0),
        "Inventory turnover": (cost_of_revenue, average_inventory, 1.0),
    }
    calculation_details: dict[str, dict[str, Any]] = {}
    unavailable: list[str] = []
    for label, (numerator, denominator, multiplier) in calculated_inputs.items():
        value = numerator if label == "Net debt" else _safe_ratio(numerator, denominator)
        calculation_details[label] = {
            "formula": f"{label} numerator / denominator" if multiplier == 1.0 else f"{label} numerator / denominator × 100",
            "numerator_available": numerator is not None,
            "denominator_available": denominator is not None and denominator != 0,
            "unit": "ratio" if multiplier == 1.0 else "%",
        }
        if label == "Asset turnover": calculation_details[label]["limitation"] = average_assets_note
        if label == "Inventory turnover": calculation_details[label]["limitation"] = average_inventory_note
        if value is not None:
            metrics[label] = float(value * multiplier)
        else:
            unavailable.append(label)

    if operating_cash_flow is not None:
        metrics["Operating cash flow"] = operating_cash_flow
    else:
        unavailable.append("Operating cash flow")
    if operating_cash_flow is not None and capital_expenditure is not None:
        metrics["Free cash flow"] = operating_cash_flow + capital_expenditure
        calculation_details["Free cash flow"] = {"formula": "Operating cash flow + capital expenditure", "unit": "currency"}
    elif "Free cash flow" not in metrics:
        unavailable.append("Free cash flow")
    if operating_cash_flow is not None and debt not in (None, 0):
        metrics["Cash-flow-to-debt ratio"] = operating_cash_flow / debt
        calculation_details["Cash-flow-to-debt ratio"] = {"formula": "Operating cash flow / total debt", "unit": "ratio"}
    else:
        unavailable.append("Cash-flow-to-debt ratio")

    periods = {}
    for statement_name in ("income_statement", "balance_sheet", "cash_flow"):
        periods.update(financial_data.get(f"{statement_name}_periods", {}))

    missing = [label for label in (*_METRICS, *_RATIOS) if label not in metrics]
    missing.extend(label for label in unavailable if label not in missing)
    observations: list[str] = []
    if "Revenue" in metrics:
        observations.append("Revenue is available from the retrieved financial data.")
    if "Net income" in metrics:
        observations.append("Net income is available from the retrieved financial data.")
    if "Profit margin" in metrics:
        observations.append("Profit margin is available from the retrieved company information.")
    availability = "available" if not missing else ("partial" if metrics else "unavailable")

    source_evidence = evidence_from_snapshot(snapshot)
    findings = [
        AgentFinding(
            claim=label,
            value=value,
            evidence=[reference.model_copy(update={"locator": label}) for reference in source_evidence],
            unit=calculation_details.get(label, {}).get("unit") or ("%" if "margin" in label.lower() or "return on" in label.lower() else "ratio" if "ratio" in label.lower() else None),
            interpretation=(calculation_details.get(label) or {}).get("formula"),
            limitations=["Metric was not available from sufficient source inputs."] if label in missing else [],
        ).model_dump(mode="json")
        for label, value in metrics.items()
    ]

    return {
        "availability": availability,
        "metrics": metrics,
        "missing_information": missing,
        "observations": observations,
        "note": "Values are reported as supplied by Yahoo Finance; ratios retain the provider's units.",
        "findings": findings,
        "calculation_details": calculation_details,
        "reporting_periods": periods,
    }
