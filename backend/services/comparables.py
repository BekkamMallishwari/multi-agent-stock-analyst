"""Typed internal contracts for comparable-company valuation.

These contracts describe validated comparable data only.  They do not retrieve
peers or calculate valuation multiples; those responsibilities belong to later
services and must never invent missing market data.
"""

import math
import re
from numbers import Real
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agents.models import EvidenceReference
from agents.evidence import evidence_from_snapshot


ComparableStatus = Literal["available", "partial", "unavailable", "invalid"]
MetricOrigin = Literal["provider_reported", "calculated"]
PeriodType = Literal["annual", "quarterly", "trailing_twelve_months", "point_in_time", "unknown"]
MAX_PEER_COUNT = 10
_TICKER_PATTERN = re.compile(r"^[A-Z0-9.^=-]+$")


def _finite_or_none(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("Numeric values must be finite numbers.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Numeric values must be finite numbers.")
    return number


class _ComparableBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class PeerCompany(_ComparableBase):
    """Identity and classification for an explicitly supplied peer."""

    ticker: str = Field(min_length=1, max_length=20)
    name: str | None = None
    exchange: str | None = None
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    currency: str | None = None
    provider: str | None = None
    retrieved_at: str | None = None
    evidence: list[EvidenceReference] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class ComparableMetric(_ComparableBase):
    """Definition and value of one target-company comparable metric."""

    name: str = Field(min_length=1)
    value: float | None = None
    text_value: str | None = None
    unit: str | None = None
    currency: str | None = None
    reporting_period: str | None = None
    period_type: PeriodType = "unknown"
    provider: str | None = None
    retrieved_at: str | None = None
    status: ComparableStatus = "available"
    origin: MetricOrigin = "provider_reported"
    evidence: list[EvidenceReference] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    _validate_value = field_validator("value", mode="before")(_finite_or_none)


class PeerSnapshot(_ComparableBase):
    """A peer identity plus the metrics available from one retrieval."""

    company: PeerCompany
    metrics: list[ComparableMetric] = Field(default_factory=list)
    status: ComparableStatus = "available"
    validation_warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class PeerMetricObservation(_ComparableBase):
    """One peer's validated observation for a named comparable metric."""

    peer: PeerCompany
    metric: ComparableMetric
    status: ComparableStatus | None = None

    @property
    def effective_status(self) -> ComparableStatus:
        return self.status or self.metric.status


class PeerStatistics(_ComparableBase):
    """Summary statistics for valid peer observations only."""

    metric_name: str = Field(min_length=1)
    unit: str | None = None
    currency: str | None = None
    reporting_period: str | None = None
    period_type: PeriodType = "unknown"
    status: ComparableStatus = "unavailable"
    observation_count: int = Field(default=0, ge=0)
    excluded_count: int = Field(default=0, ge=0)
    median: float | None = None
    first_quartile: float | None = None
    third_quartile: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    interquartile_range: float | None = None
    outlier_peers: list[str] = Field(default_factory=list)
    outlier_values: dict[str, float] = Field(default_factory=dict)
    outlier_excluded_median: float | None = None
    outlier_excluded_first_quartile: float | None = None
    outlier_excluded_third_quartile: float | None = None
    outlier_excluded_observation_count: int = Field(default=0, ge=0)
    valuation_median: float | None = None
    valuation_observation_count: int = Field(default=0, ge=0)
    valuation_basis: Literal["original", "outlier_excluded", "unavailable"] = "unavailable"
    quartile_method: str = "linear interpolation at (n - 1) × p"
    excluded_peers: list[str] = Field(default_factory=list)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    _validate_numeric_fields = field_validator(
        "median", "first_quartile", "third_quartile", "minimum", "maximum", "interquartile_range",
        "outlier_excluded_median", "outlier_excluded_first_quartile", "outlier_excluded_third_quartile",
        "valuation_median", mode="before"
    )(_finite_or_none)


class ImpliedValuation(_ComparableBase):
    """Valuation implied by applying a validated peer statistic to the target."""

    metric_name: str = Field(min_length=1)
    status: ComparableStatus = "unavailable"
    multiple: float | None = None
    target_metric_value: float | None = None
    implied_enterprise_value: float | None = None
    implied_equity_value: float | None = None
    implied_value_per_share: float | None = None
    lower_value: float | None = None
    central_value: float | None = None
    upper_value: float | None = None
    lower_value_per_share: float | None = None
    central_value_per_share: float | None = None
    upper_value_per_share: float | None = None
    valuation_basis: Literal["original", "outlier_excluded", "unavailable"] = "unavailable"
    original_range: dict[str, float | None] = Field(default_factory=dict)
    outlier_excluded_range: dict[str, float | None] = Field(default_factory=dict)
    unit: str | None = None
    currency: str | None = None
    reporting_period: str | None = None
    period_type: PeriodType = "unknown"
    formula: str | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceReference] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    _validate_numeric_fields = field_validator(
        "multiple", "target_metric_value", "implied_enterprise_value",
        "implied_equity_value", "implied_value_per_share", "lower_value", "central_value", "upper_value",
        "lower_value_per_share", "central_value_per_share", "upper_value_per_share", mode="before"
    )(_finite_or_none)


