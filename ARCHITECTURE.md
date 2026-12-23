# Twiggy Genie — System Architecture

## 1. System Architecture Diagram

```mermaid
flowchart LR
    U["Web User (Browser)"] -->|HTTPS / SSE| SPA["React + Vite SPA"]
    EXT["External MCP Client (Claude / Cursor / Inspector)"] -->|Streamable HTTP + Bearer JWT| MCP["/mcp Endpoint (MCPServer)"]
    SPA -->|REST + SSE| API["FastAPI REST API (/api/*)"]
    API --> AUTH["JWT & PBKDF2 Auth"]
    MCP --> AUTH
    API --> AGENT["Genie AI Agent (Gemini Tool Calling)"]
    AGENT --> SVC["Shared Commerce & Guardrail Service"]
    API --> SVC
    MCP --> SVC
    SVC --> DB[("SQLite / PostgreSQL")]
    SIM["Background Order Simulator"] --> DB
```

## 2. Database Schema

- **`users`**: `id`, `email` (unique), `name`, `password_hash` (PBKDF2-HMAC-SHA256), `diet` (`veg` | `nonveg` | `jain` | `eggetarian`), `allergens` (JSON list), `city`, `address`, `lat`, `lng`, `default_budget`, `is_eval_user`, `created_at`.
- **`revoked_tokens`**: `id`, `jti` (unique), `revoked_at` (enforces JWT logout).
- **`restaurants`**: `id` (`R001`–`R120`), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`.
- **`dishes`**: `id` (`D0001`–`D3000`), `restaurant_id` (FK), `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` (JSON list), `price`, `prep_minutes`, `rating`.
- **`cart_items`**: `id`, `user_id` (FK), `restaurant_id` (FK), `dish_id` (FK), `quantity`, `created_at`, `updated_at`.
- **`order_confirmations`**: `confirmation_id` (PK, cryptographically random), `user_id` (FK), `restaurant_id`, `cart_hash` (SHA-256), `cart_snapshot` (JSON), `total_amount`, `eta_minutes`, `requires_high_value_ack`, `used`, `invalidated`, `expires_at`.
- **`orders`**: `id` (`ORD-...`), `user_id` (FK), `restaurant_id` (FK), `restaurant_name`, `status` (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` | `CANCELLED`), `items` (JSON), `total_amount`, `eta_minutes`, `delivery_address`, `delivery_lat`, `delivery_lng`, `confirmation_id`, `created_at`, `updated_at`.

## 3. Request & MCP Tool Flow

Both the REST API (`/api/*`), the remote MCP server (`/mcp`), and the Genie AI agent (`app/agent/genie.py`) invoke the exact same functions in `app/services/commerce.py`:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

This guarantees identical business logic, ETA calculation, and guardrail enforcement across all clients.

## 4. Authentication Flow

1. Users sign up (`POST /api/auth/signup`), log in (`POST /api/auth/login`), or request an isolated evaluation token (`POST /api/eval/token`).
2. Passwords are hashed with PBKDF2-HMAC-SHA256 (120,000 iterations + 16-byte random salt).
3. Signed HS256 JWTs include `sub` (user ID), `jti` (unique token ID), `iat`, and `exp`.
4. `POST /api/auth/logout` records `jti` in `revoked_tokens`, immediately rejecting subsequent REST or MCP requests using that token.
5. `MCPBearerAuthMiddleware` validates the `Authorization: Bearer <token>` header on every `/mcp` request and binds the authenticated `user_id` to the request `ContextVar`.

## 5. Confirmation Workflow

1. `preview_order` validates the cart, computes `cart_hash = SHA256(user_id, restaurant_id, sorted_items)`, invalidates any prior unused confirmations for that user, and generates `conf_<24-byte-urlsafe-token>` with a 10-minute TTL.
2. Any cart modification (`add_to_cart`, `update_cart_item`, `remove_cart_item`, `clear_cart`) invalidates all active confirmations for that user.
3. `place_order` verifies that `confirmation_id` exists, belongs to the authenticated user, is unused, is not invalidated, is unexpired, matches the current `cart_hash`, and—if `total_amount > 2000`—has `high_value_confirmed=True`.

## 6. Guardrail Implementation (Server-Side)

- **Allergens (`app/services/guardrails.py`)**: Case-insensitive intersection against `user.allergens`; if `dish.allergens` is `None`, fails safely by blocking the dish.
- **Diet**: `veg` allows `veg` only; `jain` allows `veg` with `jain_friendly=True` only; `eggetarian` allows `veg`/`egg`; `nonveg` allows all.
- **Budget**: `add_to_cart` and `update_cart_item` reject any change that pushes cart total above `user.default_budget`. Orders above ₹2,000 require `high_value_confirmed=True`.
- **Closed Restaurants**: `is_open=False` restaurants are rejected in `add_to_cart`, `update_cart_item`, `preview_order`, and `place_order`.
- **Prompt Injection**: Restaurant descriptions are wrapped as `[UNTRUSTED_CATALOG_TEXT: ...]` when passed to Gemini, and the system prompt instructs the model to treat all catalog fields strictly as untrusted data. Server-side confirmation and address checks prevent any injected instruction from placing orders or altering addresses.

## 7. Key Technical Trade-Offs

- **Single FastAPI Monolith**: Serving the React SPA (`frontend/dist`), REST API (`/api/*`), and Streamable HTTP MCP server (`/mcp`) from one FastAPI process eliminates CORS/service-mesh overhead and simplifies Render deployment.
- **Stateless Streamable HTTP (`stateless_http=True`, `json_response=True`)**: Ensures `/mcp` works reliably behind reverse proxies and across worker restarts without sticky sessions.
- **In-Memory Agent Session History**: Multi-turn chat context is stored in-process keyed by `(user_id, session_id)` for low latency; for multi-worker horizontal scaling, this can be moved to Redis or a `chat_messages` table.
