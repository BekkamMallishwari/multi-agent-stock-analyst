"""Additive, multi-period normalization for yfinance financial statements."""

import math
from numbers import Real
from typing import Any

import pandas as pd


FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "revenue": ("Total Revenue", "Operating Revenue", "Revenue"),
    "operating_income": ("Operating Income", "Operating Income Loss"),
    "net_income": ("Net Income", "Net Income Common Stockholders", "Net Income Including Noncontrolling Interests"),
    "diluted_eps": ("Diluted EPS", "Diluted Eps", "Diluted EPS Applicable To Common Stockholders"),
    "basic_eps": ("Basic EPS", "Basic Eps", "Basic EPS Applicable To Common Stockholders"),
    "depreciation_amortization": ("Depreciation And Amortization", "Depreciation", "Reconciled Depreciation"),
    "capital_expenditure": ("Capital Expenditure", "Capital Expenditures"),
    "operating_cash_flow": ("Operating Cash Flow", "Total Cash From Operating Activities"),
    "cash": ("Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents", "Cash Financial"),
    "total_debt": ("Total Debt", "Long Term Debt", "Current Debt"),
    "current_assets": ("Current Assets", "Total Current Assets"),
    "current_liabilities": ("Current Liabilities", "Total Current Liabilities"),
    "inventory": ("Inventory", "Inventory Net"),
    "accounts_receivable": ("Accounts Receivable", "Receivables"),
    "accounts_payable": ("Accounts Payable", "Payables And Accrued Expenses"),
    "tax_expense": ("Tax Provision", "Tax Expense", "Income Tax Expense"),
    "pretax_income": ("Pretax Income", "Taxable Income"),
    "shares_outstanding": ("Ordinary Shares Number", "Share Issued", "Common Stock Shares Outstanding"),
}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _period_label(value: Any) -> str | None:
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _currency_for(currency: str | dict[str, str | None] | None, period: str) -> str | None:
    return currency.get(period) if isinstance(currency, dict) else currency


def normalize_financial_history(
    statements: dict[str, dict[str, Any]],
    *,
    currency: str | dict[str, str | None] | None,
    provider: str,
    retrieved_at: str,
) -> dict[str, Any]:
    """Normalize annual and quarterly DataFrames without combining periods.

    ``statements`` is keyed by ``annual``/``quarterly`` and then by statement
    name (``income_statement``, ``balance_sheet``, ``cash_flow``). Values are
    expected to be the original yfinance DataFrames.
    """

    output: dict[str, Any] = {
        "provider": provider,
        "retrieved_at": retrieved_at,
        "source_information": {"provider": provider, "retrieved_at": retrieved_at},
        "annual": [],
        "quarterly": [],
        "limitations": [],
    }
    for period_type in ("annual", "quarterly"):
        grouped: dict[tuple[str, str | None], dict[str, Any]] = {}
        for statement_name, frame in (statements.get(period_type) or {}).items():
            if not isinstance(frame, pd.DataFrame) or frame.empty:
                output["limitations"].append(f"{period_type} {statement_name} is unavailable.")
                continue
            for raw_period in frame.columns:
                period = _period_label(raw_period)
                if period is None:
                    output["limitations"].append(f"{period_type} {statement_name} contained an invalid reporting period.")
                    continue
                statement_currency = _currency_for(currency, period)
                key = (period, statement_currency)
                record = grouped.setdefault(key, {
                    "reporting_period": period,
                    "period_type": period_type,
                    "currency": statement_currency,
                    "metrics": {},
                    "source_labels": {},
                    "source_statements": [],
                    "provider": provider,
                    "retrieved_at": retrieved_at,
                    "limitations": [],
                })
                if statement_name not in record["source_statements"]:
                    record["source_statements"].append(statement_name)
                found_any = False
                for normalized, aliases in FIELD_ALIASES.items():
                    matches = [alias for alias in aliases if alias in frame.index]
                    valid = [(alias, _number(frame.loc[alias, raw_period])) for alias in matches]
                    valid = [(alias, value) for alias, value in valid if value is not None]
                    if not valid:
                        continue
                    found_any = True
                    alias, value = valid[0]
                    if normalized in record["metrics"] and record["metrics"][normalized] != value:
                        record["limitations"].append(f"Conflicting values for {normalized} in {period}.")
                        continue
                    record["metrics"][normalized] = value
                    record["source_labels"][normalized] = alias
                if not found_any and frame.index.size:
                    record["limitations"].append(f"No supported normalized fields were found in {statement_name}.")
        records = list(grouped.values())
        records.sort(key=lambda item: item["reporting_period"])
        output[period_type] = records
        if not records:
            output["limitations"].append(f"No {period_type} financial periods were available.")
    return output
