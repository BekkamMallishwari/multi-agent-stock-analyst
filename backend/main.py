from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from agents.supervisor import run_research
from schemas import (
    AgentExecutionStatus,
    FundamentalAnalysis,
    GeminiRequest,
    GeminiResponse,
    NewsAnalysis,
    ResearchRequest,
    ResearchResponse,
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

app = FastAPI(title="Multi-Agent Stock Analyst API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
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
def research_stock(request: ResearchRequest) -> ResearchResponse:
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

    return ResearchResponse(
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