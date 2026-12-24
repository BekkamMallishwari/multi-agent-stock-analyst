import json

from agents import supervisor


def state() -> dict:
    evidence = [{"source_id": "source", "url": "https://example.com/source", "retrieved_at": "2026-01-01T00:00:00Z"}]
    return {
        "snapshot": {"ticker": "TEST", "company_info": {"name": "Test Company"}},
        "results": {
            "fundamental": {"findings": [{"claim": "Revenue growth", "value": 10, "evidence": evidence}]},
            "technical": {"findings": []},
            "news": {"findings": []},
            "risk": {"findings": []},
        },
        "agent_statuses": {agent: {"status": "succeeded", "attempts": 1} for agent in ("fundamental", "technical", "news", "risk")},
        "cross_agent_analysis": {"agreements": [], "disagreements": [], "compatible_signals": [], "unresolved_signals": []},
    }


def valid_response() -> str:
    return json.dumps({
        "summary": "Revenue growth is reported in the supplied evidence.",
        "key_findings": [{
            "claim": "Revenue growth is reported",
            "kind": "fact",
            "finding_ids": ["fundamental:finding:0"],
            "evidence_ids": ["fundamental:finding:0:evidence:0"],
        }],
        "uncertainties": [],
        "conflicts": [],
        "limitations": [],
    })


def test_valid_grounded_output_is_accepted(monkeypatch) -> None:
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: valid_response())

    result = supervisor._generate_grounded_report(state())

    assert result["report_status"] == "ai_summary_available"
    assert result["ai_summary"] == "Revenue growth is reported in the supplied evidence."
    assert result["report_generation"]["validated"] is True


def test_invalid_json_uses_deterministic_fallback(monkeypatch) -> None:
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "not json")

    result = supervisor._generate_grounded_report(state())

    assert result["report_status"] == "deterministic_fallback"
    assert result["ai_summary"] is None
    assert result["report_generation"]["validated"] is False


def test_unknown_finding_and_evidence_references_are_rejected(monkeypatch) -> None:
    response = json.loads(valid_response())
    response["key_findings"][0]["finding_ids"] = ["unknown:finding:0"]
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: json.dumps(response))
    assert supervisor._generate_grounded_report(state())["report_status"] == "deterministic_fallback"

    response = json.loads(valid_response())
    response["key_findings"][0]["evidence_ids"] = ["unknown:evidence"]
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: json.dumps(response))
    assert supervisor._generate_grounded_report(state())["report_status"] == "deterministic_fallback"


def test_unsupported_claim_and_missing_evidence_are_rejected(monkeypatch) -> None:
    response = json.loads(valid_response())
    response["key_findings"][0]["claim"] = "Guaranteed investment outcome"
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: json.dumps(response))
    assert supervisor._generate_grounded_report(state())["report_status"] == "deterministic_fallback"

    response = json.loads(valid_response())
    response["key_findings"][0]["evidence_ids"] = []
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: json.dumps(response))
    assert supervisor._generate_grounded_report(state())["report_status"] == "deterministic_fallback"


def test_gemini_timeout_or_unavailability_uses_fallback(monkeypatch) -> None:
    def fail(prompt: str) -> str:
        raise TimeoutError("provider timeout")

    monkeypatch.setattr(supervisor, "generate_response", fail)

    result = supervisor._generate_grounded_report(state())

    assert result["report_status"] == "deterministic_fallback"
    assert result["consolidated_report"].startswith("Stock research:")
