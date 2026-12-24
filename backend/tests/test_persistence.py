from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

import main
from agents import supervisor
from database import AgentFindingRecord, AgentResult, Base, CrossAgentAnalysisRecord, FindingEvidence, ResearchReport, ResearchTask, initialize_database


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
        "users", "research_tasks", "agent_results", "agent_findings", "finding_evidence", "cross_agent_analyses", "source_documents", "research_reports", "saved_stocks"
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
            with session_factory() as session:
                assert session.scalars(select(AgentFindingRecord).where(AgentFindingRecord.research_task_id == report_id)).all() == []
                assert session.scalars(select(FindingEvidence).join(AgentFindingRecord)).all() == []
                assert session.scalars(select(CrossAgentAnalysisRecord).where(CrossAgentAnalysisRecord.research_task_id == report_id)).all() == []
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_structured_findings_coordination_failures_and_report_metadata_persist(monkeypatch, tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'advanced.db'}")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db():
        with session_factory() as session:
            yield session

    main.app.dependency_overrides[main.get_db] = override_db
    monkeypatch.setattr(main, "fetch_stock_data", lambda ticker: snapshot())
    monkeypatch.setattr(supervisor, "generate_response", lambda prompt: "not valid grounded json")
    try:
        with TestClient(main.app) as client:
            client.post("/api/auth/register", json={"name": "Advanced", "email": "advanced@example.com", "password": "password one"})
            token = client.post("/api/auth/login", json={"email": "advanced@example.com", "password": "password one"}).json()["access_token"]
            response = client.post("/api/research", json={"ticker": "TEST"}, headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200

        with session_factory() as session:
            task = session.scalar(select(ResearchTask))
            assert task is not None
            findings = session.scalars(select(AgentFindingRecord).where(AgentFindingRecord.research_task_id == task.id)).all()
            assert findings
            assert {item.stable_id.split(":")[0] for item in findings} >= {"fundamental", "technical", "news"}
            evidence = session.scalars(select(FindingEvidence).join(AgentFindingRecord)).all()
            assert evidence
            coordination = session.scalar(select(CrossAgentAnalysisRecord).where(CrossAgentAnalysisRecord.research_task_id == task.id))
            assert coordination is not None
            report = session.scalar(select(ResearchReport).where(ResearchReport.research_task_id == task.id))
            assert report.validation_status == "fallback"
            assert report.validation_warnings
            assert report.validation_metadata["validated"] is False
            markdown = client.get(f"/api/research/history/{task.id}/export/markdown", headers={"Authorization": f"Bearer {token}"})
            assert "## Structured agent findings" in markdown.text
            assert "Revenue" in markdown.text
            assert "https://example.com/source" in markdown.text
            assert "## Unresolved signals" in markdown.text
            assert "## Gemini validation" in markdown.text
            pdf = client.get(f"/api/research/history/{task.id}/export/pdf", headers={"Authorization": f"Bearer {token}"})
            assert b"%PDF-1.4" in pdf.content
            assert b"Structured agent findings" in pdf.content
    finally:
        main.app.dependency_overrides.clear()
        engine.dispose()


def test_initialize_database_upgrades_populated_legacy_sqlite_and_is_repeatable(tmp_path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(320))"))
        connection.execute(text("CREATE TABLE research_tasks (id INTEGER PRIMARY KEY, user_id INTEGER, ticker VARCHAR(20), status VARCHAR(32), created_at DATETIME, completed_at DATETIME)"))
        connection.execute(text("CREATE TABLE agent_results (id INTEGER PRIMARY KEY, research_task_id INTEGER, agent_name VARCHAR(32), status VARCHAR(32), attempts INTEGER, result JSON, created_at DATETIME)"))
        connection.execute(text("CREATE TABLE source_documents (id INTEGER PRIMARY KEY, research_task_id INTEGER, title TEXT, url TEXT, publisher VARCHAR(255), published_at VARCHAR(64), retrieved_at VARCHAR(64), metadata_json JSON)"))
        connection.execute(text("CREATE TABLE research_reports (id INTEGER PRIMARY KEY, research_task_id INTEGER, consolidated_report TEXT, ai_summary TEXT, report_status VARCHAR(40), response_json JSON, created_at DATETIME)"))
        connection.execute(text("CREATE TABLE saved_stocks (id INTEGER PRIMARY KEY, user_id INTEGER, ticker VARCHAR(20), company_name VARCHAR(255), created_at DATETIME)"))
        connection.execute(text("INSERT INTO users (id, email) VALUES (1, 'legacy@example.com')"))
        connection.execute(text("INSERT INTO research_tasks (id, user_id, ticker, status, created_at) VALUES (1, 1, 'LEGACY', 'deterministic_fallback', CURRENT_TIMESTAMP)"))

    initialize_database(engine)
    initialize_database(engine)

    table_names = set(__import__("sqlalchemy").inspect(engine).get_table_names())
    assert {"agent_findings", "finding_evidence", "cross_agent_analyses"}.issubset(table_names)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT email FROM users WHERE id = 1")).scalar_one() == "legacy@example.com"
        assert {row["name"] for row in __import__("sqlalchemy").inspect(engine).get_columns("research_reports")} >= {"validation_status", "validation_warnings", "validation_metadata"}
    engine.dispose()


def test_legacy_report_export_has_graceful_structured_metadata_fallback(tmp_path) -> None:
    from services.export import report_markdown

    legacy = {
        "ticker": "LEGACY",
        "company_info": {"name": "Legacy Company", "ticker": "LEGACY"},
        "prices": [],
        "source_information": {"provider": "Legacy provider", "retrieved_at": "unknown", "source_urls": [], "warnings": []},
        "agent_statuses": {},
        "consolidated_report": "Legacy deterministic report.",
        "ai_summary": None,
    }

    exported = report_markdown(legacy)

    assert "Legacy Company" in exported
    assert "Structured findings unavailable for this report." in exported
    assert "None recorded or unavailable." in exported
    assert "Status: Unavailable" in exported
