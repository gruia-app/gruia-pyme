"""Contratos de configuracion de los modos de acceso."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core.config import load_config


class SessionSecretConfigTests(unittest.TestCase):
    def test_login_requires_explicit_non_default_secret(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            for secret in (None, "", "   ", "gruia-pyme-local-secret", " gruia-pyme-local-secret ", "cambia-esta-clave-local-antes-de-compartir", " cambia-esta-clave-local-antes-de-compartir "):
                env = {"GRUIA_AUTH_MODE": "login"}
                if secret is not None:
                    env["GRUIA_SESSION_SECRET"] = secret
                with self.subTest(secret=secret), patch.dict(os.environ, env, clear=True):
                    with self.assertRaisesRegex(ValueError, "GRUIA_SESSION_SECRET"):
                        load_config(base_dir=Path(directory))

    def test_login_rejects_public_secret_from_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for secret in ("", "cambia-esta-clave-local-antes-de-compartir"):
                (root / ".env").write_text(
                    f"GRUIA_AUTH_MODE=login\nGRUIA_SESSION_SECRET={secret}\n",
                    encoding="utf-8",
                )
                with self.subTest(secret=secret), patch.dict(os.environ, {}, clear=True):
                    with self.assertRaisesRegex(ValueError, "GRUIA_SESSION_SECRET"):
                        load_config(base_dir=root)

    def test_valid_login_secret_and_default_local_mode(self) -> None:
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            root = Path(directory)
            self.assertEqual(load_config(base_dir=root).auth_mode, "local")
            cfg = load_config(
                base_dir=root,
                env_overrides={
                    "GRUIA_AUTH_MODE": "login",
                    "GRUIA_SESSION_SECRET": "unit-test-config-value",
                },
            )
            self.assertEqual(cfg.auth_mode, "login")
            self.assertEqual(cfg.session_secret, "unit-test-config-value")
