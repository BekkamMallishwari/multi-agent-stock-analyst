from typing import Any

import numpy as np
import pandas as pd


def analyze(
    snapshot: dict[str, Any],
    fundamental: dict[str, Any] | None,
    technical: dict[str, Any] | None,
    news: dict[str, Any] | None,
) -> dict[str, Any]:
    prices = snapshot.get("prices", [])
    close_column = "adj_close"
    close = pd.Series(dtype=float)
    if prices:
        frame = pd.DataFrame(prices)
        if close_column not in frame or not frame[close_column].notna().any():
            close_column = "close"
        if close_column in frame:
            close = pd.to_numeric(frame[close_column], errors="coerce").dropna()

    annualized_volatility = None
    max_drawdown = None
    if len(close) >= 2:
        returns = close.pct_change().dropna()
        if len(returns) >= 2:
            annualized_volatility = float(returns.std(ddof=1) * np.sqrt(252) * 100)
        peak = close.cummax()
        drawdowns = (close / peak - 1) * 100
        max_drawdown = float(drawdowns.min())

    factors: list[str] = []
    uncertainty: list[str] = []
    if annualized_volatility is not None:
        if annualized_volatility >= 50:
            factors.append("Historical annualized volatility is high (at least 50%).")
        elif annualized_volatility >= 30:
            factors.append("Historical annualized volatility is elevated (at least 30%).")
    else:
        uncertainty.append("Insufficient price history to estimate volatility.")
    if max_drawdown is not None and max_drawdown <= -20:
        factors.append("The observed historical maximum drawdown was at least 20%.")
    if len(close) < 60:
        uncertainty.append("Fewer than 60 daily closing observations were available.")

    fundamentals = (fundamental or {}).get("metrics", {})
    debt = fundamentals.get("Total debt")
    equity = fundamentals.get("Total stockholders' equity")
    if debt is None:
        uncertainty.append("Debt information is unavailable.")
    elif equity is not None and debt > 0 and equity <= 0:
        factors.append("Reported debt is positive while reported stockholders' equity is non-positive.")

    if (fundamental or {}).get("availability") != "available":
        uncertainty.append("Fundamental information is incomplete.")
    if not (news or {}).get("articles"):
        uncertainty.append("Recent company news was unavailable.")

    conflicts: list[str] = []
    profit_margin = fundamentals.get("Profit margin")
    trend = (technical or {}).get("calculated_indicators", {}).get("trend_20d_pct")
    if profit_margin is not None and trend is not None:
        if profit_margin < 0 < trend:
            conflicts.append(
                "Negative reported profit margin conflicts with the positive 20-day price trend."
            )
        elif profit_margin > 0 > trend:
            conflicts.append(
                "Positive reported profit margin conflicts with the negative 20-day price trend."
            )

    return {
        "availability": "available" if len(close) >= 2 else "partial",
        "annualized_volatility_pct": annualized_volatility,
        "maximum_drawdown_pct": max_drawdown,
        "risk_factors": factors,
        "uncertainty": uncertainty,
        "conflicting_findings": conflicts,
    }
