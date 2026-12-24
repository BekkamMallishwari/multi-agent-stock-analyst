import math

import pytest
from pydantic import ValidationError

from agents.models import EvidenceReference
from services.comparables import (
    ComparableMetric,
    ComparableValuationResult,
    ImpliedValuation,
    PeerCompany,
    PeerMetricObservation,
    PeerSnapshot,
    PeerStatistics,
    extract_comparable_metrics,
    retrieve_peer_snapshots,
    assess_metric_compatibility,
    validate_peer_metric_compatibility,
    calculate_peer_statistics,
    calculate_implied_valuations,
)


def company() -> PeerCompany:
    return PeerCompany(
        ticker="MSFT",
        name="Example Corp",
        currency="USD",
        provider="fixture",
        retrieved_at="2026-01-01T00:00:00Z",
        evidence=[EvidenceReference(source_id="fixture:msft")],
    )


def metric(**overrides) -> ComparableMetric:
    values = {
        "name": "P/E",
        "value": 25.0,
        "unit": "multiple",
        "currency": "USD",
        "reporting_period": "2025",
        "period_type": "annual",
        "provider": "fixture",
        "retrieved_at": "2026-01-01T00:00:00Z",
        "evidence": [EvidenceReference(source_id="fixture:pe")],
    }
    values.update(overrides)
    return ComparableMetric(**values)


def test_valid_contracts_serialize_and_round_trip():
    peer = company()
    observation = PeerMetricObservation(peer=peer, metric=metric())
    result = ComparableValuationResult(
        status="partial",
        target=peer,
        peers=[PeerSnapshot(company=peer, metrics=[metric()])],
        metrics=[metric()],
        observations=[observation],
        statistics=[PeerStatistics(metric_name="P/E", status="available", observation_count=1, median=25)],
        implied_valuations=[ImpliedValuation(
            metric_name="P/E", status="available", multiple=25,
            target_metric_value=100, implied_equity_value=2500,
            currency="USD", period_type="annual", formula="earnings × peer P/E",
        )],
        currency="USD",
        limitations=["Fixture data only."],
    )
    restored = ComparableValuationResult.model_validate(result.model_dump(mode="json"))
    assert restored.observations[0].effective_status == "available"
    assert restored.statistics[0].median == 25
    assert restored.implied_valuations[0].formula == "earnings × peer P/E"


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, "not-a-number", True])
def test_metric_rejects_non_finite_or_non_numeric_values(value):
    with pytest.raises(ValidationError):
        metric(value=value)


def test_unavailable_metric_can_omit_value_and_retain_reason():
    item = metric(value=None, status="unavailable", limitations=["Earnings were not available."])
    assert item.value is None
    assert item.status == "unavailable"
    assert item.limitations == ["Earnings were not available."]


def test_invalid_status_and_period_type_are_rejected():
    with pytest.raises(ValidationError):
        metric(status="missing")
    with pytest.raises(ValidationError):
        metric(period_type="monthly")


def test_optional_fields_default_without_inventing_data():
    peer = PeerCompany(ticker="AAPL")
    item = ComparableMetric(name="P/B", status="unavailable")
    assert peer.currency is None
    assert item.value is None
    assert item.evidence == []
    assert item.origin == "provider_reported"


def test_statistics_and_valuation_reject_non_finite_values():
    with pytest.raises(ValidationError):
        PeerStatistics(metric_name="P/S", median=math.inf)
    with pytest.raises(ValidationError):
        ImpliedValuation(metric_name="P/B", implied_equity_value=math.nan)


