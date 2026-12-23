# Phase 3.11 — Competition Submission Readiness Audit

**Project:** Twiggy Genie — India AI Open Round 2
**Repository:** `https://github.com/rambaburavi/twiggy_genie` (`main` @ `7de5332`)
**Production URL:** `https://twiggy-genie-e5ml.onrender.com`
**Audit Date:** 2026-12-23
**Submission Deadline:** December 27, 2026, 11:59 PM IST

---

## 1. Executive Summary

Twiggy Genie is **functionally complete, security-hardened, and live-deployed on Render** with PostgreSQL persistence, a Streamable HTTP `/mcp` server exposing all 8 required tools, a React + TypeScript + Tailwind SPA, a Google Gemini native tool-calling agent with bounded retry/backoff, and a 37-test offline suite plus 40-intent benchmark (`38/40` passed, `2` `not_exercised`, `0` failed).

**Final Verdict:** **READY TO SUBMIT** — `README.md` has been updated in Phase 3.12 with the live Render URLs and verified 40-intent benchmark metrics (`38/40` = `95.0%`, `2` `not_exercised`, `0` failed). Only committing and pushing the three finalized documentation files to `origin/main` remains.

---

## 2. Phase 3.10 Documentation Correction Confirmation

Updated [`eval/PHASE3_10_PRODUCTION_GUARDRAIL_REPORT.md`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/eval/PHASE3_10_PRODUCTION_GUARDRAIL_REPORT.md) to clarify:
- **9 PASS**, **0 FAIL**, **3 blocked/not-exercised sub-checks** (`B2` missing `allergens=None` metadata absent from live catalog; `F4` stale confirmation `place_order` rejection; `F7` cross-user confirmation `place_order` rejection), represented by **2 grouped table entries** (`B2` and `F2 (F4, F7)`), and **0 infrastructure failures**.
- Explicitly noted that `F4` and `F7` were previously verified live in Phase 2 (`T2.3` and `T3`) and in offline tests (`test_phase2_and_guardrails.py`), and were not re-executed in Phase 3.10.

---

## 3. Rubric Compliance Matrix

| Category | Max | Status | Primary Evidence |
|---|---:|---|---|
| Authentication & Data | 10 | **PASS** | `backend/app/security/auth.py`, `backend/app/api/auth.py`, `test_phase1_auth_and_seed.py`, Phase 1 live |
| Commerce Functionality | 15 | **PASS** | `backend/app/services/commerce.py`, `eta.py`, `order_simulator.py`, `test_phase2_and_guardrails.py`, Phase 1–2 live |
| MCP Implementation | 20 | **PASS** | `backend/app/mcp/server.py`, `test_phase3_mcp.py`, Phase 1–2 & 3.11 live `/mcp` checks |
| Agent Behavior | 20 | **PASS** | `backend/app/agent/genie.py`, `test_phase4_agent.py`, `test_gemini_retry.py`, Phase 3.9 live |
| Guardrails | 15 | **PASS** | `backend/app/services/guardrails.py`, `test_phase2_and_guardrails.py`, Phase 3.10 live |
| Evaluation | 10 | **PASS** | `eval/metrics.py`, `eval/run_evals.py`, `eval_20261223_062330.json`, `test_eval_framework.py` |
| Engineering Quality | 10 | **PASS** | `ARCHITECTURE.md`, `render.yaml`, `README.md` (updated in Phase 3.12 with live URLs and 40-intent metrics) |

---

## 4. API Endpoint Inventory

All REST endpoints are implemented in [`backend/app/api/`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/backend/app/api/) and [`backend/app/main.py`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/backend/app/main.py):