class ComparableValuationResult(_ComparableBase):
    """Complete optional comparable valuation output."""

    status: ComparableStatus = "unavailable"
    target: PeerCompany | None = None
    peers: list[PeerSnapshot] = Field(default_factory=list)
    metrics: list[ComparableMetric] = Field(default_factory=list)
    observations: list[PeerMetricObservation] = Field(default_factory=list)
    statistics: list[PeerStatistics] = Field(default_factory=list)
    implied_valuations: list[ImpliedValuation] = Field(default_factory=list)
    currency: str | None = None
    limitations: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    retrieval_failures: list[dict[str, str]] = Field(default_factory=list)
    compatibility_exclusions: list[dict[str, Any]] = Field(default_factory=list)
    minimum_valid_peers: int | None = None


_PROVIDER_RATIOS = {
    "Trailing P/E": "trailingPE",
    "Forward P/E": "forwardPE",
    "EV/EBITDA": "enterpriseToEbitda",
    "Price-to-Sales": "priceToSalesTrailing12Months",
    "Price-to-Book": "priceToBook",
}

_FINANCIAL_FIELDS = {
    "Revenue": "revenue",
    "Operating income": "operating_income",
    "Net income": "net_income",
    "EBITDA": "ebitda",
    "Cash": "cash",
    "Total debt": "total_debt",
    "Shares outstanding": "shares_outstanding",
}


def _raw_number(value: Any) -> tuple[float | None, bool]:
    """Return a finite number and whether a supplied value was invalid."""

    if value is None:
        return None, False
    if isinstance(value, bool) or not isinstance(value, Real):
        return None, True
    number = float(value)
    return (number, False) if math.isfinite(number) else (None, True)


def _latest_history_metric(snapshot: dict[str, Any], field: str) -> tuple[Any, dict[str, Any] | None]:
    history = snapshot.get("financial_history") or {}
    annual = history.get("annual") or []
    if not annual:
        return None, None
    # The normalizer sorts periods chronologically; use only the latest annual
    # record and never combine annual and quarterly values.
    record = annual[-1]
    return (record.get("metrics", {}).get(field), record)


def _metadata(snapshot: dict[str, Any], record: dict[str, Any] | None, *, point_in_time: bool = False) -> dict[str, Any]:
    source = snapshot.get("source_information") or {}
    history = snapshot.get("financial_history") or {}
    return {
        "currency": (snapshot.get("company_info") or {}).get("currency"),
        # Never manufacture a date for point-in-time provider values.  A future
        # provider can supply an explicit market-value timestamp separately.
        "reporting_period": None if point_in_time else (record or {}).get("reporting_period"),
        "period_type": "point_in_time" if point_in_time else ((record or {}).get("period_type") or "unknown"),
        "provider": source.get("provider") or history.get("provider"),
        "retrieved_at": source.get("retrieved_at") or history.get("retrieved_at"),
    }


