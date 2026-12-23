"""Phase 3 tests: Remote Streamable HTTP MCP server at /mcp."""

import json
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import create_app
from app.scripts.seed_data import seed_database

REQUIRED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


class TestPhase3MCP(unittest.TestCase):
    def setUp(self) -> None:
        Base.metadata.create_all(bind=engine)
        seed_database()

    def _mcp_post(self, client: TestClient, payload: dict, token: str | None = None):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return client.post("/mcp", json=payload, headers=headers)

    def test_mcp_auth_tools_and_end_to_end_order(self) -> None:
        with TestClient(create_app()) as client:
            # 1. Missing token -> 401
            unauth = self._mcp_post(
                client,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            self.assertEqual(unauth.status_code, 401)

            # 2. Invalid token -> 401
            bad_auth = self._mcp_post(
                client,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                token="invalid.jwt.token",
            )
            self.assertEqual(bad_auth.status_code, 401)

            # 3. Get valid eval token
            tok_resp = client.post(
                "/api/eval/token",
                json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000},
            )
            self.assertEqual(tok_resp.status_code, 200)
            token = tok_resp.json()["token"]

            # 4. Initialize MCP session
            init_resp = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {"name": "test-client", "version": "1.0.0"},
                    },
                },
                token=token,
            )
            self.assertEqual(init_resp.status_code, 200)

            # 5. List tools and verify exact 8 required names
            tools_resp = self._mcp_post(
                client,
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                token=token,
            )
            self.assertEqual(tools_resp.status_code, 200)
            tool_names = {t["name"] for t in tools_resp.json()["result"]["tools"]}
            self.assertEqual(tool_names, REQUIRED_TOOLS)

            # 6. Call search_restaurants
            search_resp = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "search_restaurants", "arguments": {"city": "Bengaluru", "limit": 5}},
                },
                token=token,
            )
            self.assertEqual(search_resp.status_code, 200)
            self.assertFalse(search_resp.json()["result"].get("isError", False))

            # 7. Call get_menu on R001
            menu_resp = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
                },
                token=token,
            )
            self.assertEqual(menu_resp.status_code, 200)
            menu_data = json.loads(menu_resp.json()["result"]["content"][0]["text"])
            self.assertEqual(menu_data["restaurant"]["id"], "R001")

            # 8. Attempt to add nonveg dish D0002 for veg user -> isError=True
            bad_add = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0002", "quantity": 1}},
                },
                token=token,
            )
            self.assertEqual(bad_add.status_code, 200)
            self.assertTrue(bad_add.json()["result"].get("isError", False))

            # 9. Add veg dish D0001 -> view_cart -> preview_order -> place_order -> track_order -> cancel_order
            add_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 6,
                    "method": "tools/call",
                    "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
                },
                token=token,
            )
            self.assertFalse(add_ok.json()["result"].get("isError", False))

            view_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "view_cart", "arguments": {}},
                },
                token=token,
            )
            cart_data = json.loads(view_ok.json()["result"]["content"][0]["text"])
            self.assertEqual(cart_data["item_count"], 1)

            prev_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "preview_order", "arguments": {}},
                },
                token=token,
            )
            prev_data = json.loads(prev_ok.json()["result"]["content"][0]["text"])
            conf_id = prev_data["confirmation_id"]

            place_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 9,
                    "method": "tools/call",
                    "params": {"name": "place_order", "arguments": {"confirmation_id": conf_id}},
                },
                token=token,
            )
            order_data = json.loads(place_ok.json()["result"]["content"][0]["text"])
            order_id = order_data["id"]
            self.assertEqual(order_data["status"], "PLACED")

            track_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 10,
                    "method": "tools/call",
                    "params": {"name": "track_order", "arguments": {"order_id": order_id}},
                },
                token=token,
            )
            self.assertEqual(json.loads(track_ok.json()["result"]["content"][0]["text"])["id"], order_id)

            cancel_ok = self._mcp_post(
                client,
                {
                    "jsonrpc": "2.0",
                    "id": 11,
                    "method": "tools/call",
                    "params": {"name": "cancel_order", "arguments": {"order_id": order_id}},
                },
                token=token,
            )
            self.assertEqual(json.loads(cancel_ok.json()["result"]["content"][0]["text"])["status"], "CANCELLED")


if __name__ == "__main__":
    unittest.main()