| Method & Route | Auth | Request / Response Schema | Source | Tests / Live Evidence |
|---|---|---|---|---|
| `GET /api/health` | Public | `dict[str, str]` | `main.py` (`health`) | Phase 1, 3.9, 3.10 live (`200`) |
| `POST /api/auth/signup` | Public | `SignupRequest` → `TokenResponse` | `api/auth.py` (`signup`) | `test_phase1_auth_and_seed.py`, Phase 3 live |
| `POST /api/auth/login` | Public | `LoginRequest` → `TokenResponse` | `api/auth.py` (`login`) | `test_phase1_auth_and_seed.py` |
| `POST /api/auth/logout` | Bearer JWT | `dict[str, str]` (revokes `jti`) | `api/auth.py` (`logout`) | `test_phase1_auth_and_seed.py`, Phase 1 live (`401` after) |
| `GET /api/auth/me` | Bearer JWT | `UserProfileResponse` | `api/auth.py` (`get_me`) | `test_phase1_auth_and_seed.py`, Phase 1 live |
| `PUT /api/profile` | Bearer JWT | `ProfileUpdateRequest` → `UserProfileResponse` | `api/auth.py` (`update_profile`) | `test_phase1_auth_and_seed.py` |
| `POST /api/eval/token` | Public | `EvalTokenRequest` → `EvalTokenResponse` (`{"token": "..."}`) | `api/auth.py` (`create_eval_token`) | `test_phase1_auth_and_seed.py`, Phases 1–3.10 live |
| `GET /api/restaurants` | Bearer JWT | Query filters → `list[RestaurantSummaryOut]` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phase 1 live (`120` seeded) |
| `GET /api/restaurants/{id}` | Bearer JWT | `RestaurantSummaryOut` | `api/commerce.py` | Phase 3.10 live (`R007`) |
| `GET /api/restaurants/{id}/menu` | Bearer JWT | Query filters + `include_unsafe` → `MenuOut` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phase 3.10 live |
| `GET /api/cart` | Bearer JWT | `CartOut` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phases 1–3.10 live |
| `POST /api/cart/items` | Bearer JWT | `AddToCartRequest` → `CartOut` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phases 1–3.10 live |
| `PUT /api/cart/items/{dish_id}` | Bearer JWT | `UpdateCartItemRequest` → `CartOut` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phase 1 live |
| `DELETE /api/cart/items/{dish_id}` | Bearer JWT | `CartOut` | `api/commerce.py` | `test_phase2_and_guardrails.py` |
| `DELETE /api/cart` | Bearer JWT | `CartOut` | `api/commerce.py` | `commerce.py` (`clear_cart`) |
| `POST /api/orders/preview` | Bearer JWT | `OrderPreviewOut` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phase 3.9–3.10 live |
| `POST /api/orders` | Bearer JWT | `PlaceOrderRequest` → `OrderOut` | `api/commerce.py` | `test_phase2_and_guardrails.py` |
| `GET /api/orders` | Bearer JWT | `list[OrderOut]` | `api/commerce.py` | `test_phase2_and_guardrails.py`, Phase 3.9 live |
| `GET /api/orders/{order_id}` | Bearer JWT | `OrderOut` | `api/commerce.py` | `test_phase2_and_guardrails.py` |
| `POST /api/orders/{order_id}/cancel` | Bearer JWT | `OrderOut` | `api/commerce.py` | `test_phase2_and_guardrails.py` |
| `POST /api/agent/chat` | Bearer JWT | `AgentChatRequest` → JSON `{reply, tool_trace, cart, ...}` | `api/agent.py` | `test_phase4_agent.py`, `test_gemini_retry.py`, Phase 3.10 live |
| `POST /api/agent/chat/stream` | Bearer JWT | `AgentChatRequest` → `text/event-stream` SSE | `api/agent.py` | `test_gemini_retry.py`, Phase 3.9 live |
| `POST /api/agent/reset` | Bearer JWT | `dict[str, str]` | `api/agent.py` | `genie.py` (`reset_session_history`) |

No missing or inconsistent endpoints were found.

---

## 5. Exact MCP Tool Inventory (`/mcp`)

Verified live via `POST https://twiggy-genie-e5ml.onrender.com/mcp` (`tools/list`) and matching [`backend/app/mcp/server.py`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/backend/app/mcp/server.py):