def _metric(
    snapshot: dict[str, Any],
    name: str,
    raw: Any,
    *,
    metadata: dict[str, Any],
    origin: MetricOrigin = "provider_reported",
    unit: str | None = None,
    limitations: list[str] | None = None,
    warning: str | None = None,
) -> ComparableMetric:
    value, invalid = _raw_number(raw)
    warnings = [warning] if warning else []
    status: ComparableStatus = "invalid" if invalid else ("available" if value is not None else "unavailable")
    if invalid:
        warnings.append("Supplied value is not a finite numeric value.")
    return ComparableMetric(
        name=name,
        value=value,
        unit=unit,
        status=status,
        origin=origin,
        evidence=[reference.model_copy(update={"locator": name}) for reference in evidence_from_snapshot(snapshot)],
        validation_warnings=warnings,
        limitations=limitations or [],
        **metadata,
    )


def _validated_multiple(
    snapshot: dict[str, Any],
    name: str,
    raw: Any,
    *,
    denominator: Any,
    denominator_label: str,
    metadata: dict[str, Any],
) -> ComparableMetric:
    denominator_value, denominator_invalid = _raw_number(denominator)
    metric = _metric(snapshot, name, raw, metadata=metadata, unit="multiple")
    if denominator_invalid:
        return _metric(snapshot, name, raw, metadata=metadata, unit="multiple", warning=f"{denominator_label} is invalid; the multiple could not be independently validated.")
    if denominator_value is not None and denominator_value <= 0:
        return metric.model_copy(update={
            "value": None,
            "status": "invalid",
            "validation_warnings": [f"{denominator_label} must be positive for {name}."],
        })
    if denominator_value is None:
        if metric.status == "available":
            return metric.model_copy(update={
                "status": "partial",
                "limitations": [f"{denominator_label} was unavailable; provider-reported multiple was not independently validated."],
            })
    return metric


def extract_comparable_metrics(snapshot: dict[str, Any]) -> list[ComparableMetric]:
    """Extract validated comparable metrics from one snapshot only.

    This function does not retrieve peers, combine periods, convert currencies,
    or calculate valuation multiples.  Statement metrics use the latest annual
    normalized record when available; provider ratios retain their origin.
    """

    financial_data = snapshot.get("financial_data") or {}
    company_info = snapshot.get("company_info") or {}
    latest_record = (snapshot.get("financial_history") or {}).get("annual", [])[-1:] or [None]
    record = latest_record[0]
    metadata = _metadata(snapshot, record)
    point_metadata = _metadata(snapshot, record, point_in_time=True)
    extracted: list[ComparableMetric] = []

    earnings = financial_data.get("netIncomeToCommon")
    revenue = financial_data.get("totalRevenue")
    equity = (record or {}).get("metrics", {}).get("equity")

    for name, key in _PROVIDER_RATIOS.items():
        raw = financial_data.get(key)
        if name in {"Trailing P/E", "Forward P/E"}:
            denominator = earnings
            label = "net income"
        elif name == "Price-to-Sales":
            denominator = revenue
            label = "revenue"
        elif name == "Price-to-Book":
            denominator = equity
            label = "book value/equity"
        else:
            # No normalized EBITDA is assumed here; an EV/EBITDA provider ratio
            # remains provider-reported unless an actual EBITDA source exists.
            denominator = None
            label = "EBITDA"
        extracted.append(_validated_multiple(snapshot, name, raw, denominator=denominator, denominator_label=label, metadata=point_metadata))

    for name, field in _FINANCIAL_FIELDS.items():
        raw = financial_data.get({
            "Revenue": "totalRevenue",
            "Net income": "netIncomeToCommon",
            "Cash": "cash",
            "Total debt": "totalDebt",
        }.get(name, "__missing__"))
        if raw is None and record is not None:
            raw = record.get("metrics", {}).get(field)
        if name == "EBITDA" and raw is None:
            # EBITDA is not part of the normalized financial-history fields and
            # is therefore unavailable unless explicitly supplied by a source.
            raw = financial_data.get("ebitda")
        if name == "Operating income":
            raw = (record or {}).get("metrics", {}).get(field)
        if name == "Shares outstanding":
            raw = (record or {}).get("metrics", {}).get(field)
        extracted.append(_metric(snapshot, name, raw, metadata=metadata, unit="currency" if name not in {"Shares outstanding"} else "shares"))

    market_cap = company_info.get("market_cap")
    extracted.append(_metric(snapshot, "Market capitalization", market_cap, metadata=point_metadata, unit="currency"))
    currency = company_info.get("currency")
    currency_references = [reference.model_copy(update={"locator": "Reporting currency"}) for reference in evidence_from_snapshot(snapshot)]
    extracted.append(ComparableMetric(
        name="Reporting currency",
        text_value=currency if isinstance(currency, str) and currency.strip() else None,
        unit="currency_code",
        status="available" if isinstance(currency, str) and currency.strip() else "unavailable",
        origin="provider_reported",
        evidence=currency_references,
        validation_warnings=[] if isinstance(currency, str) and currency.strip() else ["Reporting currency was not supplied."],
        **point_metadata,
    ))
    return extracted