def snapshot(**financial_overrides):
    financial_data = {
        "trailingPE": 20.0,
        "forwardPE": 18.0,
        "enterpriseToEbitda": 12.0,
        "priceToSalesTrailing12Months": 4.0,
        "priceToBook": 8.0,
        "totalRevenue": 1000.0,
        "netIncomeToCommon": 100.0,
        "totalDebt": 200.0,
    }
    financial_data.update(financial_overrides)
    return {
        "ticker": "AAPL",
        "company_info": {"ticker": "AAPL", "name": "Example", "currency": "USD", "market_cap": 5000.0},
        "financial_data": financial_data,
        "financial_history": {
            "provider": "fixture-provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "annual": [{
                "reporting_period": "2025-12-31",
                "period_type": "annual",
                "currency": "USD",
                "provider": "fixture-provider",
                "retrieved_at": "2026-01-01T00:00:00Z",
                "metrics": {
                    "operating_income": 150.0,
                    "cash": 300.0,
                    "shares_outstanding": 100.0,
                    "equity": 600.0,
                },
            }],
        },
        "source_information": {
            "provider": "fixture-provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "source_urls": ["https://example.test/aapl"],
        },
    }


def by_name(items, name):
    return next(item for item in items if item.name == name)


def test_extracts_valid_metrics_and_preserves_metadata():
    metrics = extract_comparable_metrics(snapshot())
    pe = by_name(metrics, "Trailing P/E")
    operating_income = by_name(metrics, "Operating income")
    currency = by_name(metrics, "Reporting currency")
    assert pe.value == 20.0
    assert pe.origin == "provider_reported"
    assert pe.status == "available"
    assert pe.period_type == "point_in_time"
    assert pe.provider == "fixture-provider"
    assert pe.evidence[0].url == "https://example.test/aapl"
    assert operating_income.value == 150.0
    assert operating_income.reporting_period == "2025-12-31"
    assert operating_income.period_type == "annual"
    assert currency.text_value == "USD"


def test_missing_values_remain_unavailable():
    metrics = extract_comparable_metrics(snapshot(trailingPE=None, totalRevenue=None, totalDebt=None))
    assert by_name(metrics, "Trailing P/E").status == "unavailable"
    assert by_name(metrics, "Price-to-Sales").status == "partial"
    assert by_name(metrics, "Total debt").status == "unavailable"
    assert by_name(metrics, "EBITDA").status == "unavailable"


@pytest.mark.parametrize(
    ("field", "value", "metric_name"),
    [("netIncomeToCommon", -1.0, "Trailing P/E"), ("netIncomeToCommon", 0.0, "Forward P/E"),
     ("totalRevenue", 0.0, "Price-to-Sales")],
)
def test_non_positive_denominators_invalidate_multiples(field, value, metric_name):
    item = by_name(extract_comparable_metrics(snapshot(**{field: value})), metric_name)
    assert item.value is None
    assert item.status == "invalid"
    assert item.validation_warnings


def test_provider_multiple_with_missing_denominator_is_partial_not_derived():
    item = by_name(extract_comparable_metrics(snapshot(netIncomeToCommon=None)), "Trailing P/E")
    assert item.value == 20.0
    assert item.status == "partial"
    assert "not independently validated" in item.limitations[0]


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True, "bad"])
def test_invalid_provider_values_are_invalid(value):
    item = by_name(extract_comparable_metrics(snapshot(priceToBook=value)), "Price-to-Book")
    assert item.value is None
    assert item.status == "invalid"


def test_ebitda_is_only_available_when_explicitly_supplied():
    item = by_name(extract_comparable_metrics(snapshot(ebitda=250.0)), "EBITDA")
    assert item.value == 250.0
    assert item.status == "available"


def peer_snapshot(ticker: str):
    item = snapshot()
    item["ticker"] = ticker
    item["company_info"] = {
        **item["company_info"],
        "ticker": ticker,
        "name": f"{ticker} Company",
        "sector": "Technology",
        "industry": "Software",
    }
    item["source_information"] = {
        **item["source_information"],
        "provider": "fixture-provider",
    }
    return item


