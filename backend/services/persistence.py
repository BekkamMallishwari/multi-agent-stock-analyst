from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from database import (
    AgentFindingRecord,
    AgentResult,
    CrossAgentAnalysisRecord,
    FindingEvidence,
    ResearchReport,
    ResearchTask,
    SourceDocument,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def save_research(
    session: Session,
    snapshot: dict[str, Any],
    state: dict[str, Any],
    response: dict[str, Any],
    user_id: int | None = None,
    dcf_result: dict[str, Any] | None = None,
    comparable_result: dict[str, Any] | None = None,
) -> ResearchTask:
    task = ResearchTask(
        ticker=snapshot["ticker"],
        user_id=user_id,
        status=response["report_status"],
        completed_at=_now(),
    )
    session.add(task)
    session.flush()

    results = state.get("results", {})
    for agent_name, status in state.get("agent_statuses", {}).items():
        session.add(
            AgentResult(
                research_task_id=task.id,
                agent_name=agent_name,
                status=status["status"],
                attempts=status["attempts"],
                result=results.get(agent_name),
            )
        )

    source_info = snapshot["source_information"]
    source_urls: set[str] = set()
    source_documents: dict[str, SourceDocument] = {}
    for url in source_info.get("source_urls", []):
        source_urls.add(url)
        document = SourceDocument(
                research_task_id=task.id,
                url=url,
                retrieved_at=source_info["retrieved_at"],
                metadata_json={"provider": source_info.get("provider"), "warnings": source_info.get("warnings", [])},
            )
        session.add(document)
        source_documents[url] = document
    for article in snapshot.get("news", []):
        if article.get("url") and article["url"] not in source_urls:
            source_urls.add(article["url"])
            document = SourceDocument(
                    research_task_id=task.id,
                    title=article.get("title"),
                    url=article["url"],
                    publisher=article.get("publisher"),
                    published_at=article.get("published_at"),
                    retrieved_at=source_info["retrieved_at"],
                    metadata_json={"provider": source_info.get("provider")},
                )
            session.add(document)
            source_documents[article["url"]] = document

    session.flush()

    for agent_name, status in state.get("agent_statuses", {}).items():
        agent_result = session.scalar(
            select(AgentResult).where(
                AgentResult.research_task_id == task.id,
                AgentResult.agent_name == agent_name,
            )
        )
        if agent_result is None:
            continue
        failure = state.get("failures", {}).get(agent_name)
        if failure:
            agent_result.failure_category = failure.get("category")
            agent_result.failure_details = failure
        legacy = results.get(agent_name) or {}
        for index, finding in enumerate(legacy.get("findings", [])):
            stable_id = f"{agent_name}:finding:{index}"
            record = AgentFindingRecord(
                research_task_id=task.id,
                agent_result_id=agent_result.id,
                stable_id=stable_id,
                claim=finding.get("claim", "Unnamed finding"),
                kind=finding.get("kind"),
                value_json=finding.get("value"),
                unit=finding.get("unit"),
                interpretation=finding.get("interpretation"),
                confidence_json=finding.get("confidence"),
                limitations=finding.get("limitations", []),
                uncertainty_json=finding.get("uncertainty"),
            )
            session.add(record)
            session.flush()
            for evidence_index, reference in enumerate(finding.get("evidence", [])):
                url = reference.get("url")
                session.add(FindingEvidence(
                    finding_id=record.id,
                    stable_id=f"{stable_id}:evidence:{evidence_index}",
                    source_document_id=source_documents.get(url).id if url in source_documents else None,
                    url=url,
                    provider=reference.get("provider"),
                    retrieved_at=reference.get("retrieved_at"),
                    locator=reference.get("locator"),
                ))

    coordination = state.get("cross_agent_analysis")
    if coordination is not None:
        session.add(CrossAgentAnalysisRecord(
            research_task_id=task.id,
            agreements=coordination.get("agreements", []),
            disagreements=coordination.get("disagreements", []),
            compatible_signals=coordination.get("compatible_signals", []),
            unresolved_signals=coordination.get("unresolved_signals", []),
        ))

    session.add(
        ResearchReport(
            research_task_id=task.id,
            consolidated_report=response["consolidated_report"],
            ai_summary=response.get("ai_summary"),
            report_status=response["report_status"],
            response_json=response,
            validation_status=(
                "validated"
                if (state.get("report_generation") or {}).get("validated") is True
                else "fallback"
                if state.get("report_generation") is not None
                else None
            ),
            validation_warnings=(state.get("report_generation") or {}).get("warnings", []),
            validation_metadata=state.get("report_generation"),
            dcf_json=dcf_result,
            comparable_json=comparable_result,
        )
    )
    session.commit()
    session.refresh(task)
    return task
