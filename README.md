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

## Research workflow

1. The frontend calls `GET /api/search` while the user searches for a company or ticker.
2. The selected ticker is sent to `POST /api/research`.
3. The backend retrieves a snapshot from Yahoo Finance through `yfinance`.
4. The LangGraph supervisor runs the Fundamental, Technical, News, and Risk agents in sequence.
5. Each agent may be attempted up to two times. Failures are isolated and reported in `agent_statuses` rather than exposing provider details.
6. The supervisor creates a deterministic consolidated report and attempts an optional Gemini summary.
7. The frontend renders the structured response, calculations, news, risk information, sources, warnings, and report status.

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
│   │   ├── supervisor.py
│   │   └── technical_agent.py
│   ├── services/
│   │   ├── gemini_service.py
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
18 passed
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

## Current limitations

- No authentication or user accounts are implemented.
- Research reports are not persisted; there is no database-backed research history.
- Saved watchlists are not implemented.
- PDF export is not implemented.
- The frontend does not provide a saved-report/history screen.
- News sentiment is a simple headline keyword classifier, not a full article or financial-language model.
- News summaries use retrieved headline text; article bodies are not inferred.
- The research agents currently execute sequentially.
- Yahoo Finance availability, data completeness, rate limits, and provider changes can affect results.
- The frontend reports a configured local API target; it does not continuously verify backend health.
- The frontend has no dedicated automated test runner configured yet.

## Disclaimer

This project is an educational research tool and software-development MVP. It is not financial advice, investment advice, a recommendation to buy or sell securities, or a substitute for professional financial advice. Market data may be delayed, incomplete, or inaccurate. Always perform independent research and consult a qualified professional before making financial decisions.
