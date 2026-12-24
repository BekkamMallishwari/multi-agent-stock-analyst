from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import main
from agents import supervisor
from database import AgentResult, Base, ResearchTask


def snapshot() -> dict:
    now = datetime.now(timezone.utc)
    return {
        "ticker": "TEST",
        "company_info": {"ticker": "TEST", "name": "Persisted Company"},
        "prices": [
            {"date": (now - timedelta(days=1)).isoformat(), "close": 10.0, "adj_close": 10.0},
            {"date": now.isoformat(), "close": 11.0, "adj_close": 11.0},
        ],
        "financial_data": {"totalRevenue": 100.0, "income_statement": {}, "balance_sheet": {}, "cash_flow": {}},
        "news": [{"title": "Company update", "publisher": "Example", "url": "https://example.com/news", "published_at": now.isoformat()}],
        "source_information": {"provider": "Test provider", "retrieved_at": now.isoformat(), "source_urls": ["https://example.com/source"], "warnings": ["test warning"]},
    }


def test_database_initialization_and_isolation(tmp_path) -> None:
    first = create_engine(f"sqlite:///{tmp_path / 'first.db'}")
    Base.metadata.create_all(first)
    assert {table.name for table in Base.metadata.sorted_tables} == {
        "users", "research_tasks", "agent_results", "source_documents", "research_reports", "saved_stocks"
    }
    first.dispose()

    second = create_engine(f"sqlite:///{tmp_path / 'second.db'}")
    Base.metadata.create_all(second)
    with sessionmaker(bind=second)() as session:
        assert session.scalars(select(ResearchTask)).all() == []
    second.dispose()


def test_research_persistence_history_report_and_delete(monkeypatch, tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'research.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with session_factory() as session:
            yield session

    main.app.dependency_overrides[main.get_db] = override_db
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: snapshot())
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "Persisted summary")
    try:
        with TestClient(main.app) as client:
            client.post("/api/auth/register", json={"name": "Researcher", "email": "researcher@example.com", "password": "password one"})
            token = client.post("/api/auth/login", json={"email": "researcher@example.com", "password": "password one"}).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            created = client.post("/api/research", json={"ticker": "TEST"}, headers=headers)
            assert created.status_code == 200

            with session_factory() as session:
                task = session.scalar(select(ResearchTask))
                assert task is not None
                assert task.ticker == "TEST"
                assert len(task.agent_results) == 4
                assert session.scalars(select(AgentResult)).all()
                report_id = task.id

            history = client.get("/api/research/history", headers=headers)
            assert history.status_code == 200
            assert history.json()["items"][0]["ticker"] == "TEST"
            assert history.json()["items"][0]["company_name"] == "Persisted Company"

            report = client.get(f"/api/research/history/{report_id}", headers=headers)
            assert report.status_code == 200
            assert report.json()["consolidated_report"]
            assert report.json()["source_information"]["warnings"] == ["test warning"]
            markdown = client.get(f"/api/research/history/{report_id}/export/markdown", headers=headers)
            assert markdown.status_code == 200
            assert markdown.headers["content-type"].startswith("text/markdown")
            assert "Persisted Company" in markdown.text
            pdf = client.get(f"/api/research/history/{report_id}/export/pdf", headers=headers)
            assert pdf.status_code == 200
            assert pdf.content.startswith(b"%PDF-1.4")
            assert "attachment" in pdf.headers["content-disposition"]
            assert client.get(f"/api/research/history/{report_id}/export/markdown").status_code == 401

            missing = client.get("/api/research/history/99999", headers=headers)
            assert missing.status_code == 404
            deleted = client.delete(f"/api/research/history/{report_id}", headers=headers)
            assert deleted.status_code == 204
            assert client.get(f"/api/research/history/{report_id}", headers=headers).status_code == 404
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()
