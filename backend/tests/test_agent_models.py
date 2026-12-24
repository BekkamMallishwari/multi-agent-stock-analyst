import pytest
from pydantic import ValidationError

from agents.evidence import evidence_from_snapshot, validate_evidence_references
from agents.models import (
    AgentFinding,
    AgentInputContext,
    EvidenceReference,
    adapt_legacy_result,
)
from agents import fundamental_agent, news_agent, technical_agent


def test_finding_supports_optional_value_metadata_and_evidence() -> None:
    finding = AgentFinding(
        claim="Revenue is available",
        value=100.5,
        unit="USD",
        interpretation="Reported by the provider.",
        evidence=[EvidenceReference(source_id="financials", url="https://example.com/source")],
        limitations=["The latest filing may be delayed."],
    )

    assert finding.value == 100.5
    assert finding.unit == "USD"
    assert finding.evidence[0].source_id == "financials"


def test_validation_rejects_invalid_confidence_and_url() -> None:
    with pytest.raises(ValidationError):
        AgentFinding(claim="Invalid", confidence={"score": 1.1})
    with pytest.raises(ValidationError):
        EvidenceReference(url="javascript:alert(1)")


def test_evidence_helpers_build_and_deduplicate_snapshot_sources() -> None:
    snapshot = {
        "ticker": "TEST",
        "source_information": {
            "provider": "Test provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "source_urls": ["https://example.com/source", "https://example.com/source"],
        },
    }
    references = evidence_from_snapshot(snapshot)
    unique = validate_evidence_references(references)

    assert len(references) == 2
    assert len(unique) == 1
    assert unique[0].provider == "Test provider"


def test_legacy_dictionary_conversion_preserves_result_and_creates_findings() -> None:
    context = AgentInputContext(
        ticker="TEST",
        source_information={
            "provider": "Test provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "source_urls": ["https://example.com/source"],
        },
    )
    legacy = {
        "availability": "partial",
        "calculated_indicators": {"rsi_14": 55.0},
        "interpretation": "Trend is mixed.",
        "uncertainty": ["Limited history."],
    }

    result = adapt_legacy_result("technical", legacy, attempts=2, context=context)

    assert result.status == "partial"
    assert result.attempts == 2
    assert result.legacy_result == legacy
    assert any(f.claim == "rsi_14" and f.value == 55.0 for f in result.findings)
    assert all(f.evidence for f in result.findings)


def test_failed_legacy_conversion_can_represent_failure_without_result() -> None:
    result = adapt_legacy_result("news", None, status="failed", attempts=2)

    assert result.status == "failed"
    assert result.legacy_result is None
    assert result.findings == []


def test_fundamental_agent_adds_findings_without_removing_legacy_keys() -> None:
    result = fundamental_agent.analyze({
        "financial_data": {"totalRevenue": 100.0},
        "source_information": {
            "provider": "Provider",
            "retrieved_at": "2026-01-01T00:00:00Z",
            "source_urls": ["https://example.com/financials"],
        },
    })

    assert result["metrics"]["Revenue"] == 100.0
    assert result["findings"][0]["claim"] == "Revenue"
    assert result["findings"][0]["evidence"][0]["url"] == "https://example.com/financials"


def test_technical_agent_maps_calculated_indicators_and_handles_missing_evidence() -> None:
    result = technical_agent.analyze({
        "prices": [
            {"date": "2026-01-01", "close": 10.0, "adj_close": 10.0},
            {"date": "2026-01-02", "close": 11.0, "adj_close": 11.0},
        ],
        "source_information": {"provider": "Provider", "retrieved_at": "2026-01-01T00:00:00Z", "source_urls": []},
    })

    assert result["calculated_indicators"]["latest_close"] == 11.0
    assert result["findings"][0]["claim"] == "latest_close"
    assert result["findings"][0]["evidence"] == []
    assert result["findings"][0]["limitations"]


def test_news_agent_attaches_article_url_and_preserves_headline_output() -> None:
    result = news_agent.analyze({
        "ticker": "TEST",
        "news": [{
            "title": "Company reports growth",
            "publisher": "Example",
            "url": "https://example.com/news",
            "published_at": "2026-12-20T12:00:00Z",
        }],
        "source_information": {"provider": "Provider", "retrieved_at": "2026-12-24T00:00:00Z", "source_urls": []},
    })

    assert result["articles"][0]["title"] == "Company reports growth"
    assert result["findings"][0]["claim"] == "Company reports growth"
    assert result["findings"][0]["evidence"][0]["url"] == "https://example.com/news"
