from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from database import AgentResult, ResearchReport, ResearchTask, SourceDocument


def _now() -> datetime:
    return datetime.now(timezone.utc)


def save_research(
    session: Session,
    snapshot: dict[str, Any],
    state: dict[str, Any],
    response: dict[str, Any],
    user_id: int | None = None,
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
    for url in source_info.get("source_urls", []):
        source_urls.add(url)
        session.add(
            SourceDocument(
                research_task_id=task.id,
                url=url,
                retrieved_at=source_info["retrieved_at"],
                metadata_json={"provider": source_info.get("provider"), "warnings": source_info.get("warnings", [])},
            )
        )
    for article in snapshot.get("news", []):
        if article.get("url") and article["url"] not in source_urls:
            source_urls.add(article["url"])
            session.add(
                SourceDocument(
                    research_task_id=task.id,
                    title=article.get("title"),
                    url=article["url"],
                    publisher=article.get("publisher"),
                    published_at=article.get("published_at"),
                    retrieved_at=source_info["retrieved_at"],
                    metadata_json={"provider": source_info.get("provider")},
                )
            )

    session.add(
        ResearchReport(
            research_task_id=task.id,
            consolidated_report=response["consolidated_report"],
            ai_summary=response.get("ai_summary"),
            report_status=response["report_status"],
            response_json=response,
        )
    )
    session.commit()
    session.refresh(task)
    return task
