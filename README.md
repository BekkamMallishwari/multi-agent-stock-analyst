# Multi-Agent Stock Research Analyst

An educational stock-research MVP that combines market data retrieval, deterministic analysis agents, LangGraph orchestration, and an optional Gemini-generated summary in a React dashboard.

The application retrieves current stock data from Yahoo Finance through `yfinance`, runs four focused research agents, and returns a structured report with calculations, uncertainty, source information, and agent execution status. It is designed for research and learning rather than automated trading.

## Key features

- Search companies and ticker symbols.
- Retrieve company profile information, historical OHLCV prices, financial data, and recent news.
- Run four research agents:
  - **Fundamental Agent** — extracts available revenue, profitability, valuation, balance-sheet, cash-flow, and ratio metrics.
  - **Technical Agent** — calculates SMA, EMA, RSI, MACD, price trends, and annualized volatility from historical prices.
  - **News & Sentiment Agent** — filters recent headlines and applies transparent keyword-based sentiment classification.
  - **Risk Agent** — calculates historical volatility and maximum drawdown, and reports risk factors, uncertainty, and conflicting findings.
- Show a deterministic consolidated report and, when Gemini is configured and available, an AI summary based only on supplied evidence.
- Display source URLs, retrieval timestamps, warnings, missing information, and per-agent status.
- Responsive React dashboard with search, report sections, historical price charts, and technical indicators.
- Optional comparable-company valuation using an explicit peer ticker list.

## Financial Growth Analysis

Reports include annual and quarterly revenue, net income, operating income, and basic/diluted EPS history when the provider supplies valid values. Year-over-year growth compares annual fiscal periods; quarterly analysis reports consecutive-quarter QoQ and same-quarter YoY only when fiscal periods are present and contiguous. CAGR uses the actual elapsed reporting dates.

The analysis also reports trends, consistency, volatility, positive/negative streaks, acceleration or deceleration, revenue/earnings divergence, seasonality, and profitability transitions. Quality metrics exclude invalid observations and do not bridge missing annual or quarterly periods. Currency and metric-unit mismatches are unavailable rather than combined, and duplicate fiscal periods are retained as limitations.

Availability is explicit (`available`, `partial`, or `unavailable`); missing provider data is never invented. Growth is deterministic and supplementary, so a growth failure does not fail the research report. Limitations include provider coverage, fiscal-calendar differences, insufficient history, non-positive values for percentage growth/CAGR, and the absence of an independent accounting restatement check. The frontend exposes these results in the Growth tab, including missing-data and quality information.

## Research workflow

1. The frontend calls `GET /api/search` while the user searches for a company or ticker.
2. The selected ticker is sent to `POST /api/research`.
3. The backend retrieves a snapshot from Yahoo Finance through `yfinance`.
4. LangGraph runs Fundamental, Technical, and News concurrently with isolated branch state, then fans in their results before running Risk.
5. Agent failures are classified, safely retried for transient/timeout/unknown failures, and stopped immediately for permanent or invalid-data failures. Successful parallel results are preserved.
6. Agents emit typed structured findings and evidence references. The supervisor performs cross-agent agreement, compatible-signal, disagreement, and unresolved-signal analysis.
7. Gemini receives only the structured evidence package and must return validated JSON with finding/evidence references. Invalid, unavailable, or unsupported output uses the deterministic fallback report.
8. Research tasks persist agent findings, finding-level evidence, coordination output, failure metadata, and Gemini validation warnings in SQLite.
9. The frontend renders the structured response, calculations, news, risk information, sources, warnings, and report status. Markdown and PDF exports include persisted structured intelligence.
10. When explicitly requested, comparable valuation retrieves only the supplied peer tickers, validates metric currency and reporting periods, calculates peer statistics, and produces relative valuation indications.

## Comparable company valuation

Comparable valuation is optional and never selects peers automatically. Supply explicit peer tickers in the research request:

```json
{
  "ticker": "AAPL",
  "comparable_peer_tickers": ["MSFT", "ORCL", "SAP"]
}
```

Supported methods are P/E, P/S, P/B, and EV/EBITDA. The service extracts target and peer metrics, rejects incompatible currencies or reporting periods, calculates median and quartile peer statistics, identifies IQR outliers, and preserves both original and outlier-excluded statistics where sufficient peers remain. EV/EBITDA requires valid EBITDA, cash, and debt; per-share values require explicitly available shares outstanding.

The response includes `comparable_valuation` when requested and `null` otherwise. It preserves peer snapshots, evidence, retrieval failures, exclusions, limitations, currency, reporting periods, valuation basis, and implied valuation ranges:

```json
{
  "comparable_valuation": {
    "status": "partial",
    "peers": [],
    "statistics": [],
    "implied_valuations": [],
    "retrieval_failures": [],
    "compatibility_exclusions": [],
    "limitations": []
  }
}
```

