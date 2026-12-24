import logging
import math
from datetime import datetime, timezone
from numbers import Real
from typing import Any
from urllib.parse import quote

import pandas as pd
import yfinance as yf

from services.financial_history import normalize_financial_history
logger = logging.getLogger(__name__)

class StockDataError(Exception):
    """Base error for stock data retrieval."""

    def __init__(self, message: str, *, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _statement_values(statement: Any) -> dict[str, float]:
    if not isinstance(statement, pd.DataFrame) or statement.empty:
        return {}
    values: dict[str, float] = {}
    for label, row in statement.iterrows():
        for value in row:
            number = _number(value)
            if number is not None:
                values[str(label)] = number
                break
    return values


def _statement_periods(statement: Any) -> dict[str, str]:
    """Return the reporting period used for each normalized statement value."""
    if not isinstance(statement, pd.DataFrame) or statement.empty:
        return {}
    periods: dict[str, str] = {}
    for label, row in statement.iterrows():
        for column, value in row.items():
            if _number(value) is not None:
                periods[str(label)] = str(column)
                break
    return periods


def _news_item(item: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    content = item.get("content") if isinstance(item.get("content"), dict) else item
    title = content.get("title")
    if not isinstance(title, str) or not title.strip():
        return None

    publisher = content.get("publisher")
    provider = content.get("provider")
    if isinstance(provider, dict):
        publisher = provider.get("displayName")

    url = content.get("link")
    for key in ("canonicalUrl", "clickThroughUrl"):
        candidate = content.get(key)
        if isinstance(candidate, dict) and candidate.get("url"):
            url = candidate["url"]
            break

    published = content.get("pubDate")
    if not published:
        published = content.get("providerPublishTime")
    if isinstance(published, (int, float)):
        published_at = datetime.fromtimestamp(published, timezone.utc).isoformat().replace(
            "+00:00", "Z"
        )
    elif isinstance(published, str):
        published_at = published
    else:
        published_at = None

    return {
        "title": title.strip(),
        "publisher": publisher if isinstance(publisher, str) else None,
        "url": url if isinstance(url, str) else None,
        "published_at": published_at,
    }


def fetch_stock_data(ticker_symbol: str) -> dict[str, Any]:
    """Fetch a real market snapshot from Yahoo Finance through yfinance."""
    symbol = ticker_symbol.strip().upper()
    if not symbol:
        raise StockDataError("A stock ticker is required.", status_code=422)

    try:
        ticker = yf.Ticker(symbol)
    except Exception as exc:
        logger.warning("Yahoo Finance client setup failed (%s).", type(exc).__name__)
        raise StockDataError(
            "Stock data provider is temporarily unavailable.",
            status_code=502,
        ) from None
    warnings: list[str] = []
    errors: list[Exception] = []

    try:
        profile = ticker.get_info() or {}
    except Exception as exc:
        logger.warning("Yahoo Finance profile request failed (%s).", type(exc).__name__)
        profile = {}
        errors.append(exc)

    try:
        history = ticker.history(period="1y", auto_adjust=False)
    except Exception as exc:
        logger.warning("Yahoo Finance history request failed (%s).", type(exc).__name__)
        history = pd.DataFrame()
        errors.append(exc)

    prices_by_date: dict[str, dict[str, Any]] = {}
    if isinstance(history, pd.DataFrame):
        for date, row in history.iterrows():
            bar: dict[str, Any] = {"date": date.isoformat()}
            for field in ("Open", "High", "Low", "Close", "Adj Close", "Volume"):
                key = "adj_close" if field == "Adj Close" else field.lower()
                value = _number(row.get(field))
                bar[key] = int(value) if field == "Volume" and value is not None else value
            if any(bar[key] is not None for key in ("open", "high", "low", "close")):
                # Keep the latest row for a date so provider duplicates cannot
                # distort indicators or create duplicate API records.
                prices_by_date[bar["date"]] = bar
    prices = [prices_by_date[key] for key in sorted(prices_by_date)]

    financial_data: dict[str, Any] = {
        key: _number(profile.get(key)) for key in (
            "trailingPE",
            "forwardPE",
            "priceToBook",
            "priceToSalesTrailing12Months",
            "profitMargins",
            "operatingMargins",
            "returnOnEquity",
            "debtToEquity",
            "currentRatio",
            "quickRatio",
            "enterpriseToEbitda",
            "totalRevenue",
            "netIncomeToCommon",
            "totalDebt",
            "freeCashflow",
            "operatingCashflow",
            "grossProfits",
        )
    }
    annual_statements: dict[str, Any] = {}
    for attribute, label in (
        ("income_stmt", "income_statement"),
        ("balance_sheet", "balance_sheet"),
        ("cashflow", "cash_flow"),
    ):
        try:
            statement = getattr(ticker, attribute)
            annual_statements[label] = statement
            financial_data[label] = _statement_values(statement)
            financial_data[f"{label}_periods"] = _statement_periods(statement)
        except Exception as exc:
            logger.warning(
                "Yahoo Finance %s request failed (%s).",
                label,
                type(exc).__name__,
            )
            financial_data[label] = {}
            financial_data[f"{label}_periods"] = {}
            warnings.append(f"{label.replace('_', ' ').title()} data is unavailable.")

    quarterly_statements: dict[str, Any] = {}
    for attribute, label in (
        ("quarterly_income_stmt", "income_statement"),
        ("quarterly_balance_sheet", "balance_sheet"),
        ("quarterly_cashflow", "cash_flow"),
    ):
        try:
            quarterly_statements[label] = getattr(ticker, attribute)
        except Exception as exc:
            logger.warning("Yahoo Finance quarterly %s request failed (%s).", label, type(exc).__name__)
            quarterly_statements[label] = pd.DataFrame()

    try:
        raw_news = ticker.news or []
        news = [item for raw in raw_news if (item := _news_item(raw)) is not None]
    except Exception as exc:
        logger.warning("Yahoo Finance news request failed (%s).", type(exc).__name__)
        news = []
        warnings.append("News data could not be retrieved.")

    has_profile = any(profile.get(key) for key in ("longName", "shortName", "symbol"))
    if not has_profile and not prices:
        if errors:
            raise StockDataError(
                "Stock data provider is temporarily unavailable.",
                status_code=502,
            ) from None
        raise StockDataError("No stock data was found for this ticker.", status_code=404)

    if not prices:
        warnings.append("Historical price data is unavailable.")
    if not any(
        value is not None
        for value in financial_data.values()
        if isinstance(value, Real)
    ):
        if not any(financial_data.get(key) for key in ("income_statement", "balance_sheet", "cash_flow")):
            warnings.append("Financial statement data is unavailable.")

    source_url = f"https://finance.yahoo.com/quote/{quote(symbol, safe='.^=-')}"
    return {
        "ticker": symbol,
        "company_info": {
            "ticker": symbol,
            "name": profile.get("longName") or profile.get("shortName"),
            "exchange": profile.get("exchange"),
            "currency": profile.get("currency"),
            "sector": profile.get("sector"),
            "industry": profile.get("industry"),
            "country": profile.get("country"),
            "website": profile.get("website"),
            "summary": profile.get("longBusinessSummary"),
            "market_cap": _number(profile.get("marketCap")),
        },
        "prices": prices,
        "financial_data": financial_data,
        "financial_history": normalize_financial_history(
            {"annual": {
                "income_statement": annual_statements.get("income_statement", pd.DataFrame()),
                "balance_sheet": annual_statements.get("balance_sheet", pd.DataFrame()),
                "cash_flow": annual_statements.get("cash_flow", pd.DataFrame()),
            }, "quarterly": quarterly_statements},
            currency=profile.get("currency"),
            provider="Yahoo Finance via yfinance",
            retrieved_at=_timestamp(),
        ),
        "news": news,
        "source_information": {
            "provider": "Yahoo Finance via yfinance",
            "retrieved_at": _timestamp(),
            "source_urls": [source_url],
            "warnings": warnings,
        },
    }


def search_tickers(query: str, limit: int = 10) -> list[dict[str, str | None]]:
    """Search Yahoo Finance for ticker symbols matching a company/query."""
    search_query = query.strip()
    if not search_query:
        raise StockDataError("A search query is required.", status_code=422)
    try:
        results = yf.Search(search_query, max_results=max(1, min(limit, 20))).quotes or []
    except Exception as exc:
        logger.warning("Yahoo Finance ticker search failed (%s).", type(exc).__name__)
        raise StockDataError(
            "Ticker search is temporarily unavailable.",
            status_code=502,
        ) from None

    return [
        {
            "ticker": item.get("symbol"),
            "name": item.get("shortname") or item.get("longname"),
            "exchange": item.get("exchange"),
        }
        for item in results
        if isinstance(item, dict) and isinstance(item.get("symbol"), str)
    ]