def test_retrieves_multiple_explicit_peers_and_normalizes_tickers():
    calls = []

    def fetcher(ticker):
        calls.append(ticker)
        return peer_snapshot(ticker)

    result = retrieve_peer_snapshots([" msft ", "orcl"], target_ticker="aapl", fetcher=fetcher)
    assert calls == ["MSFT", "ORCL"]
    assert [peer.company.ticker for peer in result["peers"]] == ["MSFT", "ORCL"]
    assert result["peers"][0].company.name == "MSFT Company"
    assert result["peers"][0].company.sector == "Technology"
    assert result["peers"][0].metrics


def test_target_is_excluded_without_retrieval():
    calls = []
    result = retrieve_peer_snapshots(["AAPL", "MSFT"], target_ticker="aapl", fetcher=lambda ticker: calls.append(ticker) or peer_snapshot(ticker))
    assert calls == ["MSFT"]
    assert [peer.company.ticker for peer in result["peers"]] == ["MSFT"]


@pytest.mark.parametrize("tickers", [["MSFT", "msft"], ["AAPL;DROP"], [""], ["MSFT", 3]])
def test_rejects_duplicate_or_malformed_peer_input(tickers):
    with pytest.raises(ValueError):
        retrieve_peer_snapshots(tickers, fetcher=lambda ticker: peer_snapshot(ticker))


def test_rejects_excessive_peer_count():
    with pytest.raises(ValueError, match="maximum of 2"):
        retrieve_peer_snapshots(["A", "B", "C"], max_peers=2, fetcher=lambda ticker: peer_snapshot(ticker))


def test_one_failed_peer_does_not_discard_successful_peers():
    def fetcher(ticker):
        if ticker == "BAD":
            raise RuntimeError("secret provider detail")
        return peer_snapshot(ticker)

    result = retrieve_peer_snapshots(["GOOD", "BAD"], fetcher=fetcher)
    assert [peer.company.ticker for peer in result["peers"]] == ["GOOD"]
    assert result["failures"] == [{
        "ticker": "BAD",
        "category": "RuntimeError",
        "message": "Peer retrieval failed; provider details were not exposed.",
    }]


def test_all_failures_and_empty_list_are_explicit():
    result = retrieve_peer_snapshots(["BAD"], fetcher=lambda ticker: (_ for _ in ()).throw(RuntimeError("failure")))
    assert result["peers"] == []
    assert len(result["failures"]) == 1
    empty = retrieve_peer_snapshots([], fetcher=lambda ticker: peer_snapshot(ticker))
    assert empty["peers"] == []
    assert empty["failures"] == []


def annual_metric(name, value=100.0, currency="USD", period="2025-12-31", status="available"):
    return ComparableMetric(
        name=name, value=value, unit="currency", currency=currency,
        reporting_period=period, period_type="annual", provider="fixture",
        retrieved_at="2026-01-01T00:00:00Z", status=status,
    )


def peer_with_metrics(metrics):
    return PeerSnapshot(company=company(), metrics=metrics)


def test_same_currency_and_annual_period_is_compatible():
    target = [annual_metric("Revenue")]
    peer = peer_with_metrics([annual_metric("Revenue", 120)])
    result = validate_peer_metric_compatibility(target, peer)
    assert result["status"] == "available"
    assert len(result["compatible_metrics"]) == 1
    assert result["compatible_metrics"][0]["peer"].value == 120


def test_currency_mismatch_is_excluded_without_conversion():
    assessment = assess_metric_compatibility(annual_metric("Revenue"), annual_metric("Revenue", currency="EUR"))
    assert assessment["compatible"] is False
    assert any("Currency mismatch" in reason for reason in assessment["reasons"])
    assert assessment["target"].currency == "USD"
    assert assessment["peer"].currency == "EUR"


def test_missing_currency_and_reporting_period_are_incompatible():
    target = annual_metric("Revenue", currency=None, period=None)
    peer = annual_metric("Revenue")
    assessment = assess_metric_compatibility(target, peer)
    assert assessment["compatible"] is False
    assert any("currency code" in reason for reason in assessment["reasons"])
    assert any("reporting period" in reason for reason in assessment["reasons"])