_COMPATIBLE_METRICS = {
    "Trailing P/E", "Forward P/E", "EV/EBITDA", "Price-to-Sales", "Price-to-Book",
    "Revenue", "Operating income", "Net income", "EBITDA", "Cash", "Total debt",
    "Shares outstanding", "Market capitalization",
}


def assess_metric_compatibility(target: ComparableMetric, peer: ComparableMetric) -> dict[str, Any]:
    """Assess one target/peer metric pair without converting or mutating values."""

    reasons: list[str] = []
    if target.name != peer.name:
        reasons.append("Metric names do not match.")
    if target.name not in _COMPATIBLE_METRICS:
        reasons.append("Metric is not supported for comparable compatibility checks.")
    if not target.currency or not peer.currency:
        reasons.append("Both observations require an explicit currency code.")
    elif target.currency != peer.currency:
        reasons.append(f"Currency mismatch: target is {target.currency}; peer is {peer.currency}.")
    if target.period_type != peer.period_type:
        reasons.append("Annual, quarterly, and point-in-time observations cannot be mixed.")
    if not target.reporting_period or not peer.reporting_period:
        reasons.append("Both observations require an explicit reporting period.")
    elif target.reporting_period != peer.reporting_period:
        reasons.append(
            f"Reporting periods differ: target is {target.reporting_period}; peer is {peer.reporting_period}."
        )
    if target.status not in {"available", "partial"} or target.value is None:
        reasons.append("Target metric is unavailable or invalid.")
    if peer.status not in {"available", "partial"} or peer.value is None:
        reasons.append("Peer metric is unavailable or invalid.")
    return {
        "metric_name": target.name,
        "compatible": not reasons,
        "target": target,
        "peer": peer,
        "reasons": reasons,
    }


def validate_peer_metric_compatibility(
    target_metrics: list[ComparableMetric],
    peer: PeerSnapshot,
) -> dict[str, Any]:
    """Return compatible metric pairs and explicit exclusions for one peer.

    Original target and peer observations are retained in the result.  No
    currency conversion, period substitution, or valuation calculation occurs.
    """

    target_by_name = {item.name: item for item in target_metrics}
    compatible: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for peer_metric in peer.metrics:
        if peer_metric.name not in _COMPATIBLE_METRICS:
            continue
        target_metric = target_by_name.get(peer_metric.name)
        if target_metric is None:
            excluded.append({
                "metric_name": peer_metric.name,
                "peer": peer_metric,
                "reasons": ["Target metric is unavailable."],
            })
            continue
        assessment = assess_metric_compatibility(target_metric, peer_metric)
        (compatible if assessment["compatible"] else excluded).append(assessment)
    peer_names = {item.name for item in peer.metrics}
    for target_metric in target_metrics:
        if target_metric.name in _COMPATIBLE_METRICS and target_metric.name not in peer_names:
            excluded.append({
                "metric_name": target_metric.name,
                "target": target_metric,
                "peer": None,
                "reasons": ["Peer metric is unavailable."],
            })
    return {
        "peer": peer.company,
        "original_target_metrics": target_metrics,
        "original_peer_metrics": peer.metrics,
        "compatible_metrics": compatible,
        "excluded_metrics": excluded,
        "status": "available" if compatible else "unavailable",
        "limitations": ["Currency conversion and reporting-period alignment are not implemented."],
    }


