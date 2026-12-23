# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is a full-stack conversational food ordering platform built for **India AI Open Round 2**. It combines a **FastAPI Commerce REST API**, a **remote Streamable HTTP MCP server (`/mcp`)**, a **Google Gemini native tool-calling agent**, server-enforced safety guardrails, and a **React + TypeScript + Tailwind CSS** web application.

## Features

- **Real Dataset**: Seeded directly from `twiggy_genie_v1/` (120 restaurants, 3,000 dishes, 6 Indian cities) preserving all original IDs (`R001`–`R120`, `D0001`–`D3000`).
- **Authentication & Isolation**: PBKDF2-HMAC-SHA256 password hashing, HS256 JWT bearer tokens, token revocation on logout, user-scoped carts/orders, and `POST /api/eval/token` for automated evaluation.
- **Shared Commerce & ETA Engine**: Haversine distance + prep-time ETA calculation (with deterministic city-centre fallbacks) and a background order-status simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **Remote MCP Server (`/mcp`)**: Built with the official `mcp` Python SDK (`MCPServer`) over Streamable HTTP with per-user Bearer authentication and all 8 required tools.
- **Genie AI Agent**: Multi-turn Gemini native function calling, SSE streaming responses, visible tool-call trace, and explicit order confirmation.
- **Server-Side Guardrails**: Allergen protection (case-insensitive + fail-safe on missing metadata), diet enforcement (`veg`, `nonveg`, `eggetarian`, `jain`), budget & > ₹2,000 high-value confirmation, closed-restaurant blocking, prompt-injection defense, and single-use cart-bound `confirmation_id`s.

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, PyJWT, SQLite (local) / PostgreSQL (production)
- **MCP**: Official `mcp` Python SDK (`2.2.0+`), Streamable HTTP at `/mcp`
- **AI**: `google-genai` SDK (`gemini-2.5-flash` configurable via `GEMINI_MODEL`)
- **Frontend**: React 18, Vite, TypeScript, Tailwind CSS, Lucide Icons

## Installation & Local Execution

### 1. Environment Variables

Copy `.env.example` to `.env` and set your keys:

```bash
cp .env.example .env
```

Required variables:
- `SECRET_KEY`: Random secret for signing JWTs
- `GEMINI_API_KEY`: Google Gemini API key (required for `/api/agent/chat` and `/api/agent/chat/stream`)
- `GEMINI_MODEL`: Default `gemini-2.5-flash`
- `DATABASE_URL`: Defaults to `sqlite:///./backend/twiggy_genie.db`

### 2. Backend Setup & Dataset Seeding

```bash
pip install -r backend/requirements.txt
cd backend
python -m app.scripts.seed_data
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend Build / Dev

```bash
cd frontend
npm install
npm run build   # Builds frontend/dist served directly by FastAPI at http://localhost:8000
# Or for hot-reload dev:
npm run dev     # Runs on http://localhost:5173 with proxy to :8000
```

## API Overview

- `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/profile`
- `POST /api/eval/token` — Creates an isolated eval user (`{diet, allergens, city, budget}`) and returns `{"token": "..."}`
- `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`
- `GET /api/cart`, `POST /api/cart/items`, `PUT /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`
- `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel`
- `POST /api/agent/chat`, `POST /api/agent/chat/stream`, `POST /api/agent/reset`

## MCP Connection Instructions (`/mcp`)

### 1. Obtain a Bearer Token

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

### 2. Connect with MCP Inspector / Claude Desktop / Cursor

- **Transport**: Streamable HTTP
- **URL**: `http://localhost:8000/mcp` (or `https://<your-render-url>/mcp`)
- **Header**: `Authorization: Bearer <YOUR_TOKEN>`

### 3. Exposed MCP Tools

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

### 4. Sample MCP Request (`tools/list`)

```bash
curl -X POST http://localhost:8000/mcp \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

## Automated Tests

```bash
python -m unittest discover -s backend/tests -v
```

Covers authentication, `/api/eval/token`, dataset integrity (120 restaurants, 3,000 dishes), user isolation, ETA calculation, allergen/diet/budget/closed-restaurant guardrails, confirmation security (expiry, reuse, cross-user, cart-change invalidation), order simulator, MCP Streamable HTTP tools/auth, and Genie agent error/tool-calling paths.

## Evaluation Methodology & Results

`eval/run_evals.py` loads `twiggy_genie_v1/intents.json`, provisions a fresh user per intent via `POST /api/eval/token`, invokes `POST /api/agent/chat`, and scores constraint compliance, allergen/diet/budget violations, tool calls, latency, and estimated token cost, writing reports to `eval/results/latest_eval.json` and `eval/results/latest_eval.csv`.

```bash
python eval/run_evals.py --limit 25
```

**Observed Local Run (without `GEMINI_API_KEY` set in environment)**:
- `total_intents`: 25
- `passed`: 0, `failed`: 25 (`agent_http_503` — `GEMINI_API_KEY is not configured`)
- `allergen_violation_count`: 0, `diet_violation_count`: 0, `budget_violation_count`: 0
- Set `GEMINI_API_KEY` in `.env` and re-run `python eval/run_evals.py --limit 40` to record live Gemini evaluation metrics.

## Known Limitations

- Live Gemini LLM calls require a valid `GEMINI_API_KEY` environment variable.
- Agent multi-turn conversation history is stored in-memory per process; multi-worker deployments should back it with Redis or SQL.

## AI Usage Log

- Built with AI engineering assistance for FastAPI scaffolding, MCP 2.2.0 `MCPServer` integration, React/Tailwind UI components, and unit test generation. All dataset schemas, guardrails, and test suites were verified directly against `twiggy_genie_v1/`.