def test_annual_and_quarterly_observations_are_not_mixed():
    target = annual_metric("Net income")
    peer = annual_metric("Net income").model_copy(update={"period_type": "quarterly"})
    assessment = assess_metric_compatibility(target, peer)
    assert assessment["compatible"] is False
    assert any("cannot be mixed" in reason for reason in assessment["reasons"])


def test_different_fiscal_periods_are_excluded():
    result = validate_peer_metric_compatibility(
        [annual_metric("Operating income")],
        peer_with_metrics([annual_metric("Operating income", period="2024-12-31")]),
    )
    assert result["compatible_metrics"] == []
    assert "Reporting periods differ" in result["excluded_metrics"][0]["reasons"][0]


def test_only_incompatible_metrics_are_excluded_and_originals_preserved():
    target = [annual_metric("Revenue"), annual_metric("Cash")]
    peer = peer_with_metrics([
        annual_metric("Revenue", 120),
        annual_metric("Cash", 80, currency="EUR"),
    ])
    result = validate_peer_metric_compatibility(target, peer)
    assert [item["metric_name"] for item in result["compatible_metrics"]] == ["Revenue"]
    assert [item["metric_name"] for item in result["excluded_metrics"]] == ["Cash"]
    assert result["original_peer_metrics"][1].currency == "EUR"


def test_missing_peer_metric_is_explicitly_excluded():
    result = validate_peer_metric_compatibility(
        [annual_metric("EBITDA")], peer_with_metrics([annual_metric("Revenue")])
    )
    assert result["compatible_metrics"] == []
    missing = next(item for item in result["excluded_metrics"] if item["metric_name"] == "EBITDA")
    assert missing["peer"] is None


def test_extracted_point_in_time_values_do_not_invent_reporting_dates():
    ratios = by_name(extract_comparable_metrics(snapshot()), "Trailing P/E")
    assert ratios.reporting_period is None
    assert ratios.period_type == "point_in_time"


def multiple_metric(name, value, currency="USD", period="2025-12-31", status="available"):
    return ComparableMetric(
        name=name, value=value, unit="multiple", currency=currency,
        reporting_period=period, period_type="annual", provider="fixture",
        retrieved_at="2026-01-01T00:00:00Z", status=status,
    )


def peers_for_metric(name, values, **kwargs):
    return [
        PeerSnapshot(
            company=PeerCompany(ticker=f"P{index + 1}", currency=kwargs.get("currency", "USD")),
            metrics=[multiple_metric(name, value, currency=kwargs.get("currency", "USD"), period=kwargs.get("period", "2025-12-31"))],
        )
        for index, value in enumerate(values)
    ]


def test_peer_statistics_calculate_median_quartiles_and_iqr():
    result = calculate_peer_statistics(
        [multiple_metric("Trailing P/E", 20)],
        peers_for_metric("Trailing P/E", [1, 2, 3, 4]),
    )
    stat = next(item for item in result["statistics"] if item.metric_name == "Trailing P/E")
    assert stat.status == "available"
    assert stat.observation_count == 4
    assert stat.first_quartile == 1.75
    assert stat.median == 2.5
    assert stat.third_quartile == 3.25
    assert stat.interquartile_range == 1.5
    assert stat.minimum == 1
    assert stat.maximum == 4
    assert stat.quartile_method == "linear interpolation at (n - 1) × p"


def test_outliers_are_preserved_and_excluded_statistics_are_reported():
    result = calculate_peer_statistics(
        [multiple_metric("Forward P/E", 20)],
        peers_for_metric("Forward P/E", [1, 2, 3, 100]),
    )
    stat = next(item for item in result["statistics"] if item.metric_name == "Forward P/E")
    assert stat.observation_count == 4
    assert stat.maximum == 100
    assert stat.outlier_peers == ["P4"]
    assert stat.outlier_values == {"P4": 100}
    assert stat.outlier_excluded_observation_count == 3
    assert stat.outlier_excluded_median == 2
    assert stat.valuation_basis == "outlier_excluded"
    assert stat.valuation_median == 2