_STATISTIC_METRICS = ("Trailing P/E", "Forward P/E", "EV/EBITDA", "Price-to-Sales", "Price-to-Book")
MIN_VALID_PEERS = 2


def _quartiles(values: list[float]) -> tuple[float, float, float]:
    """Return Q1, median, Q3 using linear interpolation over n - 1."""

    ordered = sorted(values)

    def percentile(probability: float) -> float:
        position = (len(ordered) - 1) * probability
        lower = int(position)
        upper = min(lower + 1, len(ordered) - 1)
        fraction = position - lower
        return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction

    return percentile(0.25), percentile(0.50), percentile(0.75)


def calculate_peer_statistics(
    target_metrics: list[ComparableMetric],
    peers: list[PeerSnapshot],
    *,
    minimum_valid_peers: int = MIN_VALID_PEERS,
) -> dict[str, Any]:
    """Calculate deterministic statistics from compatible peer observations.

    Statistics use the linear-interpolation quartile method documented in the
    ``quartile_method`` field.  Original observations are never removed.  An
    IQR fence identifies outliers; outlier-excluded statistics are calculated
    separately when at least ``minimum_valid_peers`` remain.
    """

    if not isinstance(minimum_valid_peers, int) or isinstance(minimum_valid_peers, bool) or minimum_valid_peers < 2:
        raise ValueError("Minimum valid peer count must be at least 2.")

    compatibility = [validate_peer_metric_compatibility(target_metrics, peer) for peer in peers]
    statistics: list[PeerStatistics] = []
    for metric_name in _STATISTIC_METRICS:
        observations: list[tuple[str, float, ComparableMetric]] = []
        excluded: dict[str, str] = {}
        evidence: list[EvidenceReference] = []
        target_metric = next((item for item in target_metrics if item.name == metric_name), None)
        for result in compatibility:
            peer_id = result["peer"].ticker
            pair = next((item for item in result["compatible_metrics"] if item["metric_name"] == metric_name), None)
            if pair is None:
                reasons = next((item["reasons"] for item in result["excluded_metrics"] if item["metric_name"] == metric_name), ["Peer metric is unavailable."])
                excluded[peer_id] = "; ".join(reasons)
                continue
            metric = pair["peer"]
            value = metric.value
            if metric.status not in {"available", "partial"} or value is None or not math.isfinite(value):
                excluded[peer_id] = "Metric is invalid or non-finite."
                continue
            if value <= 0:
                excluded[peer_id] = "Comparable multiples must be positive."
                continue
            observations.append((peer_id, value, metric))
            evidence.extend(metric.evidence)

        values = [value for _, value, _ in observations]
        if len(values) < minimum_valid_peers:
            statistics.append(PeerStatistics(
                metric_name=metric_name,
                unit=target_metric.unit if target_metric else "multiple",
                currency=target_metric.currency if target_metric else None,
                reporting_period=target_metric.reporting_period if target_metric else None,
                period_type=target_metric.period_type if target_metric else "unknown",
                status="unavailable",
                observation_count=len(values),
                excluded_count=len(excluded),
                excluded_peers=list(excluded),
                evidence=evidence,
                validation_warnings=[f"At least {minimum_valid_peers} valid peers are required."],
                limitations=list(excluded.values()),
            ))
            continue

        q1, median, q3 = _quartiles(values)
        iqr = q3 - q1
        lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        outliers = [(peer_id, value) for peer_id, value, _ in observations if value < lower or value > upper]
        retained = [(peer_id, value) for peer_id, value, _ in observations if lower <= value <= upper]
        outlier_q1 = outlier_median = outlier_q3 = None
        valuation_basis = "original"
        valuation_median = median
        valuation_count = len(values)
        if len(retained) >= minimum_valid_peers and outliers:
            retained_values = [value for _, value in retained]
            outlier_q1, outlier_median, outlier_q3 = _quartiles(retained_values)
            valuation_basis = "outlier_excluded"
            valuation_median = outlier_median
            valuation_count = len(retained_values)

        statistics.append(PeerStatistics(
            metric_name=metric_name,
            unit=target_metric.unit if target_metric else "multiple",
            currency=target_metric.currency if target_metric else None,
            reporting_period=target_metric.reporting_period if target_metric else None,
            period_type=target_metric.period_type if target_metric else "unknown",
            status="available",
            observation_count=len(values),
            excluded_count=len(excluded),
            median=median,
            first_quartile=q1,
            third_quartile=q3,
            minimum=min(values),
            maximum=max(values),
            interquartile_range=iqr,
            outlier_peers=[peer_id for peer_id, _ in outliers],
            outlier_values={peer_id: value for peer_id, value in outliers},
            outlier_excluded_median=outlier_median,
            outlier_excluded_first_quartile=outlier_q1,
            outlier_excluded_third_quartile=outlier_q3,
            outlier_excluded_observation_count=len(retained) if outliers and len(retained) >= minimum_valid_peers else 0,
            valuation_median=valuation_median,
            valuation_observation_count=valuation_count,
            valuation_basis=valuation_basis,
            excluded_peers=list(excluded),
            evidence=evidence,
            limitations=[f"{peer_id}: {reason}" for peer_id, reason in excluded.items()],
        ))
    return {
        "statistics": statistics,
        "compatibility": compatibility,
        "minimum_valid_peers": minimum_valid_peers,
        "quartile_method": "linear interpolation at (n - 1) × p",
        "limitations": ["Statistics do not perform currency conversion or reporting-period alignment."],
    }


