import os
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    research_tasks: Mapped[list["ResearchTask"]] = relationship(back_populates="user")
    saved_stocks: Mapped[list["SavedStock"]] = relationship(back_populates="user")


class ResearchTask(Base):
    __tablename__ = "research_tasks"
    __table_args__ = (Index("ix_research_tasks_ticker_created", "ticker", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user: Mapped[User | None] = relationship(back_populates="research_tasks")
    agent_results: Mapped[list["AgentResult"]] = relationship(back_populates="research_task", cascade="all, delete-orphan")
    source_documents: Mapped[list["SourceDocument"]] = relationship(back_populates="research_task", cascade="all, delete-orphan")
    report: Mapped["ResearchReport | None"] = relationship(back_populates="research_task", cascade="all, delete-orphan", uselist=False)
    cross_agent_analysis: Mapped["CrossAgentAnalysisRecord | None"] = relationship(back_populates="research_task", cascade="all, delete-orphan", uselist=False)


class AgentResult(Base):
    __tablename__ = "agent_results"
    __table_args__ = (Index("ix_agent_results_task_agent", "research_task_id", "agent_name", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    failure_category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failure_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    research_task: Mapped[ResearchTask] = relationship(back_populates="agent_results")
    findings: Mapped[list["AgentFindingRecord"]] = relationship(back_populates="agent_result", cascade="all, delete-orphan")


class AgentFindingRecord(Base):
    __tablename__ = "agent_findings"
    __table_args__ = (Index("ix_agent_findings_task_stable", "research_task_id", "stable_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_result_id: Mapped[int] = mapped_column(ForeignKey("agent_results.id", ondelete="CASCADE"), nullable=False, index=True)
    stable_id: Mapped[str] = mapped_column(String(128), nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    value_json: Mapped[object | None] = mapped_column(JSON, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    limitations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    uncertainty_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    agent_result: Mapped[AgentResult] = relationship(back_populates="findings")
    evidence_references: Mapped[list["FindingEvidence"]] = relationship(back_populates="finding", cascade="all, delete-orphan")


class FindingEvidence(Base):
    __tablename__ = "finding_evidence"
    __table_args__ = (Index("ix_finding_evidence_finding_stable", "finding_id", "stable_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    finding_id: Mapped[int] = mapped_column(ForeignKey("agent_findings.id", ondelete="CASCADE"), nullable=False, index=True)
    stable_id: Mapped[str] = mapped_column(String(160), nullable=False)
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"), nullable=True, index=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(255), nullable=True)
    retrieved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    locator: Mapped[str | None] = mapped_column(Text, nullable=True)
    finding: Mapped[AgentFindingRecord] = relationship(back_populates="evidence_references")


class CrossAgentAnalysisRecord(Base):
    __tablename__ = "cross_agent_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id", ondelete="CASCADE"), unique=True, nullable=False)
    agreements: Mapped[list | None] = mapped_column(JSON, nullable=True)
    disagreements: Mapped[list | None] = mapped_column(JSON, nullable=True)
    compatible_signals: Mapped[list | None] = mapped_column(JSON, nullable=True)
    unresolved_signals: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    research_task: Mapped[ResearchTask] = relationship(back_populates="cross_agent_analysis")


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (Index("ix_source_documents_task_url", "research_task_id", "url", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    published_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retrieved_at: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    research_task: Mapped[ResearchTask] = relationship(back_populates="source_documents")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    research_task_id: Mapped[int] = mapped_column(ForeignKey("research_tasks.id", ondelete="CASCADE"), unique=True, nullable=False)
    consolidated_report: Mapped[str] = mapped_column(Text, nullable=False)
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_status: Mapped[str] = mapped_column(String(40), nullable=False)
    response_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    validation_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    validation_warnings: Mapped[list | None] = mapped_column(JSON, nullable=True)
    validation_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    dcf_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    comparable_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    research_task: Mapped[ResearchTask] = relationship(back_populates="report")


class SavedStock(Base):
    __tablename__ = "saved_stocks"
    __table_args__ = (Index("ix_saved_stocks_user_ticker", "user_id", "ticker", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    user: Mapped[User | None] = relationship(back_populates="saved_stocks")


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./stock_analyst.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"):]
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine_options = {"pool_pre_ping": True}
if not DATABASE_URL.startswith("sqlite"):
    engine_options.update(pool_size=2, max_overflow=3, pool_recycle=300)
engine = create_engine(DATABASE_URL, connect_args=connect_args, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def initialize_database(database_engine=None) -> None:
    target_engine = database_engine or engine
    Base.metadata.create_all(bind=target_engine)
    if target_engine.dialect.name == "sqlite":
        required_columns = {
            "users": {"name": "VARCHAR(120)", "password_hash": "VARCHAR(255)"},
            "agent_results": {"failure_category": "VARCHAR(32)", "failure_details": "JSON"},
            "research_reports": {
                "validation_status": "VARCHAR(32)",
                "validation_warnings": "JSON",
                "validation_metadata": "JSON",
                "dcf_json": "JSON",
                "comparable_json": "JSON",
            },
        }
        with target_engine.begin() as connection:
            for table, columns in required_columns.items():
                existing_columns = {column["name"] for column in inspect(target_engine).get_columns(table)}
                for column, column_type in columns.items():
                    if column not in existing_columns:
                        connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}"))


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
