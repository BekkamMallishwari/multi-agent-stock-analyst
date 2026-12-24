from typing import Any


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

    missing = [label for label in (*_METRICS, *_RATIOS) if label not in metrics]
    observations: list[str] = []
    if "Revenue" in metrics:
        observations.append("Revenue is available from the retrieved financial data.")
    if "Net income" in metrics:
        observations.append("Net income is available from the retrieved financial data.")
    if "Profit margin" in metrics:
        observations.append("Profit margin is available from the retrieved company information.")
    availability = "available" if not missing else ("partial" if metrics else "unavailable")

    return {
        "availability": availability,
        "metrics": metrics,
        "missing_information": missing,
        "observations": observations,
        "note": "Values are reported as supplied by Yahoo Finance; ratios retain the provider's units.",
    }