_VALUATION_INPUTS = {
    "Trailing P/E": ("Net income", "equity"),
    "Forward P/E": ("Net income", "equity"),
    "Price-to-Sales": ("Revenue", "equity"),
    "Price-to-Book": ("Book value/equity", "equity"),
    "EV/EBITDA": ("EBITDA", "enterprise"),
}


def _metric_value(metrics: list[ComparableMetric], names: tuple[str, ...]) -> ComparableMetric | None:
    return next((item for item in metrics if item.name in names), None)


def _valid_positive_metric(metric: ComparableMetric | None) -> tuple[float | None, str | None]:
    if metric is None or metric.status not in {"available", "partial"} or metric.value is None:
        return None, "Required target metric is unavailable."
    if not math.isfinite(metric.value):
        return None, "Required target metric is non-finite."
    if metric.value <= 0:
        return None, "Required target metric must be positive."
    return metric.value, None


def _valid_nonnegative_metric(metric: ComparableMetric | None) -> tuple[float | None, str | None]:
    if metric is None or metric.status not in {"available", "partial"} or metric.value is None:
        return None, "Required cash or debt metric is unavailable."
    if not math.isfinite(metric.value):
        return None, "Required cash or debt metric is non-finite."
    if metric.value < 0:
        return None, "Cash and debt must not be negative."
    return metric.value, None


