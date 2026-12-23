"""Automated tests for production configuration hardening (SECRET_KEY & DATABASE_URL)."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings


class TestConfigHardening(unittest.TestCase):
    def _make_settings(self, **kwargs) -> Settings:
        with patch.dict(os.environ, {}, clear=True):
            return Settings(_env_file=None, **kwargs)

    def test_production_rejects_default_secret(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self._make_settings(
                app_env="production",
                secret_key="dev-insecure-secret-change-in-production",
                database_url="postgresql://user:pass@localhost:5432/twiggy",
            )
        self.assertIn("SECRET_KEY", str(ctx.exception))
        self.assertNotIn("dev-insecure-secret-change-in-production", str(ctx.exception))

    def test_production_rejects_short_secret(self) -> None:
        short_secret = "short-secret-123"
        with self.assertRaises(ValidationError) as ctx:
            self._make_settings(
                app_env="production",
                secret_key=short_secret,
                database_url="postgresql://user:pass@localhost:5432/twiggy",
            )
        self.assertIn("SECRET_KEY", str(ctx.exception))
        self.assertNotIn(short_secret, str(ctx.exception))

    def test_production_rejects_missing_database_url(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self._make_settings(
                app_env="production",
                secret_key="a-very-strong-production-secret-key-32chars",
            )
        self.assertIn("DATABASE_URL", str(ctx.exception))

    def test_production_rejects_sqlite_database_url(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            self._make_settings(
                app_env="production",
                secret_key="a-very-strong-production-secret-key-32chars",
                database_url="sqlite:///./twiggy_genie.db",
            )
        self.assertIn("SQLite", str(ctx.exception))

    def test_production_accepts_valid_postgres_and_secret(self) -> None:
        from sqlalchemy import create_engine

        s = self._make_settings(
            app_env="production",
            secret_key="a-very-strong-production-secret-key-32chars",
            database_url="postgresql://user:pass@db.example.com:5432/twiggy",
        )
        self.assertEqual(s.app_env, "production")
        self.assertEqual(
            s.normalized_database_url,
            "postgresql+psycopg2://user:pass@db.example.com:5432/twiggy",
        )
        engine = create_engine(s.normalized_database_url)
        self.assertEqual(engine.dialect.driver, "psycopg2")
        engine.dispose()

    def test_development_defaults_still_accepted(self) -> None:
        s = self._make_settings()
        self.assertEqual(s.app_env, "development")
        self.assertEqual(s.secret_key, "dev-insecure-secret-change-in-production")
        self.assertTrue(s.normalized_database_url.startswith("sqlite:///"))

    def test_postgres_scheme_normalization(self) -> None:
        s = self._make_settings(
            app_env="production",
            secret_key="a-very-strong-production-secret-key-32chars",
            database_url="postgres://user:pass@db.example.com:5432/twiggy",
        )
        self.assertEqual(
            s.normalized_database_url,
            "postgresql+psycopg2://user:pass@db.example.com:5432/twiggy",
        )


if __name__ == "__main__":
    unittest.main()