def test_outlier_is_preserved_when_exclusion_would_be_insufficient():
    result = calculate_peer_statistics(
        [multiple_metric("EV/EBITDA", 20)],
        peers_for_metric("EV/EBITDA", [1, 100]),
    )
    stat = next(item for item in result["statistics"] if item.metric_name == "EV/EBITDA")
    assert stat.observation_count == 2
    assert stat.outlier_peers == []
    assert stat.valuation_basis == "original"


def test_insufficient_valid_peers_are_unavailable():
    result = calculate_peer_statistics(
        [multiple_metric("Price-to-Book", 20)],
        peers_for_metric("Price-to-Book", [10]),
    )
    stat = next(item for item in result["statistics"] if item.metric_name == "Price-to-Book")
    assert stat.status == "unavailable"
    assert stat.observation_count == 1
    assert "At least 2 valid peers" in stat.validation_warnings[0]


def test_invalid_currency_period_and_values_are_excluded_with_reasons():
    peers = peers_for_metric("Price-to-Sales", [-2, -2, 0])
    peers[1].metrics[0] = peers[1].metrics[0].model_copy(update={"currency": "EUR"})
    peers[2].metrics[0] = peers[2].metrics[0].model_copy(update={"period_type": "quarterly"})
    result = calculate_peer_statistics([multiple_metric("Price-to-Sales", 20)], peers)
    stat = next(item for item in result["statistics"] if item.metric_name == "Price-to-Sales")
    assert stat.status == "unavailable"
    assert stat.excluded_count == 3
    assert stat.excluded_peers == ["P1", "P2", "P3"]
    assert stat.limitations


def test_different_metrics_have_different_valid_counts_deterministically():
    peers = [
        PeerSnapshot(
            company=PeerCompany(ticker="P1", currency="USD"),
            metrics=[multiple_metric("Trailing P/E", 10), multiple_metric("Price-to-Book", 2)],
        ),
        PeerSnapshot(
            company=PeerCompany(ticker="P2", currency="USD"),
            metrics=[multiple_metric("Trailing P/E", 12)],
        ),
    ]
    result = calculate_peer_statistics(
        [multiple_metric("Trailing P/E", 20), multiple_metric("Price-to-Book", 3)], peers
    )
    stats = {item.metric_name: item for item in result["statistics"]}
    assert stats["Trailing P/E"].observation_count == 2
    assert stats["Price-to-Book"].status == "unavailable"
    assert stats["Price-to-Book"].observation_count == 1


def test_statistics_are_deterministic_for_same_input():
    target = [multiple_metric("Trailing P/E", 20)]
    peers = peers_for_metric("Trailing P/E", [1, 2])
    first = calculate_peer_statistics(target, peers)
    second = calculate_peer_statistics(target, peers)
    assert first == second


def valuation_target(include_cash_debt=True, shares=100.0):
    metrics = [
        multiple_metric("Net income", 100),
        multiple_metric("Revenue", 500),
        multiple_metric("Book value/equity", 400),
        multiple_metric("EBITDA", 150),
        multiple_metric("Shares outstanding", shares),
    ]
    if include_cash_debt:
        metrics.extend([multiple_metric("Cash", 50), multiple_metric("Total debt", 20)])
    return metrics


def stat(name, q1=10.0, median=12.0, q3=14.0, basis="original", **kwargs):
    return PeerStatistics(
        metric_name=name, status="available", observation_count=3,
        currency="USD", reporting_period="2025-12-31", period_type="annual",
        first_quartile=q1, median=median, third_quartile=q3,
        valuation_basis=basis, outlier_excluded_first_quartile=kwargs.get("oq1"),
        outlier_excluded_median=kwargs.get("omedian"), outlier_excluded_third_quartile=kwargs.get("oq3"),
    )


