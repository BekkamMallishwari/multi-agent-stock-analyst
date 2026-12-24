from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.supervisor import run_research
from auth import get_current_user, get_optional_user
from database import ResearchReport, ResearchTask, SavedStock, User, get_db, initialize_database
from schemas import (
    AgentExecutionStatus,
    FundamentalAnalysis,
    GeminiRequest,
    GeminiResponse,
    NewsAnalysis,
    ResearchRequest,
    ResearchResponse,
    ResearchHistoryResponse,
    LoginRequest,
    RegisterRequest,
    SavedStockRequest,
    SavedStockResponse,
    RiskAnalysis,
    SourceInformation,
    StockSearchResult,
    TechnicalAnalysis,
    TokenResponse,
    UserResponse,
)
from services.gemini_service import (
    GeminiAPIError,
    GeminiConfigurationError,
    generate_response,
)
from services.stock_data import StockDataError, fetch_stock_data, search_tickers
from services.persistence import save_research
from services.auth import create_access_token, hash_password, verify_password
from services.export import report_markdown, report_pdf

app = FastAPI(title="Multi-Agent Stock Analyst API")
initialize_database()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def _user_response(user: User) -> UserResponse:
    return UserResponse(id=user.id, name=user.name, email=user.email or "")


@app.post("/api/auth/register", response_model=UserResponse, status_code=201)
def register(request: RegisterRequest, db: Session = Depends(get_db)) -> UserResponse:
    if db.scalar(select(User).where(User.email == request.email)) is not None:
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    user = User(name=request.name, email=request.email, password_hash=hash_password(request.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_response(user)


@app.post("/api/auth/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == request.email))
    if user is None or not user.password_hash or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    return TokenResponse(access_token=create_access_token(user.id), user=_user_response(user))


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
def research_stock(
    request: ResearchRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ResearchResponse:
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
    save_research(db, snapshot, state, response.model_dump(), user_id=user.id if user else None)
    return response


@app.get("/api/research/history", response_model=ResearchHistoryResponse)
def research_history(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ResearchHistoryResponse:
    tasks = db.scalars(
        select(ResearchTask).where(ResearchTask.user_id == user.id).order_by(ResearchTask.created_at.desc()).limit(limit)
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
def get_research_report(research_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ResearchResponse:
    report = db.scalar(
        select(ResearchReport).join(ResearchTask).where(
            ResearchReport.research_task_id == research_id,
            ResearchTask.user_id == user.id,
        )
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Research report was not found.")
    return ResearchResponse.model_validate(report.response_json)


def _owned_report(research_id: int, db: Session, user: User) -> ResearchReport:
    report = db.scalar(select(ResearchReport).join(ResearchTask).where(ResearchReport.research_task_id == research_id, ResearchTask.user_id == user.id))
    if report is None:
        raise HTTPException(status_code=404, detail="Research report was not found.")
    return report


@app.get("/api/research/history/{research_id}/export/markdown")
def export_markdown(research_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    report = _owned_report(research_id, db, user)
    return Response(content=report_markdown(report.response_json), media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="research-{research_id}.md"'})


@app.get("/api/research/history/{research_id}/export/pdf")
def export_pdf(research_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    report = _owned_report(research_id, db, user)
    return Response(content=report_pdf(report.response_json), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="research-{research_id}.pdf"'})


@app.delete("/api/research/history/{research_id}", status_code=204)
def delete_research_report(research_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    task = db.scalar(select(ResearchTask).where(ResearchTask.id == research_id, ResearchTask.user_id == user.id))
    if task is None:
        raise HTTPException(status_code=404, detail="Research report was not found.")
    db.delete(task)
    db.commit()


@app.get("/api/stocks/saved", response_model=list[SavedStockResponse])
def list_saved_stocks(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[SavedStockResponse]:
    stocks = db.scalars(select(SavedStock).where(SavedStock.user_id == user.id).order_by(SavedStock.created_at.desc())).all()
    return [SavedStockResponse(id=stock.id, ticker=stock.ticker, company_name=stock.company_name, created_at=stock.created_at.isoformat()) for stock in stocks]


@app.post("/api/stocks/saved", response_model=SavedStockResponse, status_code=201)
def save_stock(request: SavedStockRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> SavedStockResponse:
    if db.scalar(select(SavedStock).where(SavedStock.user_id == user.id, SavedStock.ticker == request.ticker)) is not None:
        raise HTTPException(status_code=409, detail="That ticker is already saved.")
    stock = SavedStock(user_id=user.id, ticker=request.ticker, company_name=request.company_name)
    db.add(stock)
    db.commit()
    db.refresh(stock)
    return SavedStockResponse(id=stock.id, ticker=stock.ticker, company_name=stock.company_name, created_at=stock.created_at.isoformat())


@app.delete("/api/stocks/saved/{stock_id}", status_code=204)
def delete_saved_stock(stock_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    stock = db.scalar(select(SavedStock).where(SavedStock.id == stock_id, SavedStock.user_id == user.id))
    if stock is None:
        raise HTTPException(status_code=404, detail="Saved stock was not found.")
    db.delete(stock)
    db.commit()