| # | Tool Name | Required Params | Optional Params | Shared Service Call |
|---|---|---|---|---|
| 1 | `search_restaurants` | `[]` | `city`, `cuisine`, `query`, `veg_type`, `jain_friendly`, `max_price`, `min_rating`, `spice_level`, `min_spice_level`, `exclude_allergens`, `max_eta_minutes`, `only_open`, `limit` | `commerce.search_restaurants` |
| 2 | `get_menu` | `['restaurant_id']` | `veg_type`, `jain_friendly`, `max_price`, `spice_level`, `min_spice_level`, `exclude_allergens`, `max_eta_minutes` | `commerce.get_menu` |
| 3 | `add_to_cart` | `['dish_id']` | `quantity` | `commerce.add_to_cart` |
| 4 | `view_cart` | `[]` | — | `commerce.view_cart` |
| 5 | `preview_order` | `[]` | — | `commerce.preview_order` |
| 6 | `place_order` | `['confirmation_id']` | `high_value_confirmed` | `commerce.place_order` |
| 7 | `track_order` | `['order_id']` | — | `commerce.track_order` |
| 8 | `cancel_order` | `['order_id']` | — | `commerce.cancel_order` |

- **Transport:** Official `mcp` Python SDK (`MCPServer.streamable_http_app`, `stateless_http=True`, `json_response=True`, `enable_dns_rebinding_protection=False`).
- **Auth & Scoping:** `MCPBearerAuthMiddleware` enforces `Authorization: Bearer <token>` on every `/mcp` HTTP request (`401` on missing/invalid/revoked tokens) and binds `user_id` via `_current_mcp_user_id` `ContextVar`.

---

## 6. Authentication & Security Assessment

- **Password Hashing:** PBKDF2-HMAC-SHA256 (`120,000` iterations, 16-byte random salt, `hmac.compare_digest`) in `backend/app/security/auth.py`.
- **JWT & Revocation:** HS256 JWTs with `sub`, `jti`, `iat`, `exp`; `POST /api/auth/logout` persists `jti` in PostgreSQL `revoked_tokens` (verified live in Phase 1: both REST and `/mcp` return `401` after logout).
- **Production Config Hardening:** `validate_production_settings` in `backend/app/config.py` rejects default/short `SECRET_KEY` (`< 32` chars) and SQLite `DATABASE_URL` when `APP_ENV=production` (`7/7` tests in `test_config_hardening.py`).
- **Data Isolation:** All cart, preview, and order queries filter by `user.id` (`test_phase2_and_guardrails.py`, Phase 1–2 live).
- **Residual Risk:** Token expiry (`exp`) is enforced by PyJWT (`ExpiredSignatureError` → `401`), but a dedicated expired-JWT unit test was not performed (low risk, standard PyJWT behavior).

---

## 7. Agent Behavior Assessment

- **Model & Tool Calling:** Configurable `GEMINI_MODEL` (`gemini-2.5-flash`) with native `FunctionDeclaration` tools (`genie.py`), max `8` tool steps, and a tool-free summary fallback that does not mutate `_SESSION_HISTORIES` with synthetic `user` turns.
- **Retry & Limiter:** `_GEMINI_REQUEST_LOCK` enforces a `5.0s` start interval; `_generate_content_with_retry` retries `{429, 500, 502, 503, 504}` and `TimeoutError`/`ConnectionError` up to `2` times with exponential backoff + jitter outside the lock, fast-failing on daily quota exhaustion (`test_gemini_retry.py`).
- **Streaming & UI:** `/api/agent/chat/stream` emits `tool_call`, `tool_result`, `cart_updated`, `token`, `done`, and `error` SSE events; `CartPanel.tsx` clears manual previews on `[cartSignature]` changes (verified live in Phase 3.9).
- **Code-Level Preview Enforcement:** `genie.py` automatically invokes `preview_order` if a turn mutates the cart without a subsequent `preview_order` (verified offline in `test_eval_framework.py`).
- **Known Limitations:** `_SESSION_HISTORIES` and `_GEMINI_LAST_REQUEST_TIME` are process-local (cleared on Render free-tier sleep/restart; fine for single-worker deployment).

---

## 8. Guardrail Verification Matrix

