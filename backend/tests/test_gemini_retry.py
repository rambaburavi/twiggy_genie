"""Offline unit tests for bounded Gemini retry logic and history protection."""

import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from pathlib import Path

import httpx
from google.genai import errors as genai_errors

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.agent import genie
from app.agent.genie import (
    AgentTransientError,
    _GEMINI_REQUEST_LOCK,
    _SESSION_HISTORIES,
    _generate_content_with_retry,
    reset_session_history,
)
from app.config import get_settings
from app.database import Base, engine
from app.main import create_app
from app.scripts.seed_data import seed_database


class _FakePart:
    def __init__(self, text=None, function_call=None):
        self.text = text
        self.function_call = function_call


class _FakeResponse:
    def __init__(self, parts):
        self.candidates = [SimpleNamespace(content=SimpleNamespace(role="model", parts=parts))]
        self.usage_metadata = SimpleNamespace(prompt_token_count=40, candidates_token_count=15)


class TestGeminiRetry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.create_all(bind=engine)
        seed_database()

    def _api_error(self, code: int, msg: str = "err", retry_delay: str | None = None) -> genai_errors.APIError:
        payload = {"error": {"code": code, "message": msg}}
        if retry_delay:
            payload["error"]["details"] = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay}]
        return genai_errors.APIError(code, payload)

    def test_429_503_and_timeout_retry_then_succeed_outside_lock(self) -> None:
        for exc_factory in (
            lambda: self._api_error(429, "RESOURCE_EXHAUSTED", retry_delay="3s"),
            lambda: self._api_error(503, "UNAVAILABLE"),
            lambda: httpx.ReadTimeout("timed out"),
        ):
            attempts = {"n": 0}
            sleeps = []

            def fake_gen(model, contents, config):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise exc_factory()
                return _FakeResponse([_FakePart(text="OK")])

            def fake_sleep(sec: float) -> None:
                # Verify _GEMINI_REQUEST_LOCK is NOT held during backoff sleep
                self.assertFalse(_GEMINI_REQUEST_LOCK.locked())
                sleeps.append(sec)

            fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=fake_gen))
            with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
                res = _generate_content_with_retry(
                    fake_client,
                    "gemini-2.5-flash",
                    [],
                    None,  # type: ignore[arg-type]
                    sleep_fn=fake_sleep,
                    jitter_fn=lambda a, b: 0.25,
                )
            self.assertEqual(attempts["n"], 2)
            self.assertEqual(len(sleeps), 1)
            self.assertEqual(res.candidates[0].content.parts[0].text, "OK")

    def test_exhausted_retries_and_daily_quota_fail_cleanly(self) -> None:
        attempts = {"n": 0}
        sleeps = []

        def always_503(model, contents, config):
            attempts["n"] += 1
            raise self._api_error(503, "UNAVAILABLE")

        fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=always_503))
        with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
            with self.assertRaises(AgentTransientError):
                _generate_content_with_retry(
                    fake_client,
                    "gemini-2.5-flash",
                    [],
                    None,  # type: ignore[arg-type]
                    max_retries=2,
                    sleep_fn=sleeps.append,
                    jitter_fn=lambda a, b: 0.0,
                )
        self.assertEqual(attempts["n"], 3)
        self.assertEqual(sleeps, [2.0, 4.0])

        # Daily quota exhaustion fails immediately without retries
        dq_attempts = {"n": 0}

        def daily_429(model, contents, config):
            dq_attempts["n"] += 1
            raise self._api_error(429, "Quota exceeded for GenerateRequestsPerDayPerProjectPerModel")

        dq_client = SimpleNamespace(models=SimpleNamespace(generate_content=daily_429))
        with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
            with self.assertRaises(AgentTransientError):
                _generate_content_with_retry(
                    dq_client,
                    "gemini-2.5-flash",
                    [],
                    None,  # type: ignore[arg-type]
                    sleep_fn=lambda s: self.fail("Should not sleep on exhausted daily quota"),
                )
        self.assertEqual(dq_attempts["n"], 1)

    def test_non_retryable_400_and_401_fail_immediately(self) -> None:
        for code in (400, 401):
            attempts = {"n": 0}

            def fail_fast(model, contents, config):
                attempts["n"] += 1
                raise self._api_error(code, "bad request or auth")

            fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=fail_fast))
            with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
                with self.assertRaises(genai_errors.APIError):
                    _generate_content_with_retry(
                        fake_client,
                        "gemini-2.5-flash",
                        [],
                        None,  # type: ignore[arg-type]
                        sleep_fn=lambda s: self.fail("Should not retry non-transient error"),
                    )
            self.assertEqual(attempts["n"], 1)

    def test_no_duplicate_tools_and_history_protection(self) -> None:
        with TestClient(create_app()) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
            ).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}
            me = client.get("/api/auth/me", headers=headers).json()
            uid = me["id"]

            # 1. Failure on first model call rolls back unpaired user turn and returns HTTP 503 + SSE error
            reset_session_history(uid, "h1")
            with (
                patch.object(get_settings(), "gemini_api_key", "fake-key"),
                patch("app.agent.genie._wait_for_gemini_slot", return_value=None),
                patch("app.agent.genie.time.sleep", return_value=None),
                patch(
                    "app.agent.genie.genai.Client",
                    return_value=SimpleNamespace(
                        models=SimpleNamespace(
                            generate_content=lambda **kw: (_ for _ in ()).throw(self._api_error(429, "RATE_LIMIT"))
                        )
                    ),
                ),
            ):
                r_503 = client.post("/api/agent/chat", json={"message": "Hi", "session_id": "h1"}, headers=headers)
                self.assertEqual(r_503.status_code, 503)
                self.assertEqual(len(_SESSION_HISTORIES[(uid, "h1")]), 0)

                sse = client.post("/api/agent/chat/stream", json={"message": "Hi", "session_id": "h1"}, headers=headers)
                self.assertEqual(sse.status_code, 200)
                self.assertIn('"type": "error"', sse.text)
                self.assertEqual(len(_SESSION_HISTORIES[(uid, "h1")]), 0)

            # 2. Retry before tool call does not duplicate tool execution, and failure after tool call preserves history
            reset_session_history(uid, "h2")
            step = {"n": 0}

            def flaky_after_tool(model, contents, config):
                step["n"] += 1
                if step["n"] == 1:
                    raise self._api_error(503, "UNAVAILABLE")
                if step["n"] == 2:
                    return _FakeResponse([_FakePart(function_call=SimpleNamespace(name="add_to_cart", args={"dish_id": "D0001", "quantity": 1}))])
                raise self._api_error(503, "UNAVAILABLE")

            with (
                patch.object(get_settings(), "gemini_api_key", "fake-key"),
                patch("app.agent.genie._wait_for_gemini_slot", return_value=None),
                patch("app.agent.genie.time.sleep", return_value=None),
                patch("app.agent.genie.genai.Client", return_value=SimpleNamespace(models=SimpleNamespace(generate_content=flaky_after_tool))),
            ):
                r_fail = client.post("/api/agent/chat", json={"message": "Add D0001", "session_id": "h2"}, headers=headers)
                self.assertEqual(r_fail.status_code, 503)
                # Cart has exactly 1 item (not duplicated!) and prior tool history is preserved cleanly ending with model turn
                cart = client.get("/api/cart", headers=headers).json()
                self.assertEqual(cart["item_count"], 1)
                hist = _SESSION_HISTORIES[(uid, "h2")]
                self.assertGreater(len(hist), 2)
                self.assertEqual(hist[-1].role, "model")

    def test_both_call_sites_use_retry_helper(self) -> None:
        with TestClient(create_app()) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            ).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}
            me = client.get("/api/auth/me", headers=headers).json()
            reset_session_history(me["id"], "fallback_test")

            calls = {"n": 0}

            def always_tool_then_summary(model, contents, config):
                calls["n"] += 1
                # First call (main loop, max_steps=1) returns a tool call; second call is summary fallback
                if calls["n"] == 1:
                    return _FakeResponse([_FakePart(function_call=SimpleNamespace(name="view_cart", args={}))])
                if calls["n"] == 2:
                    raise self._api_error(503, "UNAVAILABLE")
                return _FakeResponse([_FakePart(text="Your cart is currently empty.")])

            with (
                patch.object(get_settings(), "gemini_api_key", "fake-key"),
                patch("app.agent.genie._wait_for_gemini_slot", return_value=None),
                patch("app.agent.genie.time.sleep", return_value=None),
                patch("app.agent.genie.genai.Client", return_value=SimpleNamespace(models=SimpleNamespace(generate_content=always_tool_then_summary))),
                patch("app.agent.genie.run_agent_turn_stream", wraps=genie.run_agent_turn_stream),
            ):
                # Call run_agent_turn_stream directly with max_steps=1 to force summary fallback
                from app.database import SessionLocal
                from app.models.user import User

                db = SessionLocal()
                try:
                    u = db.query(User).filter(User.id == me["id"]).first()
                    events = list(genie.run_agent_turn_stream(db, u, "check cart", session_id="fallback_test", max_steps=1))
                finally:
                    db.close()
                done_evt = [e for e in events if e.get("type") == "done"][0]
                self.assertEqual(done_evt["reply"], "Your cart is currently empty.")
                self.assertEqual(calls["n"], 3)

    def _assert_history_valid_and_paired(self, hist: list) -> None:
        """Verify alternating roles (no consecutive user turns) and 1:1 function_call/function_response pairing."""
        for idx in range(len(hist)):
            if idx > 0:
                self.assertNotEqual(
                    (hist[idx - 1].role, hist[idx].role),
                    ("user", "user"),
                    f"Consecutive user turns at index {idx - 1} and {idx}",
                )
            fc_names = [
                p.function_call.name
                for p in (hist[idx].parts or [])
                if getattr(p, "function_call", None) is not None
            ]
            if fc_names:
                self.assertLess(idx + 1, len(hist), "function_call missing following function_response")
                fr_names = [
                    p.function_response.name
                    for p in (hist[idx + 1].parts or [])
                    if getattr(p, "function_response", None) is not None
                ]
                self.assertEqual(fc_names, fr_names)

    def test_summary_fallback_failure_preserves_valid_history_and_next_turn(self) -> None:
        with TestClient(create_app()) as client:
            tok = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
            ).json()["token"]
            headers = {"Authorization": f"Bearer {tok}"}
            me = client.get("/api/auth/me", headers=headers).json()
            uid = me["id"]
            reset_session_history(uid, "sum_fail")

            step = {"n": 0}

            def tool_then_summary_fail_then_next_turn(model, contents, config):
                step["n"] += 1
                # Call 1 (max_steps=1): returns view_cart tool call
                if step["n"] == 1:
                    return _FakeResponse([_FakePart(function_call=SimpleNamespace(name="view_cart", args={}))])
                # Calls 2..4 (summary fallback): fail all 3 attempts with 503
                if step["n"] in (2, 3, 4):
                    raise self._api_error(503, "UNAVAILABLE")
                # Call 5 (subsequent user turn): succeeds cleanly
                return _FakeResponse([_FakePart(text="Continuing safely from your prior turn.")])

            from app.database import SessionLocal
            from app.models.user import User

            with (
                patch.object(get_settings(), "gemini_api_key", "fake-key"),
                patch("app.agent.genie._wait_for_gemini_slot", return_value=None),
                patch("app.agent.genie.time.sleep", return_value=None),
                patch("app.agent.genie.genai.Client", return_value=SimpleNamespace(models=SimpleNamespace(generate_content=tool_then_summary_fail_then_next_turn))),
            ):
                db = SessionLocal()
                try:
                    u = db.query(User).filter(User.id == uid).first()
                    with self.assertRaises(AgentTransientError):
                        list(genie.run_agent_turn_stream(db, u, "check cart", session_id="sum_fail", max_steps=1))
                finally:
                    db.close()

                hist = _SESSION_HISTORIES[(uid, "sum_fail")]
                self._assert_history_valid_and_paired(hist)
                self.assertEqual(hist[-1].role, "model")

                # Subsequent user turn succeeds using the preserved history
                next_turn = client.post(
                    "/api/agent/chat",
                    json={"message": "What about now?", "session_id": "sum_fail"},
                    headers=headers,
                )
                self.assertEqual(next_turn.status_code, 200)
                self.assertEqual(next_turn.json()["reply"], "Continuing safely from your prior turn.")
                self._assert_history_valid_and_paired(_SESSION_HISTORIES[(uid, "sum_fail")])

    def test_500_502_504_connection_error_and_retry_delay_clamping(self) -> None:
        # 1. Transient 500, 502, 504 and ConnectionError recover
        for exc_factory in (
            lambda: self._api_error(500, "INTERNAL"),
            lambda: self._api_error(502, "BAD_GATEWAY"),
            lambda: self._api_error(504, "DEADLINE_EXCEEDED"),
            lambda: ConnectionError("connection reset"),
        ):
            attempts = {"n": 0}

            def flaky(model, contents, config):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise exc_factory()
                return _FakeResponse([_FakePart(text="Recovered")])

            fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=flaky))
            with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
                res = _generate_content_with_retry(
                    fake_client,
                    "gemini-2.5-flash",
                    [],
                    None,  # type: ignore[arg-type]
                    sleep_fn=lambda s: None,
                    jitter_fn=lambda a, b: 0.0,
                )
            self.assertEqual(attempts["n"], 2)
            self.assertEqual(res.candidates[0].content.parts[0].text, "Recovered")

        # 2. retryDelay "3s" overrides default base_delay=2.0, and "60s" clamps to 15.0s
        for server_delay, expected_sleep in (("3s", 3.0), ("60s", 15.0)):
            sleeps: list[float] = []
            calls = {"n": 0}

            def delayed(model, contents, config):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise self._api_error(429, "RATE_LIMIT", retry_delay=server_delay)
                return _FakeResponse([_FakePart(text="OK")])

            fake_client = SimpleNamespace(models=SimpleNamespace(generate_content=delayed))
            with patch("app.agent.genie._wait_for_gemini_slot", return_value=None):
                _generate_content_with_retry(
                    fake_client,
                    "gemini-2.5-flash",
                    [],
                    None,  # type: ignore[arg-type]
                    base_delay=2.0,
                    sleep_fn=sleeps.append,
                    jitter_fn=lambda a, b: 0.0,
                )
            self.assertEqual(sleeps, [expected_sleep])


if __name__ == "__main__":
    unittest.main()
