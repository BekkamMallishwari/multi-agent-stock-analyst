"""Deterministic cross-agent comparison over structured findings."""

import re
from collections import defaultdict
from numbers import Real
from typing import Any

from agents.models import (
    AgentFinding,
    CompatibleSignal,
    CrossAgentAgreement,
    CrossAgentAnalysis,
    CrossAgentDisagreement,
    SupportingFindingReference,
    UnresolvedSignal,
)


def _topic(claim: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", claim.lower()).strip()


def _reference(agent: str, index: int, finding: AgentFinding) -> SupportingFindingReference:
    return SupportingFindingReference(
        agent_name=agent,
        finding_index=index,
        claim=finding.claim,
        evidence=finding.evidence,
    )


def _polarity(finding: AgentFinding) -> int:
    text = f"{finding.claim} {finding.interpretation or ''}".lower()
    if any(word in text for word in ("positive", "growth", "strong", "gain", "profit", "upgrade")):
        return 1
    if any(word in text for word in ("negative", "decline", "weak", "loss", "drop", "downgrade")):
        return -1
    if isinstance(finding.value, Real) and not isinstance(finding.value, bool):
        return 1 if finding.value > 0 else -1 if finding.value < 0 else 0
    return 0


def analyze_cross_agent_findings(
    results: dict[str, dict[str, Any] | None],
    statuses: dict[str, dict[str, Any]] | None = None,
) -> CrossAgentAnalysis:
    """Compare only emitted findings; missing evidence is never treated as agreement."""

    statuses = statuses or {}
    all_findings: dict[str, list[tuple[int, AgentFinding]]] = {}
    unresolved: list[UnresolvedSignal] = []
    for agent in ("fundamental", "technical", "news", "risk"):
        result = results.get(agent)
        if result is None or statuses.get(agent, {}).get("status") == "failed":
            unresolved.append(UnresolvedSignal(topic=agent, reason="Agent failed; its contribution is unavailable.", missing_agents=[agent]))
            continue
        parsed: list[tuple[int, AgentFinding]] = []
        for index, raw in enumerate(result.get("findings", [])):
            try:
                parsed.append((index, AgentFinding.model_validate(raw)))
            except Exception:
                continue
        all_findings[agent] = parsed
        if not parsed:
            unresolved.append(UnresolvedSignal(topic=agent, reason="No structured findings were available.", missing_agents=[agent]))

    groups: dict[str, list[tuple[str, int, AgentFinding]]] = defaultdict(list)
    for agent, findings in all_findings.items():
        for index, finding in findings:
            groups[_topic(finding.claim)].append((agent, index, finding))

    agreements: list[CrossAgentAgreement] = []
    disagreements: list[CrossAgentDisagreement] = []
    compatible_signals: list[CompatibleSignal] = []
    for topic, group in groups.items():
        agents = {item[0] for item in group}
        if len(agents) < 2:
            continue
        refs = [_reference(agent, index, finding) for agent, index, finding in group]
        if not all(reference.evidence for reference in refs):
            unresolved.append(UnresolvedSignal(topic=topic, reason="Findings shared a topic but lacked supporting evidence.", supporting_findings=refs))
            continue
        values = [finding.value for _, _, finding in group]
        numeric = [value for value in values if isinstance(value, Real) and not isinstance(value, bool)]
        if numeric and any(value < 0 for value in numeric) and any(value > 0 for value in numeric):
            disagreements.append(CrossAgentDisagreement(topic=topic, explanation="Agents reported opposite signed values for the same claim.", conflicting_findings=refs))
        elif len({str(value) for value in values}) == 1 or len({_polarity(finding) for _, _, finding in group}) == 1:
            agreements.append(CrossAgentAgreement(topic=topic, explanation="Agents reported the same or directionally consistent claim.", supporting_findings=refs))

    # Different claims with the same explicit polarity are compatible signals,
    # not factual agreement and not contradictions.
    positive: list[tuple[str, int, AgentFinding]] = []
    negative: list[tuple[str, int, AgentFinding]] = []
    for agent, findings in all_findings.items():
        for index, finding in findings:
            (positive if _polarity(finding) > 0 else negative if _polarity(finding) < 0 else []).append((agent, index, finding))
    for signal_group, label in ((positive, "positive"), (negative, "negative")):
        if len({item[0] for item in signal_group}) >= 2 and len({_topic(item[2].claim) for item in signal_group}) >= 2:
            refs = [_reference(agent, index, finding) for agent, index, finding in signal_group]
            if all(reference.evidence for reference in refs):
                compatible_signals.append(CompatibleSignal(topic=label, explanation="Agents provided different findings with a consistent direction; this is not a factual identity.", supporting_findings=refs))
            else:
                unresolved.append(UnresolvedSignal(topic=label, reason="Compatible directional signals lacked complete supporting evidence.", supporting_findings=refs))

    return CrossAgentAnalysis(
        agreements=agreements,
        disagreements=disagreements,
        compatible_signals=compatible_signals,
        unresolved_signals=unresolved,
    )
