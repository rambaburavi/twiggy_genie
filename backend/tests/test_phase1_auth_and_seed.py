"""Phase 1 tests: dataset seeding, auth signup/login/logout, profile, and /api/eval/token."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import create_app
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.scripts.seed_data import seed_database


class TestPhase1AuthAndSeed(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        Base.metadata.create_all(bind=engine)
        seed_database()
        cls.client = TestClient(create_app())

    def test_dataset_seeded_with_exact_counts_and_ids(self) -> None:
        db = SessionLocal()
        try:
            self.assertEqual(db.query(Restaurant).count(), 120)
            self.assertEqual(db.query(Dish).count(), 3000)
            r001 = db.query(Restaurant).filter(Restaurant.id == "R001").first()
            d0001 = db.query(Dish).filter(Dish.id == "D0001").first()
            self.assertIsNotNone(r001)
            self.assertIsNotNone(d0001)
            self.assertEqual(d0001.restaurant_id, "R001")
        finally:
            db.close()

    def test_signup_login_profile_and_logout(self) -> None:
        email = "phase1_user@example.com"
        resp = self.client.post(
            "/api/auth/signup",
            json={
                "email": email,
                "name": "Phase One",
                "password": "password123",
                "diet": "Jain",
                "allergens": ["Peanut", "Dairy"],
                "city": "Mumbai",
                "address": "Bandra West",
                "default_budget": 650,
            },
        )
        if resp.status_code == 409:
            resp = self.client.post("/api/auth/login", json={"email": email, "password": "password123"})
        self.assertIn(resp.status_code, (200, 201))
        data = resp.json()
        token = data["access_token"]
        self.assertEqual(data["user"]["diet"], "jain")
        self.assertEqual(data["user"]["allergens"], ["peanut", "dairy"])

        headers = {"Authorization": f"Bearer {token}"}
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["email"], email)

        upd = self.client.put("/api/profile", json={"default_budget": 900, "city": "Pune"}, headers=headers)
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["default_budget"], 900)
        self.assertEqual(upd.json()["city"], "Pune")

        out = self.client.post("/api/auth/logout", headers=headers)
        self.assertEqual(out.status_code, 200)

        me_after = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me_after.status_code, 401)

    def test_eval_token_contract(self) -> None:
        r1 = self.client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        self.assertEqual(r1.status_code, 200)
        t1 = r1.json()["token"]
        self.assertTrue(isinstance(t1, str) and len(t1) > 20)

        r2 = self.client.post(
            "/api/eval/token",
            json={"diet": "eggetarian", "allergens": ["shellfish"], "city": "Jaipur", "budget": 750},
        )
        self.assertEqual(r2.status_code, 200)
        t2 = r2.json()["token"]
        self.assertNotEqual(t1, t2)

        me1 = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {t1}"})
        me2 = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {t2}"})
        self.assertEqual(me1.status_code, 200)
        self.assertEqual(me2.status_code, 200)
        self.assertNotEqual(me1.json()["id"], me2.json()["id"])
        self.assertEqual(me2.json()["diet"], "eggetarian")
        self.assertEqual(me2.json()["city"], "Jaipur")
        self.assertEqual(me2.json()["default_budget"], 750)


if __name__ == "__main__":
    unittest.main()