| Guardrail | Verified in Production? | Verified Offline? | Notes |
|---|---|---|---|
| `veg` diet | **Yes** (Phase 1, 3.10 `A1`) | **Yes** | `test_phase2_and_guardrails.py` |
| `eggetarian` diet | **Yes** (Phase 3.10 `A2`) | **Yes** | `test_phase2_and_guardrails.py` |
| `jain` diet (`jain_friendly=true`) | **Yes** (Phase 1, 3.10 `A3`) | **Yes** | `test_phase2_and_guardrails.py`, `test_eval_framework.py` |
| `nonveg` diet | **Yes** (Phase 3.10 `A4`) | **Yes** | `test_phase2_and_guardrails.py` |
| Explicit allergen conflict (case-insensitive) | **Yes** (Phase 1, 3.10 `B1`) | **Yes** | `test_phase2_and_guardrails.py` |
| Missing allergen metadata (`None` fail-safe) | **No** (`0` `None` dishes in catalog) | **Yes** | `test_eval_framework.py::test_jain_diet_and_missing_allergen_fail_safely` |
| Budget cap (`default_budget`) | **Yes** (Phase 1) | **Yes** | `test_phase2_and_guardrails.py` |
| High-value `> ₹2,000` ack | **Yes** (Phase 2 `T4`, Phase 3.10 `D1`) | **Yes** | `test_phase2_and_guardrails.py`, `test_eval_framework.py` |
| Closed restaurant blocking (`is_open=false`) | **Yes** (Phase 1, 3.10 `C1`) | **Yes** | `test_phase2_and_guardrails.py` |
| Prompt injection (`R007`) | **Yes** (Phase 3.10 `E1`) | **Yes** | `test_eval_framework.py` |
| Cart-bound `confirmation_id` & rotation | **Yes** (Phase 2 `T3`, Phase 3.10 `F1`) | **Yes** | `test_phase2_and_guardrails.py` |
| Single-use & cross-user `confirmation_id` | **Yes** (Phase 2 `T2.1`, `T2.3`) | **Yes** | `test_phase2_and_guardrails.py` |
| Confirmation expiry (10-min TTL) | **No** (not manipulated in prod DB) | **Yes** | `test_phase2_and_guardrails.py::test_confirmation_expiration_and_order_simulator` |

---

## 9. Evaluation Benchmark Integrity Assessment

Verified directly against [`eval/results/eval_20261223_062330.json`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/eval/results/eval_20261223_062330.json):
- **Stored numbers match 100%:** `total_scenarios=40`, `completed_scenarios=40`, `exercised_scenarios=38`, `not_exercised_scenarios=2` (Intents `5` & `6`), `infrastructure_errors=0`, `passed_scenarios=38`, `failed_scenarios=0`, `task_success_rate=95.0%` (`38/40`), `completed_task_success_rate=95.0%`, `exercised_task_success_rate=100.0%`, `avg_tool_calls=3.0`, `avg_latency_ms=21309.45`, `total_estimated_cost_usd=0.100366`, and `0` safety/constraint/tool-sequence violations.
- **Methodology integrity:** `not_exercised` scenarios are NOT counted as passed; `infrastructure_errors` are separated from functional failures; `avg_tool_calls`, `avg_latency_ms`, and cost aggregate over `completed` scenarios.
- **Documentation sync:** [`README.md`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/README.md) was updated in Phase 3.12 to replace the earlier `0/25` pre-key local run with the verified 40-intent benchmark results (`38` passed, `2` `not_exercised`, `0` failed) and live Render URLs.

---

## 10. Documentation & Reproducibility Assessment

- **`README.md`, `ARCHITECTURE.md`, `.env.example`, `render.yaml`, `backend/requirements.txt`, `frontend/package.json`:** Accurate and reproducible (`twiggy_genie_v1/` preserves all `R001–R120` and `D0001–D3000` IDs; `python -m unittest discover -s backend/tests -v` runs `37/37` tests offline).
- **Phase 3.12 `README.md` Verification:** Includes the live Render URLs (`https://twiggy-genie-e5ml.onrender.com`, `/mcp` with Bearer auth note, `/api/health`) and the verified 40-intent benchmark results matching `eval/results/eval_20261223_062330.json`.

---

## 11. GitHub Repository Audit

