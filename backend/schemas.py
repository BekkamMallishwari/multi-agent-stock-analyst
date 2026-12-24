import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GeminiRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    prompt: str = Field(min_length=1, max_length=2000)


class GeminiResponse(BaseModel):
    response: str


class UserResponse(BaseModel):
    id: int
    name: str | None = None
    email: str


class RegisterRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise ValueError("A valid email address is required.")
        return email


class LoginRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class SavedStockRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ticker: str = Field(min_length=1, max_length=20)
    company_name: str | None = Field(default=None, max_length=255)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        ticker = value.upper()
        if not re.fullmatch(r"[A-Z0-9.^=-]+", ticker):
            raise ValueError("Ticker may contain only letters, numbers, '.', '^', '=', and '-'.")
        return ticker


class SavedStockResponse(BaseModel):
    id: int
    ticker: str
    company_name: str | None = None
    created_at: str


class ResearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ticker: str = Field(min_length=1, max_length=20)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        ticker = value.upper()
        if not re.fullmatch(r"[A-Z0-9.^=-]+", ticker):
            raise ValueError("Ticker may contain only letters, numbers, '.', '^', '=', and '-'.")
        return ticker


class CompanyInfo(BaseModel):
    ticker: str
    name: str | None = None
    exchange: str | None = None
    currency: str | None = None
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    website: str | None = None
    summary: str | None = None
    market_cap: float | None = None


class OHLCVBar(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    adj_close: float | None = None
    volume: int | None = None


class FundamentalAnalysis(BaseModel):
    availability: Literal["available", "partial", "unavailable"]
    metrics: dict[str, float]
    missing_information: list[str]
    observations: list[str]
    note: str


class TechnicalAnalysis(BaseModel):
    availability: Literal["available", "partial", "unavailable"]
    calculated_indicators: dict[str, float]
    interpretation: str
    calculation_notes: list[str]


class NewsArticle(BaseModel):
    title: str
    summary: str
    publisher: str | None = None
    url: str | None = None
    published_at: str | None = None
    sentiment: Literal["positive", "negative", "neutral", "unknown"]


class NewsAnalysis(BaseModel):
    availability: Literal["available", "partial", "unavailable"]
    articles: list[NewsArticle]
    method: str
    note: str


class RiskAnalysis(BaseModel):
    availability: Literal["available", "partial", "unavailable"]
    annualized_volatility_pct: float | None = None
    maximum_drawdown_pct: float | None = None
    risk_factors: list[str]
    uncertainty: list[str]
    conflicting_findings: list[str]


class AgentExecutionStatus(BaseModel):
    status: Literal["succeeded", "partial", "failed"]
    attempts: int = Field(ge=0)


class SourceInformation(BaseModel):
    provider: str
    retrieved_at: str
    source_urls: list[str]
    warnings: list[str]


class StockSearchResult(BaseModel):
    ticker: str
    name: str | None = None
    exchange: str | None = None


class ResearchResponse(BaseModel):
    ticker: str
    company_info: CompanyInfo
    prices: list[OHLCVBar]
    fundamental_analysis: FundamentalAnalysis | None = None
    technical_analysis: TechnicalAnalysis | None = None
    news_and_sentiment: NewsAnalysis | None = None
    risk_analysis: RiskAnalysis | None = None
    consolidated_report: str
    ai_summary: str | None = None
    report_status: Literal["ai_summary_available", "deterministic_fallback"]
    source_information: SourceInformation
    agent_statuses: dict[str, AgentExecutionStatus]


class ResearchHistoryItem(BaseModel):
    id: int
    ticker: str
    company_name: str | None = None
    status: str
    created_at: str


class ResearchHistoryResponse(BaseModel):
    items: list[ResearchHistoryItem]