Comparable results are stored with the research report in the nullable `comparable_json` field and are included in Markdown and PDF exports. Older reports without this field remain readable and export with a clear unavailable section.

## Technology stack

### Backend

- Python 3.14-compatible environment
- FastAPI and Uvicorn
- Pydantic v2 response/request models
- LangGraph and LangChain
- `yfinance`, pandas, and NumPy
- `langchain-google-genai` for Gemini integration
- pytest

### Frontend

- React 19 and TypeScript
- Vite
- Axios
- Recharts
- Lucide React
- ESLint
- CSS-based responsive styling

## Project structure

```text
.
├── backend/
│   ├── agents/
│   │   ├── fundamental_agent.py
│   │   ├── news_agent.py
│   │   ├── risk_agent.py
│   │   ├── models.py
│   │   ├── evidence.py
│   │   ├── coordination.py
│   │   ├── supervisor.py
│   │   └── technical_agent.py
│   ├── services/
│   │   ├── export.py
│   │   ├── gemini_service.py
│   │   ├── persistence.py
│   │   └── stock_data.py
│   ├── tests/
│   │   ├── test_main.py
│   │   └── test_research.py
│   ├── main.py
│   ├── schemas.py
│   ├── requirements.txt
│   └── pytest.ini
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── App.css
│   │   ├── api.ts
│   │   ├── index.css
│   │   └── main.tsx
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig*.json
│   └── vite.config.ts
└── README.md
```

## Prerequisites

On macOS, install:

- macOS with Terminal or iTerm2
- Python 3.14 or a compatible Python 3.x installation
- Node.js and npm
- Internet access for Yahoo Finance and, optionally, Gemini

Check the installations:

```bash
python3 --version
node --version
npm --version
```

## macOS setup

From the project root:

```bash
cd /path/to/multi-agent-stock-analyst
```

If Python or Node.js is not installed, Homebrew can be used:

```bash
brew install python node
```

### Configure the backend environment

Create or update `backend/.env` locally. Do not commit secrets. Use placeholders such as:

```dotenv
GOOGLE_API_KEY=<your-google-gemini-api-key>
GEMINI_MODEL=gemini-2.5-flash
```

`GOOGLE_API_KEY` is required for the Gemini test endpoint and optional AI report summary. If it is absent or Gemini fails, research still returns the deterministic fallback report. `GEMINI_MODEL` is optional and defaults to `gemini-2.5-flash`.

### Install and start the backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

The backend runs at `http://localhost:8000`.

### Install and start the frontend

Open a second Terminal window:

```bash
cd /path/to/multi-agent-stock-analyst/frontend
npm install
```

The frontend defaults to `http://localhost:8000`. To configure another backend URL, create `frontend/.env.local` with a placeholder or local URL:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

Start Vite:

```bash
npm run dev
```

Open the URL printed by Vite, normally `http://localhost:5173`.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Returns `{"status": "ok"}` when the backend is running. |
| `GET` | `/api/search?q=<query>` | Searches Yahoo Finance for ticker matches. |
| `POST` | `/api/research` | Retrieves a ticker snapshot and runs the multi-agent research workflow. Body: `{"ticker": "AAPL"}`. |
| `POST` | `/api/test-gemini` | Tests Gemini with a prompt. Body: `{"prompt": "..."}`. |

The research response includes company information, prices, optional fundamental/technical/news/risk analysis, the consolidated report, optional AI summary, report status, source information, and agent statuses.

## Example tickers

```text
AAPL
RELIANCE.NS
TCS.NS
```

Ticker availability and returned fields depend on the Yahoo Finance provider response at request time. The application does not invent missing financial data or news.

## Testing and verification

Backend tests:

```bash
cd backend
source venv/bin/activate
python -m pytest -q
```

Verified result:

```text
145 passed before the Phase 6.3I verification additions
```

Frontend build and lint:

```bash
cd frontend
npm run build
npm run lint
```

Verified results:

```text
npm run build: passed
npm run lint: passed
```

The production build currently emits a bundle-size warning from the charting/UI dependency bundle, but the build succeeds.

### Production deployment checklist

- Set `VITE_API_BASE_URL` to the public API origin in the frontend deployment.
- Set `CORS_ORIGINS` to the exact frontend origin (comma-separated for multiple origins).
- Set `GOOGLE_API_KEY` and a newly generated `JWT_SECRET_KEY` only in the hosting provider's secret manager. Never copy the local `.env` into a deployment.
- `DATABASE_URL=sqlite:///./stock_analyst.db` is for local development only. Vercel's filesystem is ephemeral, so the backend is not production-safe on Vercel with SQLite. Configure a persistent hosted PostgreSQL-compatible database before deploying the API.
- Run `GET /api/health` and an authenticated login smoke test after deployment. A successful build alone does not prove provider access or persistence.