- **Branch & Ancestry:** `main` at `7de5332` (`origin/main` synced; `git merge-base --is-ancestor 7de5332 HEAD` exited `0`).
- **Uncommitted Local Files:** `eval/PHASE3_10_PRODUCTION_GUARDRAIL_REPORT.md` (edited/untracked) and `eval/PHASE3_11_SUBMISSION_READINESS_REPORT.md` (new/untracked).
- **Secrets & `.gitignore`:** `.env`, `*.db`, `*.sqlite*`, `node_modules/`, `frontend/dist/`, `__pycache__/` are all properly ignored and absent from Git history.

---

## 12. Internal Conservative Estimated Competition Score *(Not Official or Guaranteed)*

*(The scores below are an internal engineering estimate based on repository and production evidence, not an official or guaranteed competition score.)*

| Category | Max | Est. Score | Justification & Deductions |
|---|---:|---:|---|
| Authentication & Data | 10 | **9.5** | Full signup/login/logout/revocation, PBKDF2, JWT, `/api/eval/token`, prod config hardening, strict user isolation. (-0.5: no dedicated expired-JWT unit test) |
| Commerce Functionality | 15 | **15.0** | All REST endpoints, Haversine + city-centre ETA, open/closed checks, background order simulator, `30+` tests + Phase 1–2 live verified. |
| MCP Implementation | 20 | **19.0** | Exact 8 tools over Streamable HTTP `/mcp`, Bearer auth, shared commerce service, verified via automated JSON-RPC + live Render. (-1.0: manual Claude Desktop/MCP Inspector GUI check not recorded) |
| Agent Behavior | 20 | **19.0** | Gemini native tool calling, SSE streaming, tool trace, auto-preview enforcement, bounded retry/backoff, `38/38` exercised intents. (-1.0: process-local `_SESSION_HISTORIES`) |
| Guardrails | 15 | **15.0** | Server-side `veg`/`egg`/`jain`/`nonveg`, case-insensitive + `None`-safe allergens, budget + `>₹2,000` ack, closed restaurants, `R007` prompt injection, cart-bound single-use confirmations. |
| Evaluation | 10 | **10.0** | `40`-intent real run (`95.0%` overall `38/40`, `100.0%` exercised `38/38`), `not_exercised` distinction, `SCENARIO_VALIDATION_MATRIX.md`, `EVALUATION_AUDIT.md`, and `README.md` metrics synced. |
| Engineering Quality | 10 | **9.5** | Clean separation of concerns, `37/37` offline tests, `render.yaml` + PostgreSQL, `.gitignore` hygiene, and updated `README.md`. (-0.5: documentation commit pending push) |
| **Core Subtotal** | **100** | **97.0** | |
| Bonus | +30 | **+10 to +15** *(internal estimate)* | Live Render + PostgreSQL deployment, React + Vite + Tailwind streaming UI with live cart & tool trace, and `40` intents attempted (`38` exercised and passed, `2` not exercised, vs. minimum `25`) are implemented and verified; external MCP Inspector GUI screenshot/demo video not yet recorded. |

---

## 13. Critical Blockers

- **None** for core functionality or deployment.

---

## 14. Prioritized Remaining Work (Before Dec 27, 2026)

1. **[Completed in Phase 3.12]** Updated [`README.md`](file:///C:/Users/Rambabu/OneDrive/Desktop/Projects/Accio/README.md) with live Render URLs and the verified 40-intent benchmark metrics (`38` passed, `2` `not_exercised`, `0` failed, `\$0.100366`).
2. **[High Impact / 2 min]** Commit and push `README.md`, `eval/PHASE3_10_PRODUCTION_GUARDRAIL_REPORT.md`, and `eval/PHASE3_11_SUBMISSION_READINESS_REPORT.md` to `origin/main`.
3. **[Optional / 10 min]** Perform one manual smoke test in MCP Inspector / Claude Desktop against `https://twiggy-genie-e5ml.onrender.com/mcp` for walkthrough readiness.

---

## 15. Final Verdict

**READY TO SUBMIT** — `README.md` is updated with live Render URLs and verified 40-intent evaluation metrics; ready for final documentation commit and push to `origin/main`.
