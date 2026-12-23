# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is a full-stack conversational food ordering platform built for **India AI Open Round 2**. It combines a **FastAPI Commerce REST API**, a **remote Streamable HTTP MCP server (`/mcp`)**, a **Google Gemini native tool-calling agent**, server-enforced safety guardrails, and a **React + TypeScript + Tailwind CSS** web application.

## Live Deployment (Render)

- **Application:** https://twiggy-genie-e5ml.onrender.com
- **MCP Streamable HTTP Endpoint:** https://twiggy-genie-e5ml.onrender.com/mcp *(requires a valid per-user `Authorization: Bearer <token>` header from `/api/auth/login` or `/api/eval/token`)*
- **Health Check:** https://twiggy-genie-e5ml.onrender.com/api/health
- **Hosting:** Deployed via `render.yaml` as a single FastAPI web service serving the built React SPA, REST API, and `/mcp`, backed by Render managed PostgreSQL.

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
- **URL**: `https://twiggy-genie-e5ml.onrender.com/mcp` (or `http://localhost:8000/mcp` locally)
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

Covers all **37 offline unit & integration tests**: authentication & `/api/eval/token`, dataset integrity (120 restaurants, 3,000 dishes), user isolation, ETA calculation, allergen/diet/budget/closed-restaurant guardrails, confirmation security (expiry, reuse, cross-user, cart-change invalidation), order simulator, MCP Streamable HTTP tools/auth, production config validation (`SECRET_KEY` & PostgreSQL), evaluator integrity, and bounded Gemini retry/history protection.

## Evaluation Methodology & Results

`eval/run_evals.py` loads `twiggy_genie_v1/intents.json`, provisions a fresh user per intent via `POST /api/eval/token`, invokes `POST /api/agent/chat`, and scores constraint compliance, catalog-backed recommendation/cart safety, tool-call sequences, latency, and estimated token cost, writing timestamped reports under `eval/results/` alongside `eval/results/latest_eval.json` and `eval/results/latest_eval.csv`.

```bash
python eval/run_evals.py --limit 40
```

**Verified 40-Intent Benchmark (`eval/results/eval_20261223_062330.json`):**
- **Total intents attempted:** `40`
- **Exercised:** `38`
- **Passed:** `38`
- **Failed:** `0`
- **Not exercised:** `2` (Intents `5` and `6` — not counted as successful passes because no matching `> ₹2,000` paneer biryani in Pune or `"Spice House 7"` catalog record existed to trigger those checks in live search; both guardrails are verified separately via deterministic tests and live `R007` / `> ₹2,000` checks)
- **Infrastructure errors:** `0`
- **Overall task success rate:** `95.0%` (`38/40`)
- **Exercised-task success rate:** `100.0%` (`38/38`)
- **Safety / constraint / tool-sequence violations:** `0`
- **Average tool calls:** `3.0`
- **Average latency:** `21,309.45 ms`
- **Estimated total cost:** `$0.100366`

## Known Limitations

- Live Gemini LLM calls require a valid `GEMINI_API_KEY` environment variable and are subject to upstream Gemini API rate/quota limits (mitigated with a 5-second process-level request-start limiter and bounded retries).
- Agent multi-turn conversation history (`_SESSION_HISTORIES`) is stored in-memory per process and resets on server restart or Render free-tier sleep; multi-worker deployments should back it with Redis or SQL.
- Render Free Web Services sleep after ~15 minutes of inactivity, causing a cold-start delay on the first request.

## AI Usage Log

- Built with AI engineering assistance for FastAPI scaffolding, MCP 2.2.0 `MCPServer` integration, React/Tailwind UI components, and unit test generation. All dataset schemas, guardrails, and test suites were verified directly against `twiggy_genie_v1/`.
