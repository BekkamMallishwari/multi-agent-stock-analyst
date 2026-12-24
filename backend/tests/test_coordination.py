import pytest
from pydantic import ValidationError

from agents.coordination import analyze_cross_agent_findings
from agents.models import SupportingFindingReference


def finding(claim: str, value, url: str | None = "https://example.com/evidence") -> dict:
    return {
        "claim": claim,
        "value": value,
        "evidence": [{"source_id": "source-1", "url": url}] if url else [],
    }


def statuses(*failed: str) -> dict[str, dict[str, str]]:
    return {
        agent: {"status": "failed" if agent in failed else "succeeded"}
        for agent in ("fundamental", "technical", "news", "risk")
    }


def test_detects_agreement_with_supporting_finding_references() -> None:
    result = analyze_cross_agent_findings(
        {
            "fundamental": {"findings": [finding("Revenue growth", 10)]},
            "technical": {"findings": [finding("Revenue growth", 10)]},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        statuses(),
    )

    assert len(result.agreements) == 1
    assert {ref.agent_name for ref in result.agreements[0].supporting_findings} == {"fundamental", "technical"}
    assert result.agreements[0].supporting_findings[0].evidence[0].url == "https://example.com/evidence"


def test_detects_genuine_contradiction_for_same_claim() -> None:
    result = analyze_cross_agent_findings(
        {
            "fundamental": {"findings": [finding("Profit margin", 10)]},
            "technical": {"findings": [finding("Profit margin", -10)]},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        statuses(),
    )

    assert len(result.disagreements) == 1
    assert len(result.disagreements[0].conflicting_findings) == 2


def test_distinguishes_compatible_different_directional_signals() -> None:
    result = analyze_cross_agent_findings(
        {
            "fundamental": {"findings": [finding("Earnings growth", 10)]},
            "technical": {"findings": [finding("Price momentum", 5)]},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        statuses(),
    )

    assert len(result.compatible_signals) == 1
    assert not result.disagreements


def test_missing_evidence_is_unresolved_not_agreement_or_conflict() -> None:
    result = analyze_cross_agent_findings(
        {
            "fundamental": {"findings": [finding("Revenue", 10, None)]},
            "technical": {"findings": [finding("Revenue", 10, None)]},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        statuses(),
    )

    assert not result.agreements
    assert any(item.topic == "revenue" for item in result.unresolved_signals)


def test_failed_agent_and_empty_findings_are_explicitly_unresolved() -> None:
    result = analyze_cross_agent_findings(
        {
            "fundamental": None,
            "technical": {"findings": []},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        statuses("fundamental"),
    )

    assert any(item.topic == "fundamental" and item.missing_agents == ["fundamental"] for item in result.unresolved_signals)
    assert sum(item.topic == agent for item in result.unresolved_signals for agent in ("technical", "news", "risk")) >= 3


def test_supporting_finding_reference_validation() -> None:
    with pytest.raises(ValidationError):
        SupportingFindingReference(agent_name="technical", finding_index=-1, claim="RSI")
