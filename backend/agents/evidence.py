"""Reusable evidence construction and validation helpers."""

from typing import Any

from .models import AgentInputContext, EvidenceReference


def evidence_from_source(
    *,
    source_id: str,
    url: str | None = None,
    provider: str | None = None,
    retrieved_at: str | None = None,
    locator: str | None = None,
) -> EvidenceReference:
    """Create one validated source reference."""

    return EvidenceReference(
        source_id=source_id,
        url=url,
        provider=provider,
        retrieved_at=retrieved_at,
        locator=locator,
    )


def evidence_from_snapshot(snapshot: dict[str, Any]) -> list[EvidenceReference]:
    """Create references from the existing snapshot source information."""

    context = AgentInputContext(
        ticker=str(snapshot.get("ticker") or "UNKNOWN"),
        snapshot=snapshot,
        source_information=snapshot.get("source_information", {}),
    )
    from .models import build_evidence_references

    return build_evidence_references(context)


def validate_evidence_references(references: list[EvidenceReference]) -> list[EvidenceReference]:
    """Validate and de-duplicate evidence references while preserving order."""

    unique: list[EvidenceReference] = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for reference in references:
        key = (reference.url or reference.source_id, reference.url, reference.locator)
        if key not in seen:
            seen.add(key)
            unique.append(reference)
    return unique