The repository now includes `vercel.json` and `api/index.py` for one-project deployment. Vercel serves `frontend/dist` and rewrites `/api/*` to the FastAPI function. The API function loads dependencies from `api/requirements.txt`, which references `backend/requirements.txt`.

## Persistence and database upgrades

SQLite is used by default through SQLAlchemy with `DATABASE_URL` configurable in the environment. Each research task is associated with its authenticated user when available and stores agent results, structured findings, finding-level evidence, source documents, cross-agent coordination, failure metadata, and Gemini validation metadata.

Database initialization is idempotent. On startup, SQLAlchemy creates missing additive tables and the SQLite upgrade routine adds missing compatibility columns to existing `users`, `agent_results`, and `research_reports` tables. Existing records are preserved. The upgrade procedure can be run safely by starting the backend or calling `initialize_database()` with a database engine in a migration test.

Exports are protected by the same ownership query as report retrieval. Markdown and PDF downloads retain filenames such as `research-12.md` and `research-12.pdf` and gracefully omit structured sections for older reports that predate the advanced metadata.

## Current limitations

### Financial growth analysis

Growth analysis is deterministic and period-aware. `GrowthAnalysis` contains typed observations, calculations, trends, consistency, volatility, streaks, acceleration, divergence, seasonality, profitability transitions, evidence, and limitations. Annual observations support YoY and elapsed-time CAGR; quarterly observations support QoQ only when fiscal quarters are consecutive and YoY when the matching prior-year quarter exists. Revenue, net income, basic EPS, and diluted EPS are retained as separate metrics.

Every result has an `available`, `partial`, or `unavailable` state. Missing, invalid, sign-changing, zero-denominator, incompatible-currency/unit, or insufficient-history cases remain unavailable with a reason; values are never replaced with zero. The frontend Growth tab renders annual and quarterly history, calculations, quality signals, evidence-backed periods, and limitations. Markdown and PDF exports include the same growth sections. Legacy reports may omit `growth_analysis` and remain readable.

Growth limitations include provider completeness, missing fiscal-period metadata, insufficient observations for volatility/streak/seasonality analysis, and the fact that percentage growth is not meaningful across negative or zero values. EPS is displayed only when explicitly present in the provider history.

- There is no production migration framework such as Alembic yet; the current SQLite upgrade path is additive and startup-based.
- Structured finding and coordination details are persisted and exported, but are not yet exposed as separate public API response fields.
- Cross-agent comparison is deterministic and pattern-based; it does not perform broad semantic contradiction detection.
- Gemini validation checks structured references and claim support, but it is not a formal proof of factual correctness.
- News sentiment is a simple headline keyword classifier, not a full article or financial-language model.
- News summaries use retrieved headline text; article bodies are not inferred.
- Risk remains downstream of the parallel Fundamental/Technical/News fan-in because it consumes their results.
- Yahoo Finance availability, data completeness, rate limits, and provider changes can affect results.
- Comparable valuation does not automatically select peers and does not convert currencies.
- Comparable metrics are excluded when currencies, annual/quarterly period types, or explicit reporting periods are incompatible.
- Relative valuations are analytical estimates based on available peer data, not guaranteed fair values or investment recommendations.
- The frontend reports a configured local API target; it does not continuously verify backend health.
- The frontend has no dedicated automated test runner configured yet.

## Disclaimer

This project is an educational research tool and software-development MVP. It is not financial advice, investment advice, a recommendation to buy or sell securities, or a substitute for professional financial advice. Market data may be delayed, incomplete, or inaccurate. Always perform independent research and consult a qualified professional before making financial decisions.
# Financial Health Score

Research responses include an explainable, supplementary `financial_health` score (0–100) when at least three dimensions and 50% weighted coverage are available. The five dimensions are Profitability (30%), Liquidity (20%), Leverage and solvency (20%), Operational efficiency (15%), and Financial stability (15%).

Metrics preserve source periods and units and use formulas such as margin = profit/revenue, ROE = net income/equity, current ratio = current assets/current liabilities, debt-to-equity = debt/equity, net debt = debt-cash, asset turnover = revenue/average assets when compatible averages exist, and free cash flow = operating cash flow + capital expenditure. Missing, invalid, non-finite, and zero-denominator values remain unavailable; they are never replaced with zero. Correlated metrics are grouped before aggregation, and historical trends are considered only from comparable company-specific observations.

Scores may be `available`, `partial`, or `unavailable`; partial scores visibly report coverage and missing dimensions. Each metric includes its classification, formula, and limitations. Financial Health is available in API responses and Markdown/PDF exports, and legacy reports without it remain readable. It is a derived analytical indicator—not an investment recommendation or industry ranking.