def test_pe_ps_pb_ranges_and_per_share_values():
    result = calculate_implied_valuations(
        valuation_target(),
        [stat("Trailing P/E"), stat("Price-to-Sales"), stat("Price-to-Book")],
    )
    values = {item.metric_name: item for item in result["valuations"]}
    assert values["Trailing P/E"].lower_value == 1000
    assert values["Trailing P/E"].central_value == 1200
    assert values["Trailing P/E"].upper_value == 1400
    assert values["Trailing P/E"].central_value_per_share == 12
    assert values["Price-to-Sales"].central_value == 6000
    assert values["Price-to-Book"].central_value == 4800
    assert values["Trailing P/E"].formula == "target metric × peer multiple"


def test_ev_ebitda_calculates_enterprise_and_equity_bridge():
    result = calculate_implied_valuations(valuation_target(), [stat("EV/EBITDA")])
    item = result["valuations"][0]
    assert item.implied_enterprise_value == 1800
    assert item.implied_equity_value == 1830
    assert item.central_value == 1830
    assert item.central_value_per_share == 18.3
    assert item.inputs == {"cash": 50, "debt": 20, "shares_outstanding": 100}


def test_outlier_excluded_basis_is_used_and_original_range_preserved():
    item = calculate_implied_valuations(
        valuation_target(), [stat("Trailing P/E", q1=10, median=12, q3=14, basis="outlier_excluded", oq1=8, omedian=9, oq3=11)]
    )["valuations"][0]
    assert item.valuation_basis == "outlier_excluded"
    assert item.central_value == 900
    assert item.original_range["central"] == 1200
    assert item.outlier_excluded_range["central"] == 900


@pytest.mark.parametrize("missing", ["Net income", "Revenue", "Book value/equity", "EBITDA"])
def test_missing_required_target_inputs_are_unavailable(missing):
    metrics = [item for item in valuation_target() if item.name != missing]
    method = {"Net income": "Trailing P/E", "Revenue": "Price-to-Sales", "Book value/equity": "Price-to-Book", "EBITDA": "EV/EBITDA"}[missing]
    item = calculate_implied_valuations(metrics, [stat(method)])["valuations"][0]
    assert item.status == "unavailable"
    assert item.implied_equity_value is None


def test_ev_missing_cash_or_debt_does_not_assume_zero():
    item = calculate_implied_valuations(valuation_target(include_cash_debt=False), [stat("EV/EBITDA")])["valuations"][0]
    assert item.status == "unavailable"
    assert any("unavailable" in limitation for limitation in item.limitations)


def test_negative_zero_and_insufficient_inputs_are_rejected():
    negative = [item.model_copy(update={"value": -1}) if item.name == "Net income" else item for item in valuation_target()]
    zero = [item.model_copy(update={"value": 0}) if item.name == "Revenue" else item for item in valuation_target()]
    assert calculate_implied_valuations(negative, [stat("Trailing P/E")])["valuations"][0].status == "unavailable"
    assert calculate_implied_valuations(zero, [stat("Price-to-Sales")])["valuations"][0].status == "unavailable"
    insufficient = stat("Trailing P/E", q1=None, median=None, q3=None)
    insufficient = insufficient.model_copy(update={"status": "unavailable", "observation_count": 1})
    assert calculate_implied_valuations(valuation_target(), [insufficient])["valuations"][0].status == "unavailable"


def test_invalid_statistics_and_currency_period_metadata_are_preserved():
    invalid = stat("Trailing P/E", q1=float("nan")) if False else stat("Trailing P/E", q1=None)
    invalid = invalid.model_copy(update={"status": "invalid"})
    item = calculate_implied_valuations(valuation_target(), [invalid])["valuations"][0]
    assert item.status == "unavailable"
    assert item.currency == "USD"
    assert item.reporting_period == "2025-12-31"
