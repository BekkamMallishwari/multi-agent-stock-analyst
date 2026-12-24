"""Typed internal contracts for agent execution and evidence.

These models are intentionally separate from the public API schemas.  Existing
agents can continue returning their legacy dictionaries while adapters provide
an incremental, validated representation for future orchestration work.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


AgentStatus = Literal["succeeded", "partial", "failed"]
FailureCategory = Literal["TRANSIENT", "PERMANENT", "TIMEOUT", "INVALID_DATA", "UNKNOWN"]


class ConfidenceMetadata(BaseModel):
    """Optional confidence and uncertainty metadata for a finding."""

    score: float | None = Field(default=None, ge=0, le=1)
    label: Literal["high", "medium", "low", "unknown"] = "unknown"
    rationale: str | None = None


class UncertaintyMetadata(BaseModel):
    """Describes why an observation may be incomplete or uncertain."""

    reasons: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class EvidenceReference(BaseModel):
    """A reference to source material supporting an agent finding."""

    model_config = ConfigDict(str_strip_whitespace=True)

    source_id: str | None = None
    url: str | None = None
    provider: str | None = None
    retrieved_at: str | None = None
    locator: str | None = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is not None and not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("Evidence URL must use http or https.")
        return value


class AgentFinding(BaseModel):
    """A claim or observation produced by an analysis agent."""

    model_config = ConfigDict(str_strip_whitespace=True)

    claim: str = Field(min_length=1)
    value: Any | None = None
    unit: str | None = None
    interpretation: str | None = None
    confidence: ConfidenceMetadata | None = None
    evidence: list[EvidenceReference] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    uncertainty: UncertaintyMetadata | None = None


class AgentFailureDetails(BaseModel):
    """Safe, non-secret details about an agent failure."""

    agent_name: str = Field(min_length=1)
    category: FailureCategory
    error_type: str = Field(min_length=1)
    message: str | None = None
    retryable: bool = False
    attempt: int = Field(ge=1)
    retry_allowed: bool = False


class AgentInputContext(BaseModel):
    """Validated context passed to an internal agent adapter."""

    ticker: str = Field(min_length=1, max_length=20)
    snapshot: dict[str, Any] = Field(default_factory=dict)
    source_information: dict[str, Any] = Field(default_factory=dict)
    prior_results: dict[str, dict[str, Any] | None] = Field(default_factory=dict)


class AgentExecutionResult(BaseModel):
    """Typed internal result while retaining the legacy result for compatibility."""

    agent_name: str = Field(min_length=1)
    status: AgentStatus
    attempts: int = Field(ge=0)
    findings: list[AgentFinding] = Field(default_factory=list)
    failure: AgentFailureDetails | None = None
    legacy_result: dict[str, Any] | None = None


class SupportingFindingReference(BaseModel):
    """Stable reference to a finding from one agent's result."""

    agent_name: str = Field(min_length=1)
    finding_index: int = Field(ge=0)
    claim: str = Field(min_length=1)
    evidence: list[EvidenceReference] = Field(default_factory=list)


class CrossAgentAgreement(BaseModel):
    topic: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    supporting_findings: list[SupportingFindingReference] = Field(min_length=2)


class CrossAgentDisagreement(BaseModel):
    topic: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    conflicting_findings: list[SupportingFindingReference] = Field(min_length=2)


class CompatibleSignal(BaseModel):
    topic: str = Field(min_length=1)
    explanation: str = Field(min_length=1)
    supporting_findings: list[SupportingFindingReference] = Field(min_length=2)


class UnresolvedSignal(BaseModel):
    topic: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    missing_agents: list[str] = Field(default_factory=list)
    supporting_findings: list[SupportingFindingReference] = Field(default_factory=list)


class CrossAgentAnalysis(BaseModel):
    agreements: list[CrossAgentAgreement] = Field(default_factory=list)
    disagreements: list[CrossAgentDisagreement] = Field(default_factory=list)
    compatible_signals: list[CompatibleSignal] = Field(default_factory=list)
    unresolved_signals: list[UnresolvedSignal] = Field(default_factory=list)


class GroundedFinding(BaseModel):
    claim: str = Field(min_length=1)
    kind: Literal["fact", "interpretation"]
    finding_ids: list[str] = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class GroundedGeminiReport(BaseModel):
    summary: str = Field(min_length=1)
    key_findings: list[GroundedFinding] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _finding(
    claim: str,
    *,
    value: Any = None,
    unit: str | None = None,
    limitations: list[str] | None = None,
    evidence: list[EvidenceReference] | None = None,
) -> AgentFinding:
    return AgentFinding(
        claim=claim,
        value=value,
        unit=unit,
        limitations=limitations or [],
        evidence=evidence or [],
    )


def adapt_legacy_result(
    agent_name: str,
    result: dict[str, Any] | None,
    *,
    status: AgentStatus | None = None,
    attempts: int = 1,
    context: AgentInputContext | None = None,
    failure: AgentFailureDetails | None = None,
) -> AgentExecutionResult:
    """Convert an existing agent dictionary without changing its contents.

    The conversion is deliberately conservative: it creates straightforward
    findings from known legacy fields and keeps the complete original result in
    ``legacy_result`` for existing persistence and API adapters.
    """

    if result is None:
        return AgentExecutionResult(
            agent_name=agent_name,
            status=status or "failed",
            attempts=attempts,
            failure=failure,
        )

    availability = result.get("availability")
    resolved_status: AgentStatus = status or ("partial" if availability in {"partial", "unavailable"} else "succeeded")
    evidence = build_evidence_references(context) if context else []
    findings: list[AgentFinding] = []

    if isinstance(result.get("metrics"), dict):
        for name, value in result["metrics"].items():
            findings.append(_finding(name, value=value, evidence=evidence))
    if isinstance(result.get("calculated_indicators"), dict):
        for name, value in result["calculated_indicators"].items():
            findings.append(_finding(name, value=value, evidence=evidence))
    if result.get("interpretation"):
        findings.append(AgentFinding(claim="Agent interpretation", interpretation=str(result["interpretation"]), evidence=evidence))
    for key in ("risk_factors", "uncertainty", "conflicting_findings"):
        for item in result.get(key, []) if isinstance(result.get(key), list) else []:
            findings.append(AgentFinding(claim=str(item), evidence=evidence))
    for article in result.get("articles", []) if isinstance(result.get("articles"), list) else []:
        if isinstance(article, dict) and article.get("title"):
            findings.append(AgentFinding(claim=str(article["title"]), interpretation=article.get("summary"), evidence=[EvidenceReference(url=article["url"]) ] if article.get("url") else evidence))

    return AgentExecutionResult(
        agent_name=agent_name,
        status=resolved_status,
        attempts=attempts,
        findings=findings,
        failure=failure,
        legacy_result=result,
    )


def build_evidence_references(context: AgentInputContext | None) -> list[EvidenceReference]:
    """Build validated references from the existing snapshot source metadata."""

    if context is None:
        return []
    source = context.source_information
    urls = source.get("source_urls", []) if isinstance(source.get("source_urls", []), list) else []
    return [
        EvidenceReference(
            source_id=f"{context.ticker}:source:{index}",
            url=url,
            provider=source.get("provider"),
            retrieved_at=source.get("retrieved_at"),
        )
        for index, url in enumerate(urls)
        if isinstance(url, str)
    ]
