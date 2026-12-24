from typing import Any

import numpy as np
import pandas as pd

from agents.evidence import evidence_from_snapshot
from agents.models import AgentFinding


def _last(series: pd.Series) -> float | None:
    if series.empty or pd.isna(series.iloc[-1]):
        return None
    return float(series.iloc[-1])


def analyze(snapshot: dict[str, Any]) -> dict[str, Any]:
    source_evidence = evidence_from_snapshot(snapshot)

    def findings_for(indicators: dict[str, float], limitations: list[str] | None = None) -> list[dict[str, Any]]:
        return [
            AgentFinding(
                claim=name,
                value=value,
                evidence=[reference.model_copy(update={"locator": f"prices.{name}"}) for reference in source_evidence],
                limitations=limitations or [],
            ).model_dump(mode="json")
            for name, value in indicators.items()
        ]

    prices = snapshot.get("prices", [])
    if not prices:
        return {
            "availability": "unavailable",
            "calculated_indicators": {},
            "interpretation": "No historical price data was available to interpret.",
            "calculation_notes": ["No indicators were calculated."],
            "findings": [],
        }

    frame = pd.DataFrame(prices)
    close_column = "adj_close" if frame.get("adj_close", pd.Series(dtype=float)).notna().any() else "close"
    if close_column not in frame:
        return {
            "availability": "unavailable",
            "calculated_indicators": {},
            "interpretation": "No valid closing prices were available to interpret.",
            "calculation_notes": ["No indicators were calculated."],
            "findings": [],
        }
    close = pd.to_numeric(frame[close_column], errors="coerce").dropna()
    if close.empty:
        return {
            "availability": "unavailable",
            "calculated_indicators": {},
            "interpretation": "No valid closing prices were available to interpret.",
            "calculation_notes": ["No indicators were calculated."],
            "findings": [],
        }

    indicators: dict[str, float] = {"latest_close": float(close.iloc[-1])}
    for window in (20, 50, 200):
        if len(close) >= window:
            indicators[f"sma_{window}"] = float(close.rolling(window).mean().iloc[-1])
    for span in (12, 20, 26):
        if len(close) >= span:
            indicators[f"ema_{span}"] = float(close.ewm(span=span, adjust=False).mean().iloc[-1])

    if len(close) >= 15:
        delta = close.diff()
        gains = delta.clip(lower=0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        losses = -delta.clip(upper=0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
        relative_strength = gains / losses.replace(0, np.nan)
        rsi = 100 - (100 / (1 + relative_strength))
        if losses.iloc[-1] == 0 and gains.iloc[-1] == 0:
            indicators["rsi_14"] = 50.0
        elif losses.iloc[-1] == 0 and gains.iloc[-1] > 0:
            indicators["rsi_14"] = 100.0
        else:
            value = _last(rsi)
            if value is not None:
                indicators["rsi_14"] = value

    if len(close) >= 35:
        macd_line = close.ewm(span=12, adjust=False).mean() - close.ewm(
            span=26, adjust=False
        ).mean()
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        indicators["macd"] = float(macd_line.iloc[-1])
        indicators["macd_signal"] = float(signal_line.iloc[-1])
        indicators["macd_histogram"] = float(macd_line.iloc[-1] - signal_line.iloc[-1])

    returns = close.pct_change().dropna()
    if len(returns) >= 2:
        indicators["annualized_volatility_pct"] = float(
            returns.std(ddof=1) * np.sqrt(252) * 100
        )
    for window in (20, 50):
        if len(close) > window:
            start = float(close.iloc[-window - 1])
            if start != 0:
                indicators[f"trend_{window}d_pct"] = float(
                    (close.iloc[-1] / start - 1) * 100
                )

    notes = [
        "SMA: simple moving average; EMA: exponentially weighted moving average.",
        "RSI uses a 14-period exponentially smoothed gain/loss calculation.",
        "MACD uses 12/26-period EMAs and a 9-period signal EMA.",
        "Annualized volatility is the sample standard deviation of daily returns multiplied by sqrt(252).",
    ]
    trend = indicators.get("trend_20d_pct")
    if trend is None:
        interpretation = "Insufficient history for a 20-day trend interpretation."
    elif trend > 0:
        interpretation = "Rule-based interpretation: the available 20-day price trend is positive."
    elif trend < 0:
        interpretation = "Rule-based interpretation: the available 20-day price trend is negative."
    else:
        interpretation = "Rule-based interpretation: the available 20-day price trend is flat."

    available = len(indicators) >= 3
    return {
        "availability": "available" if available else "partial",
        "calculated_indicators": indicators,
        "interpretation": interpretation,
        "calculation_notes": notes,
        "findings": findings_for(indicators, ["Indicators are calculated from the available historical prices."]),
    }
