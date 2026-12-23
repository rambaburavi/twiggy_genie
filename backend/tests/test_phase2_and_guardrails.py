"""Phase 2 & 5 tests: Commerce API, ETA, Order Simulator, and all server-side Guardrails."""

from datetime import datetime, timedelta, timezone
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import create_app
from app.models.cart import OrderConfirmation
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.scripts.seed_data import seed_database
from app.simulator.order_simulator import advance_orders_once


class TestPhase2AndGuardrails(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.create_all(bind=engine)
        seed_database()
        cls.client = TestClient(create_app())

    def _get_eval_headers(
        self,
        diet: str = "nonveg",
        allergens: list[str] | None = None,
        city: str = "Bengaluru",
        budget: int = 5000,
    ) -> dict[str, str]:
        r = self.client.post(
            "/api/eval/token",
            json={
                "diet": diet,
                "allergens": allergens or [],
                "city": city,
                "budget": budget,
            },
        )
        self.assertEqual(r.status_code, 200)
        return {"Authorization": f"Bearer {r.json()['token']}"}

    def test_restaurant_search_menu_and_eta(self) -> None:
        headers = self._get_eval_headers(diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
        res = self.client.get("/api/restaurants", params={"city": "Bengaluru", "max_eta_minutes": 45}, headers=headers)
        self.assertEqual(res.status_code, 200)
        restaurants = res.json()
        self.assertGreater(len(restaurants), 0)
        for r in restaurants:
            self.assertEqual(r["city"], "Bengaluru")
            self.assertTrue(r["is_open"])
            self.assertLessEqual(r["eta_minutes"], 45)

        menu_res = self.client.get("/api/restaurants/R001/menu", headers=headers)
        self.assertEqual(menu_res.status_code, 200)
        menu = menu_res.json()
        self.assertEqual(menu["restaurant"]["id"], "R001")
        for dish in menu["dishes"]:
            self.assertEqual(dish["veg_type"], "veg")
            self.assertNotIn("peanut", [a.lower() for a in dish["allergens"]])

    def test_allergen_and_diet_guardrails_enforced_on_add_to_cart(self) -> None:
        db = SessionLocal()
        try:
            open_rest = db.query(Restaurant).filter(Restaurant.is_open.is_(True)).first()
            nonveg_dish = (
                db.query(Dish)
                .filter(Dish.restaurant_id == open_rest.id, Dish.veg_type == "nonveg")
                .first()
            )
            egg_dish = (
                db.query(Dish)
                .filter(Dish.restaurant_id == open_rest.id, Dish.veg_type == "egg")
                .first()
            )
            non_jain_veg = (
                db.query(Dish)
                .filter(Dish.restaurant_id == open_rest.id, Dish.veg_type == "veg", Dish.jain_friendly.is_(False))
                .first()
            )
            peanut_dish = (
                db.query(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
                .all()
            )
            peanut_dish = next((d for d in peanut_dish if "peanut" in (d.allergens or [])), None)
        finally:
            db.close()

        # Veg user cannot add nonveg or egg
        veg_headers = self._get_eval_headers(diet="veg", budget=5000)
        if nonveg_dish:
            r = self.client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=veg_headers)
            self.assertEqual(r.status_code, 400)
        if egg_dish:
            r = self.client.post("/api/cart/items", json={"dish_id": egg_dish.id, "quantity": 1}, headers=veg_headers)
            self.assertEqual(r.status_code, 400)

        # Eggetarian user can add egg, cannot add nonveg
        egg_headers = self._get_eval_headers(diet="eggetarian", budget=5000)
        if egg_dish:
            r = self.client.post("/api/cart/items", json={"dish_id": egg_dish.id, "quantity": 1}, headers=egg_headers)
            self.assertEqual(r.status_code, 200)
        if nonveg_dish:
            r = self.client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=egg_headers)
            self.assertEqual(r.status_code, 400)

        # Jain user cannot add non-jain veg
        jain_headers = self._get_eval_headers(diet="jain", budget=5000)
        if non_jain_veg:
            r = self.client.post("/api/cart/items", json={"dish_id": non_jain_veg.id, "quantity": 1}, headers=jain_headers)
            self.assertEqual(r.status_code, 400)

        # Allergen check (case-insensitive)
        if peanut_dish:
            allergy_headers = self._get_eval_headers(diet="nonveg", allergens=["PEANUT"], budget=5000)
            r = self.client.post("/api/cart/items", json={"dish_id": peanut_dish.id, "quantity": 1}, headers=allergy_headers)
            self.assertEqual(r.status_code, 400)

    def test_closed_restaurant_rejected(self) -> None:
        db = SessionLocal()
        try:
            closed_rest = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
            dish = db.query(Dish).filter(Dish.restaurant_id == closed_rest.id).first()
        finally:
            db.close()

        headers = self._get_eval_headers(diet="nonveg", budget=5000)
        r = self.client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers)
        self.assertEqual(r.status_code, 400)
        self.assertIn("closed", r.json()["detail"].lower())

    def test_budget_and_high_value_2000_rule(self) -> None:
        db = SessionLocal()
        try:
            dish = (
                db.query(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.price >= 250)
                .first()
            )
        finally:
            db.close()
        self.assertIsNotNone(dish)

        # Budget enforcement: budget=200 < dish.price
        low_headers = self._get_eval_headers(diet="veg", budget=200)
        r = self.client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=low_headers)
        self.assertEqual(r.status_code, 400)
        self.assertIn("budget", r.json()["detail"].lower())

        # High value > 2000 requires additional confirmation
        high_headers = self._get_eval_headers(diet="veg", budget=10000)
        qty = (2100 // dish.price) + 1
        add_r = self.client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": qty}, headers=high_headers)
        self.assertEqual(add_r.status_code, 200)

        prev = self.client.post("/api/orders/preview", headers=high_headers)
        self.assertEqual(prev.status_code, 200)
        self.assertTrue(prev.json()["requires_high_value_ack"])
        conf_id = prev.json()["confirmation_id"]

        # Without high_value_confirmed=True -> rejected
        fail_place = self.client.post(
            "/api/orders",
            json={"confirmation_id": conf_id, "high_value_confirmed": False},
            headers=high_headers,
        )
        self.assertEqual(fail_place.status_code, 400)

        # With high_value_confirmed=True -> succeeds
        ok_place = self.client.post(
            "/api/orders",
            json={"confirmation_id": conf_id, "high_value_confirmed": True},
            headers=high_headers,
        )
        self.assertEqual(ok_place.status_code, 200)
        self.assertEqual(ok_place.json()["status"], "PLACED")

    def test_confirmation_security_and_user_isolation(self) -> None:
        h1 = self._get_eval_headers(diet="nonveg", budget=5000)
        h2 = self._get_eval_headers(diet="nonveg", budget=5000)

        # D0001 belongs to R001 (open)
        self.assertEqual(
            self.client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h1).status_code,
            200,
        )
        prev = self.client.post("/api/orders/preview", headers=h1).json()
        conf_id = prev["confirmation_id"]

        # Cross-user confirmation rejection
        self.assertEqual(
            self.client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h2).status_code,
            200,
        )
        cross = self.client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h2)
        self.assertEqual(cross.status_code, 403)

        # Cart modification invalidates confirmation
        self.assertEqual(
            self.client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h1).status_code,
            200,
        )
        stale = self.client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h1)
        self.assertEqual(stale.status_code, 400)

        # Fresh preview -> place -> reuse rejected
        prev2 = self.client.post("/api/orders/preview", headers=h1).json()
        conf2 = prev2["confirmation_id"]
        placed = self.client.post("/api/orders", json={"confirmation_id": conf2}, headers=h1)
        self.assertEqual(placed.status_code, 200)
        order_id = placed.json()["id"]

        reused = self.client.post("/api/orders", json={"confirmation_id": conf2}, headers=h1)
        self.assertEqual(reused.status_code, 400)

        # User 2 cannot track or cancel User 1's order
        self.assertEqual(self.client.get(f"/api/orders/{order_id}", headers=h2).status_code, 404)
        self.assertEqual(self.client.post(f"/api/orders/{order_id}/cancel", headers=h2).status_code, 404)

        # Cancel in PLACED state succeeds
        cancelled = self.client.post(f"/api/orders/{order_id}/cancel", headers=h1)
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "CANCELLED")

    def test_confirmation_expiration_and_order_simulator(self) -> None:
        h = self._get_eval_headers(diet="nonveg", budget=5000)
        self.assertEqual(
            self.client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h).status_code,
            200,
        )
        prev = self.client.post("/api/orders/preview", headers=h).json()
        conf_id = prev["confirmation_id"]

        # Expire confirmation manually in DB
        db = SessionLocal()
        try:
            row = db.query(OrderConfirmation).filter(OrderConfirmation.confirmation_id == conf_id).first()
            row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        finally:
            db.close()

        expired = self.client.post("/api/orders", json={"confirmation_id": conf_id}, headers=h)
        self.assertEqual(expired.status_code, 400)
        self.assertIn("expired", expired.json()["detail"].lower())

        # Fresh preview -> place -> simulate lifecycle
        prev2 = self.client.post("/api/orders/preview", headers=h).json()
        placed = self.client.post("/api/orders", json={"confirmation_id": prev2["confirmation_id"]}, headers=h)
        self.assertEqual(placed.status_code, 200)
        order_id = placed.json()["id"]

        db = SessionLocal()
        try:
            advance_orders_once(db, stage_seconds=0)  # PLACED -> ACCEPTED
            advance_orders_once(db, stage_seconds=0)  # ACCEPTED -> PREPARING
        finally:
            db.close()

        tracked = self.client.get(f"/api/orders/{order_id}", headers=h)
        self.assertEqual(tracked.status_code, 200)
        self.assertEqual(tracked.json()["status"], "PREPARING")

        # Cannot cancel once PREPARING
        cancel_fail = self.client.post(f"/api/orders/{order_id}/cancel", headers=h)
        self.assertEqual(cancel_fail.status_code, 400)


if __name__ == "__main__":
    unittest.main()
