"""Tests del modulo piloto PulsoMensual (prospeccion B2B mensual + puente RGPD a INSAIDR)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from cli import main as cli_main
from core.config import load_config
from core.db import apply_migrations, connect_db
from core.insaidr_bridge import build_insaidr_monthly_batch, validate_rgpd_record
from core.registry import create_item, list_items, load_modules, seed_demo_data
from core.server import start_server


class PulsoMensualTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gruia-pulso-test-"))
        self.repo_root = Path(__file__).resolve().parent.parent
        self.modules_copy = self.tmp / "modules"
        shutil.copytree(self.repo_root / "modules", self.modules_copy)
        self.cfg = load_config(
            base_dir=self.repo_root,
            env_overrides={
                "GRUIA_DB_PATH": str(self.tmp / "data" / "pulso.db"),
                "GRUIA_BACKUP_DIR": str(self.tmp / "backups"),
                "GRUIA_MODULES_DIR": str(self.modules_copy),
                "GRUIA_HOST": "127.0.0.1",
                "GRUIA_PORT": "0",
                "GRUIA_AUTH_MODE": "local",
                "GRUIA_COMPANY_NAME": "Consultora Prueba SL",
                "GRUIA_SESSION_SECRET": "test-secret-pulso-only-unit",
            },
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rgpd_guardrails_block_scraping_missing_source_and_opt_out(self) -> None:
        ok_item = {
            "id": 1,
            "status": "aprobado_insaidr",
            "contact": "direccion@empresa-ejemplo.invalid",
            "data": {
                "origen_dato": "Web corporativa /aviso-legal",
                "base_legal": "interes_legitimo_b2b_art_19_lopdgdd",
                "opt_out": False,
            },
        }
        self.assertEqual(validate_rgpd_record(ok_item), (True, None))

        scraping_item = {
            "id": 2,
            "status": "aprobado_insaidr",
            "contact": "persona@empresa.invalid",
            "data": {"origen_dato": "Scraping automatico de LinkedIn"},
        }
        self.assertEqual(validate_rgpd_record(scraping_item), (False, "origen_prohibido_scraping"))

        no_source = {
            "id": 3,
            "status": "aprobado_insaidr",
            "contact": "persona@empresa.invalid",
            "data": {"origen_dato": ""},
        }
        self.assertEqual(validate_rgpd_record(no_source), (False, "falta_origen_dato"))

        opted_out = {
            "id": 4,
            "status": "aprobado_insaidr",
            "contact": "persona@empresa.invalid",
            "data": {"origen_dato": "Feria B2B Madrid", "opt_out": True},
        }
        self.assertEqual(validate_rgpd_record(opted_out), (False, "opt_out_o_descartado"))

    def test_batch_export_is_deterministic_and_never_auto_sends(self) -> None:
        conn = connect_db(self.cfg.db_path)
        apply_migrations(conn)
        modules = load_modules(self.cfg.modules_dir)
        seed_demo_data(conn, modules)

        # Add an invalid scraping item that must be excluded even if marked aprobado_insaidr
        create_item(
            conn,
            module=modules["prospeccion-mensual"],
            company_name=self.cfg.company_name,
            title="Cuenta bloqueada por scraping",
            subtitle="Test",
            contact="bloqueado@ejemplo.invalid",
            amount_eur=1000,
            status="aprobado_insaidr",
            data={
                "cliente": "Test",
                "empresa": "Bloqueada SL",
                "concepto": "test",
                "mes_lote": "2026-12",
                "origen_dato": "extension scraping linkedin",
            },
        )
        items = list_items(conn, "prospeccion-mensual")
        conn.close()

        b1 = build_insaidr_monthly_batch(items, company_name=self.cfg.company_name, month="2026-12")
        b2 = build_insaidr_monthly_batch(items, company_name=self.cfg.company_name, month="2026-12")

        self.assertEqual(b1["schema_version"], "gruia.insaidr_monthly_batch.v1")
        self.assertTrue(b1["requires_human_approval"])
        self.assertFalse(b1["auto_send"])
        self.assertFalse(b1["rgpd_compliance"]["linkedin_scraping"])
        self.assertEqual(b1["idempotency_key"], b2["idempotency_key"])
        self.assertEqual(b1["summary"]["exported_count"], 1)
        self.assertGreaterEqual(b1["summary"]["excluded_count"], 3)
        reasons = {e["reason"] for e in b1["excluded"]}
        self.assertIn("origen_prohibido_scraping", reasons)

        # Including drafts should also include borrador_listo
        b_drafts = build_insaidr_monthly_batch(
            items, company_name=self.cfg.company_name, month="2026-12", include_drafts=True
        )
        self.assertEqual(b_drafts["summary"]["exported_count"], 2)

    def test_http_endpoint_and_cli_export_insaidr(self) -> None:
        server, app = start_server(self.cfg)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/api/modules/prospeccion-mensual/insaidr-batch?month=2026-12"
            with urllib.request.urlopen(url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                payload = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(payload["requires_human_approval"])
                self.assertFalse(payload["auto_send"])
                self.assertEqual(payload["summary"]["exported_count"], 1)

            bad_url = f"http://127.0.0.1:{port}/api/modules/prospeccion-mensual/insaidr-batch?month=2026-99"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad_url, timeout=5)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            server.shutdown()
            server.server_close()
            app.close()

        out_file = self.tmp / "lote-2026-12.json"
        old = dict(os.environ)
        os.environ["GRUIA_DB_PATH"] = str(self.cfg.db_path)
        os.environ["GRUIA_BACKUP_DIR"] = str(self.cfg.backup_dir)
        os.environ["GRUIA_MODULES_DIR"] = str(self.modules_copy)
        os.environ["GRUIA_COMPANY_NAME"] = self.cfg.company_name
        try:
            rc = cli_main(["export-insaidr", "--month", "2026-12", "--out", str(out_file)])
            self.assertEqual(rc, 0)
            written = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(written["summary"]["exported_count"], 1)
            self.assertTrue(written["requires_human_approval"])
        finally:
            os.environ.clear()
            os.environ.update(old)


if __name__ == "__main__":
    unittest.main()
