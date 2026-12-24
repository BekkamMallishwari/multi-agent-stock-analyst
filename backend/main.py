from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.supervisor import run_research
from database import ResearchReport, ResearchTask, get_db, initialize_database
from schemas import (
    AgentExecutionStatus,
    FundamentalAnalysis,
    GeminiRequest,
    GeminiResponse,
    NewsAnalysis,
    ResearchRequest,
    ResearchResponse,
    ResearchHistoryResponse,
    RiskAnalysis,
    SourceInformation,
    StockSearchResult,
    TechnicalAnalysis,
)
from services.gemini_service import (
    GeminiAPIError,
    GeminiConfigurationError,
    generate_response,
)
from services.stock_data import StockDataError, fetch_stock_data, search_tickers
from services.persistence import save_research

app = FastAPI(title="Multi-Agent Stock Analyst API")
initialize_database()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/test-gemini", response_model=GeminiResponse)
def test_gemini(request: GeminiRequest) -> GeminiResponse:
    try:
        response = generate_response(request.prompt)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except GeminiAPIError:
        raise HTTPException(
            status_code=502,
            detail="Gemini could not process the request. Please try again later.",
        ) from None

    return GeminiResponse(response=response)


@app.get("/api/search", response_model=list[StockSearchResult])
def search_stocks(q: str = Query(min_length=1, max_length=100)) -> list[StockSearchResult]:
    try:
        return [StockSearchResult(**item) for item in search_tickers(q)]
    except StockDataError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None


@app.post("/api/research", response_model=ResearchResponse)
def research_stock(request: ResearchRequest, db: Session = Depends(get_db)) -> ResearchResponse:
    try:
        snapshot = fetch_stock_data(request.ticker)
    except StockDataError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None

    state = run_research(snapshot)
    results = state["results"]
    statuses = {
        name: AgentExecutionStatus(**status)
        for name, status in state["agent_statuses"].items()
    }

    response = ResearchResponse(
        ticker=snapshot["ticker"],
        company_info=snapshot["company_info"],
        prices=snapshot["prices"],
        fundamental_analysis=(
            FundamentalAnalysis(**results["fundamental"])
            if results.get("fundamental")
            else None
        ),
        technical_analysis=(
            TechnicalAnalysis(**results["technical"])
            if results.get("technical")
            else None
        ),
        news_and_sentiment=(
            NewsAnalysis(**results["news"]) if results.get("news") else None
        ),
        risk_analysis=RiskAnalysis(**results["risk"]) if results.get("risk") else None,
        consolidated_report=state["consolidated_report"],
        ai_summary=state["ai_summary"],
        report_status=state["report_status"],
        source_information=SourceInformation(**snapshot["source_information"]),
        agent_statuses=statuses,
    )
    save_research(db, snapshot, state, response.model_dump())
    return response


@app.get("/api/research/history", response_model=ResearchHistoryResponse)
def research_history(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ResearchHistoryResponse:
    tasks = db.scalars(
        select(ResearchTask).order_by(ResearchTask.created_at.desc()).limit(limit)
    ).all()
    return ResearchHistoryResponse(
        items=[
            {
                "id": task.id,
                "ticker": task.ticker,
                "company_name": (task.report.response_json.get("company_info", {}).get("name") if task.report else None),
                "status": task.status,
                "created_at": task.created_at.isoformat(),
            }
            for task in tasks
        ]
    )


@app.get("/api/research/history/{research_id}", response_model=ResearchResponse)
def get_research_report(research_id: int, db: Session = Depends(get_db)) -> ResearchResponse:
    report = db.scalar(select(ResearchReport).where(ResearchReport.research_task_id == research_id))
    if report is None:
        raise HTTPException(status_code=404, detail="Research report was not found.")
    return ResearchResponse.model_validate(report.response_json)


@app.delete("/api/research/history/{research_id}", status_code=204)
def delete_research_report(research_id: int, db: Session = Depends(get_db)) -> None:
    task = db.get(ResearchTask, research_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Research report was not found.")
    db.delete(task)
    db.commit()
