import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.comparables import ComparableValuationResult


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
    dcf_assumptions: dict | None = None
    dcf_forecast: list[dict] | None = None
    dcf_sensitivity_wacc: list[float] | None = None
    dcf_sensitivity_growth: list[float] | None = None
    comparable_peer_tickers: list[str] | None = Field(default=None, max_length=10)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        ticker = value.upper()
        if not re.fullmatch(r"[A-Z0-9.^=-]+", ticker):
            raise ValueError("Ticker may contain only letters, numbers, '.', '^', '=', and '-'.")
        return ticker

    @field_validator("comparable_peer_tickers")
    @classmethod
    def normalize_peer_tickers(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        normalized: list[str] = []
        seen: set[str] = set()
        for value in values:
            if not isinstance(value, str):
                raise ValueError("Peer tickers must be strings.")
            ticker = value.strip().upper()
            if not re.fullmatch(r"[A-Z0-9.^=-]+", ticker):
                raise ValueError("Peer ticker may contain only letters, numbers, '.', '^', '=', and '-'.")
            if ticker in seen:
                raise ValueError(f"Duplicate peer ticker: {ticker}.")
            seen.add(ticker)
            normalized.append(ticker)
        return normalized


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


class GrowthEvidence(BaseModel):
    provider: str | None = None
    retrieved_at: str | None = None
    locator: str | None = None
    url: str | None = None


class ReportingPeriod(BaseModel):
    reporting_period: str | None = None
    reporting_date: str | None = None
    fiscal_year: int | None = None
    fiscal_quarter: int | None = Field(default=None, ge=1, le=4)
    period_type: Literal["annual", "quarterly"] | None = None
    currency: str | None = None
    metric_unit: str | None = None


class GrowthCalculation(BaseModel):
    metric: str | None = None
    kind: str | None = None
    status: Literal["available", "partial", "unavailable", "invalid"] = "unavailable"
    value: float | None = None
    current_period: str | None = None
    previous_period: str | None = None
    reason: str | None = None
    formula: str | None = None
    evidence: list[GrowthEvidence] = Field(default_factory=list)

class GrowthObservation(BaseModel):
    reporting_period: str | None = None
    reporting_date: str | None = None
    fiscal_year: int | None = None
    fiscal_quarter: int | None = Field(default=None, ge=1, le=4)
    period_type: Literal["annual", "quarterly"] | None = None
    metric: str | None = None
    value: float | None = None
    valid: bool | None = None
    currency: str | None = None
    unit: str | None = None
    provider: str | None = None
    retrieved_at: str | None = None
    evidence: list[GrowthEvidence] = Field(default_factory=list)

class GrowthTrendResult(BaseModel):
    frequency: Literal["annual", "quarterly"] | None = None
    metric: str | None = None
    status: Literal["available", "partial", "unavailable"] = "unavailable"
    reason: str | None = None
    trend: str | None = None
    supporting_periods: list[str | None] = Field(default_factory=list)
    excluded_periods: list[str | None] = Field(default_factory=list)
    observation_count: int | None = None
    formula: str | None = None

class GrowthConsistencyResult(GrowthTrendResult):
    positive_change_ratio: float | None = None
    classification: str | None = None

class GrowthQualityResult(BaseModel):
    status: Literal["available", "partial", "unavailable"] = "unavailable"
    reason: str | None = None
    metric: str | None = None
    frequency: Literal["annual", "quarterly"] | None = None
    value: float | None = None
    formula: str | None = None
    evidence: list[GrowthEvidence] = Field(default_factory=list)
    observation_count: int | None = None
    type: str | None = None
    length: int | None = None
    supporting_rates: list[float] = Field(default_factory=list)
    signal: str | None = None
    latest_change_in_rate_pct_points: float | None = None
    classification: str | None = None
    revenue_trend: str | None = None
    earnings_trend: str | None = None
    quarter_means: dict[int, float] | None = None
    minimum_observations: int | None = None


class GrowthAnalysis(BaseModel):
    availability: Literal["available", "partial", "unavailable"] = "unavailable"
    observations: list[GrowthObservation] = Field(default_factory=list)
    calculations: list[GrowthCalculation] = Field(default_factory=list)
    trends: list[GrowthTrendResult] = Field(default_factory=list)
    consistency: list[GrowthConsistencyResult] = Field(default_factory=list)
    volatility: list[GrowthQualityResult] = Field(default_factory=list)
    streaks: list[GrowthQualityResult] = Field(default_factory=list)
    acceleration: list[GrowthQualityResult] = Field(default_factory=list)
    divergence: list[GrowthQualityResult] = Field(default_factory=list)
    seasonality: list[GrowthQualityResult] = Field(default_factory=list)
    profitability_transitions: list[GrowthQualityResult] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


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
    dcf_valuation: dict | None = None
    comparable_valuation: ComparableValuationResult | None = None
    growth_analysis: GrowthAnalysis | None = None
    financial_health: "FinancialHealthScore | None" = None


class FinancialHealthAvailability(BaseModel):
    status: Literal["available", "partial", "unavailable"] = "unavailable"
    reason: str | None = None


class FinancialHealthInput(BaseModel):
    metric: str
    value: float | None = None
    unit: str | None = None
    period: str | None = None
    formula: str | None = None
    classification: str = "Unavailable"
    evidence: list[dict] = Field(default_factory=list)
    limitation: str | None = None


class FinancialHealthComponent(BaseModel):
    name: str
    score: float | None = Field(default=None, ge=0, le=100)
    classification: str = "Unavailable"
    contribution: float | None = None
    inputs: list[FinancialHealthInput] = Field(default_factory=list)
    formula: str | None = None
    reason: str | None = None
    evidence: list[dict] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class FinancialHealthDimension(BaseModel):
    name: str
    weight: float = Field(ge=0, le=1)
    score: float | None = Field(default=None, ge=0, le=100)
    availability: Literal["available", "partial", "unavailable"] = "unavailable"
    components: list[FinancialHealthComponent] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class FinancialHealthScore(BaseModel):
    availability: Literal["available", "partial", "unavailable"] = "unavailable"
    score: float | None = Field(default=None, ge=0, le=100)
    coverage_pct: float = Field(default=0, ge=0, le=100)
    minimum_coverage_pct: float = 50
    minimum_dimensions: int = 3
    dimension_weights: dict[str, float] = Field(default_factory=dict)
    dimensions: list[FinancialHealthDimension] = Field(default_factory=list)
    metric_inputs: list[FinancialHealthInput] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    methodology: str = "Derived analytical indicator using validated financial metrics, directional current-condition classifications, and company-specific historical trends where comparable observations exist."
    trend_analysis: dict = Field(default_factory=dict)


class ResearchHistoryItem(BaseModel):
    id: int
    ticker: str
    company_name: str | None = None
    status: str
    created_at: str


class ResearchHistoryResponse(BaseModel):
    items: list[ResearchHistoryItem]
