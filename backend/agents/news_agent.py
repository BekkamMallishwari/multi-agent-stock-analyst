from datetime import datetime, timedelta, timezone
import re
from typing import Any

from agents.evidence import evidence_from_snapshot, evidence_from_source
from agents.models import AgentFinding


_POSITIVE = {
    "beat", "beats", "growth", "grows", "gain", "gains", "profit", "profits",
    "record", "upgrade", "upgraded", "surge", "surges", "strong", "raises",
    "raised", "approval", "approved", "positive",
}
_NEGATIVE = {
    "miss", "misses", "decline", "declines", "loss", "losses", "cut", "cuts",
    "downgrade", "downgraded", "drop", "drops", "weak", "lawsuit", "recall",
    "layoff", "layoffs", "negative", "probe", "investigation",
}


def _sentiment(title: str) -> str:
    words = set(re.findall(r"[a-z]+", title.lower()))
    positive = len(words & _POSITIVE)
    negative = len(words & _NEGATIVE)
    if positive > negative:
        return "positive"
    if negative > positive:
        return "negative"
    return "unknown" if not words else "neutral"


def analyze(snapshot: dict[str, Any]) -> dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=90)
    articles = []
    for item in snapshot.get("news", []):
        published_at = item.get("published_at")
        if isinstance(published_at, str):
            try:
                published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            except ValueError:
                published = None
            if published is not None:
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                if published < cutoff:
                    continue
        title = item.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        articles.append(
            {
                "title": title,
                "summary": title,
                "publisher": item.get("publisher"),
                "url": item.get("url"),
                "published_at": published_at,
                "sentiment": _sentiment(title),
            }
        )

    snapshot_evidence = evidence_from_snapshot(snapshot)
    findings = []
    for index, article in enumerate(articles[:20]):
        article_evidence = [
            evidence_from_source(
                source_id=f"{snapshot.get('ticker', 'unknown')}:news:{index}",
                url=article["url"],
                provider=next((item.provider for item in snapshot_evidence if item.provider), None),
                retrieved_at=next((item.retrieved_at for item in snapshot_evidence if item.retrieved_at), None),
            )
        ] if article.get("url") else snapshot_evidence
        findings.append(
            AgentFinding(
                claim=article["title"],
                interpretation=article["summary"],
                evidence=article_evidence,
                limitations=["Sentiment is based on headline keywords only."],
            ).model_dump(mode="json")
        )

    return {
        "availability": "available" if articles else "unavailable",
        "articles": articles[:20],
        "method": "Sentiment is a simple headline keyword classification, not an AI judgment.",
        "note": "Headline text is used as the summary; no article content was inferred.",
        "findings": findings,
    }