def calculate_implied_valuations(
    target_metrics: list[ComparableMetric],
    statistics: list[PeerStatistics],
) -> dict[str, Any]:
    """Calculate relative valuation ranges from validated peer statistics."""

    results: list[ImpliedValuation] = []
    for statistic in statistics:
        if statistic.metric_name not in _VALUATION_INPUTS:
            continue
        target_name, valuation_kind = _VALUATION_INPUTS[statistic.metric_name]
        target = _metric_value(
            target_metrics,
            (target_name, "Equity") if target_name == "Book value/equity" else (target_name,),
        )
        currency = statistic.currency
        evidence = list(statistic.evidence)
        limitations = list(statistic.limitations)
        if target:
            evidence.extend(target.evidence)
        if statistic.status != "available" or statistic.observation_count < MIN_VALID_PEERS:
            limitations.append("Peer statistics are unavailable or based on an insufficient valid sample.")
            results.append(ImpliedValuation(
                metric_name=statistic.metric_name, status="unavailable", unit="currency", currency=currency,
                reporting_period=statistic.reporting_period, period_type=statistic.period_type,
                evidence=evidence, limitations=limitations,
            ))
            continue
        target_value, error = _valid_positive_metric(target)
        if error:
            results.append(ImpliedValuation(
                metric_name=statistic.metric_name, status="unavailable", unit="currency", currency=currency,
                reporting_period=statistic.reporting_period, period_type=statistic.period_type,
                evidence=evidence, limitations=limitations + [error],
            ))
            continue

        cash_metric = _metric_value(target_metrics, ("Cash",))
        debt_metric = _metric_value(target_metrics, ("Total debt",))
        shares_metric = _metric_value(target_metrics, ("Shares outstanding",))
        if valuation_kind == "enterprise":
            cash, cash_error = _valid_nonnegative_metric(cash_metric)
            debt, debt_error = _valid_nonnegative_metric(debt_metric)
            if cash_error or debt_error:
                limitations.append(cash_error or debt_error or "Cash and debt are required.")
                results.append(ImpliedValuation(
                    metric_name=statistic.metric_name, status="unavailable", target_metric_value=target_value,
                    unit="currency", currency=currency, reporting_period=statistic.reporting_period,
                    period_type=statistic.period_type, evidence=evidence, limitations=limitations,
                ))
                continue
        else:
            cash = debt = None

        def values(multiple: float) -> tuple[float, float, float]:
            if valuation_kind == "enterprise":
                enterprise = target_value * multiple
                return enterprise, enterprise + cash - debt, enterprise
            equity = target_value * multiple
            return equity, equity, equity

        original_multiples = (statistic.first_quartile, statistic.median, statistic.third_quartile)
        if any(value is None or not math.isfinite(value) or value <= 0 for value in original_multiples):
            limitations.append("Peer statistics contain an invalid valuation range.")
            results.append(ImpliedValuation(
                metric_name=statistic.metric_name, status="invalid", target_metric_value=target_value,
                unit="currency", currency=currency, reporting_period=statistic.reporting_period,
                period_type=statistic.period_type, evidence=evidence, limitations=limitations,
            ))
            continue
        original_values = tuple(values(value)[1] for value in original_multiples)
        outlier_multiples = (
            statistic.outlier_excluded_first_quartile,
            statistic.outlier_excluded_median,
            statistic.outlier_excluded_third_quartile,
        )
        outlier_values = None
        if all(value is not None and math.isfinite(value) and value > 0 for value in outlier_multiples):
            outlier_values = tuple(values(value)[1] for value in outlier_multiples)
        chosen = outlier_values if statistic.valuation_basis == "outlier_excluded" and outlier_values else original_values
        chosen_multiples = outlier_multiples if statistic.valuation_basis == "outlier_excluded" and outlier_values else original_multiples
        chosen_enterprise_values = (
            tuple(target_value * value for value in chosen_multiples)
            if valuation_kind == "enterprise" else (None, None, None)
        )
        shares = None
        if shares_metric and shares_metric.status in {"available", "partial"} and shares_metric.value is not None and math.isfinite(shares_metric.value) and shares_metric.value > 0:
            shares = shares_metric.value
        lower, central, upper = chosen
        lower_share = central_share = upper_share = None if shares is None else (lower / shares, central / shares, upper / shares)
        limitations.append("Relative valuation indication only; it is not a guaranteed fair value or investment recommendation.")
        results.append(ImpliedValuation(
            metric_name=statistic.metric_name, status="available", multiple=chosen_multiples[1],
            target_metric_value=target_value, implied_enterprise_value=chosen_enterprise_values[1],
            implied_equity_value=central, implied_value_per_share=None if central_share is None else central_share[1],
            lower_value=lower, central_value=central, upper_value=upper,
            lower_value_per_share=None if lower_share is None else lower_share[0],
            central_value_per_share=None if central_share is None else central_share[1],
            upper_value_per_share=None if upper_share is None else upper_share[2],
            unit="currency", currency=currency, reporting_period=statistic.reporting_period,
            period_type=statistic.period_type, formula=(
                "target metric × peer multiple" if valuation_kind == "equity"
                else "target EBITDA × peer EV/EBITDA; enterprise value + cash − debt"
            ), valuation_basis=statistic.valuation_basis, original_range={
                "lower": original_values[0], "central": original_values[1], "upper": original_values[2]
            }, outlier_excluded_range={} if outlier_values is None else {
                "lower": outlier_values[0], "central": outlier_values[1], "upper": outlier_values[2]
            }, inputs={"cash": cash, "debt": debt, "shares_outstanding": shares}, evidence=evidence,
            limitations=limitations,
        ))
    return {"valuations": results, "limitations": ["No currency conversion or unsupported financial substitution was performed."]}


def retrieve_peer_snapshots(
    peer_tickers: list[str],
    *,
    target_ticker: str | None = None,
    fetcher: Any | None = None,
    max_peers: int = MAX_PEER_COUNT,
) -> dict[str, Any]:
    """Retrieve explicitly supplied peers without inventing replacements.

    The default limit is ten peers.  ``fetcher`` is injectable for deterministic
    tests and must return the same snapshot shape as ``fetch_stock_data``.
    Failures contain only safe type/category information and never stop other
    valid peers from being returned.
    """

    if not isinstance(peer_tickers, list):
        raise ValueError("Peer tickers must be supplied as a list.")
    if not isinstance(max_peers, int) or isinstance(max_peers, bool) or max_peers < 1:
        raise ValueError("Maximum peer count must be a positive integer.")

    normalized_target = target_ticker.strip().upper() if isinstance(target_ticker, str) else None
    if normalized_target and not _TICKER_PATTERN.fullmatch(normalized_target):
        raise ValueError("Target ticker has an invalid format.")

    normalized: list[str] = []
    seen: set[str] = set()
    for raw in peer_tickers:
        if not isinstance(raw, str):
            raise ValueError("Peer tickers must be strings.")
        ticker = raw.strip().upper()
        if not ticker or not _TICKER_PATTERN.fullmatch(ticker):
            raise ValueError("Peer ticker has an invalid format.")
        if ticker in seen:
            raise ValueError(f"Duplicate peer ticker: {ticker}.")
        seen.add(ticker)
        if ticker != normalized_target:
            normalized.append(ticker)
    if len(normalized) > max_peers:
        raise ValueError(f"A maximum of {max_peers} peer tickers is supported.")

    if fetcher is None:
        from services.stock_data import fetch_stock_data

        fetcher = fetch_stock_data

    peers: list[PeerSnapshot] = []
    failures: list[dict[str, str]] = []
    for ticker in normalized:
        try:
            snapshot = fetcher(ticker)
            if not isinstance(snapshot, dict):
                raise ValueError("Provider returned an invalid stock snapshot.")
            info = snapshot.get("company_info") or {}
            source = snapshot.get("source_information") or {}
            history = snapshot.get("financial_history") or {}
            evidence = evidence_from_snapshot(snapshot)
            company = PeerCompany(
                ticker=str(snapshot.get("ticker") or ticker).upper(),
                name=info.get("name"),
                exchange=info.get("exchange"),
                sector=info.get("sector"),
                industry=info.get("industry"),
                country=info.get("country"),
                currency=info.get("currency"),
                provider=source.get("provider") or history.get("provider"),
                retrieved_at=source.get("retrieved_at") or history.get("retrieved_at"),
                evidence=evidence,
            )
            metrics = extract_comparable_metrics(snapshot)
            peers.append(PeerSnapshot(company=company, metrics=metrics, status="available"))
        except Exception as exc:
            failures.append({
                "ticker": ticker,
                "category": type(exc).__name__,
                "message": "Peer retrieval failed; provider details were not exposed.",
            })

    return {
        "peers": peers,
        "failures": failures,
        "requested_tickers": normalized,
        "max_peer_count": max_peers,
        "limitations": ["Peers were retrieved only from the explicitly supplied ticker list."],
    }
