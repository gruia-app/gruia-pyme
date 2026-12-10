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
import urllib.parse
import urllib.request

from cli import main as cli_main
from core.config import load_config
from core.db import apply_migrations, connect_db
from core.insaidr_bridge import build_insaidr_monthly_batch, validate_rgpd_record
from core.outbox import list_outbox
from core.registry import create_item, list_items, load_modules, seed_demo_data, update_item_status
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

    def valid_data(self, month: str = "2026-12", **overrides) -> dict:
        return {
            "cliente": "Contacto Prueba",
            "empresa": "Empresa Prueba SL",
            "concepto": "Consulta de prueba",
            "mes_lote": month,
            "origen_dato": "Feria profesional de prueba",
            "base_legal": "consentimiento_explicito",
            **overrides,
        }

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
        missing_base = {**ok_item, "data": {"origen_dato": "Feria sectorial"}}
        self.assertEqual(validate_rgpd_record(missing_base), (False, "falta_base_legal"))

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

        module = modules["prospeccion-mensual"]
        for contact, status in (
            ("direccion@empresa-prueba.invalid", "aprobado_insaidr"),
            ("segunda@empresa-prueba.invalid", "borrador_listo"),
        ):
            create_item(
                conn, module=module, company_name=self.cfg.company_name,
                title="Cuenta de prueba", contact=contact, amount_eur=1000,
                status=status, data=self.valid_data(),
            )
        items = list_items(conn, "prospeccion-mensual")
        conn.close()

        # El exportador también protege los registros antiguos que no pasaban
        # por la validación actual de altas.
        items.append({
            "id": 999, "title": "Registro antiguo", "contact": "antiguo@ejemplo.invalid",
            "status": "aprobado_insaidr",
            "data": self.valid_data(origen_dato="extension scraping linkedin"),
        })
        items.append({
            "id": 1000, "title": "Demostración antigua", "contact": "contacto-ejemplo@antigua.invalid",
            "status": "aprobado_insaidr", "data": self.valid_data(),
        })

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
        self.assertIn("registro_demo", reasons)
        self.assertEqual(b1["candidates"][0]["professional_contact"], "direccion@empresa-prueba.invalid")
        self.assertIn("Origen del dato: Feria profesional de prueba.", b1["candidates"][0]["draft_message"])
        self.assertIn("no volveré a escribirte", b1["candidates"][0]["draft_message"])

        # Including drafts should also include borrador_listo
        b_drafts = build_insaidr_monthly_batch(
            items, company_name=self.cfg.company_name, month="2026-12", include_drafts=True
        )
        self.assertEqual(b_drafts["summary"]["exported_count"], 2)

    def test_contact_opt_out_applies_across_months_to_batches_and_drafts(self) -> None:
        conn = connect_db(self.cfg.db_path)
        self.addCleanup(conn.close)
        apply_migrations(conn)
        module = load_modules(self.cfg.modules_dir)["prospeccion-mensual"]
        for first_contact, second_contact in (
            ("Prueba@empresa.invalid", "prueba@empresa.invalid"),
            ("600 123 123", "+34 600 123 123"),
            ("0034600123124", "600123124"),
        ):
            with self.subTest(contact=first_contact):
                previous = create_item(
                    conn, module=module, company_name=self.cfg.company_name,
                    title="Mes previo", contact=first_contact, data=self.valid_data("2026-11"),
                )
                current = create_item(
                    conn, module=module, company_name=self.cfg.company_name,
                    title="Mes actual", contact=second_contact, data=self.valid_data(),
                    status="aprobado_insaidr",
                )
                drafts = {draft["item_id"]: draft for draft in list_outbox(conn)}
                expected = "email" if "@" in first_contact else "whatsapp"
                self.assertEqual(drafts[current["id"]]["channel"], expected)
                if expected == "whatsapp":
                    self.assertTrue(drafts[current["id"]]["draft_url"].startswith("https://wa.me/34600"))
                else:
                    self.assertTrue(drafts[current["id"]]["draft_url"].startswith("mailto:"))
                self.assertIn("Origen del dato: Feria profesional de prueba.", drafts[current["id"]]["body_text"])
                update_item_status(conn, module=module, item_id=previous["id"], new_status="descartado")

                batch = build_insaidr_monthly_batch(list_items(conn, module["slug"]), company_name=self.cfg.company_name, month="2026-12")
                self.assertNotIn(current["id"], {item["local_item_id"] for item in batch["candidates"]})
                self.assertIn(
                    (current["id"], "contacto_con_baja"),
                    {(item["local_item_id"], item["reason"]) for item in batch["excluded"]},
                )
                self.assertNotIn(current["id"], {draft["item_id"] for draft in list_outbox(conn)})
                with self.assertRaisesRegex(ValueError, "baja registrada"):
                    update_item_status(conn, module=module, item_id=previous["id"], new_status="aprobado_insaidr")
                with self.assertRaisesRegex(ValueError, "baja registrada"):
                    create_item(
                        conn, module=module, company_name=self.cfg.company_name,
                        title="Otro mes", contact=second_contact, data=self.valid_data("2027-01"),
                    )

    def test_http_endpoint_and_cli_export_insaidr(self) -> None:
        server, app = start_server(self.cfg)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            root = f"http://127.0.0.1:{port}"
            url = root + "/api/modules/prospeccion-mensual/insaidr-batch?month=2026-12"
            with urllib.request.urlopen(url, timeout=5) as resp:
                self.assertEqual(json.load(resp)["summary"]["exported_count"], 0)
            page_url = root + "/?m=prospeccion-mensual"
            with urllib.request.urlopen(page_url, timeout=5) as resp:
                page = resp.read().decode("utf-8")
                for field in ("empresa", "concepto", "mes_lote", "origen_dato", "base_legal", "contact"):
                    self.assertIn(f'name="{field}"', page)
                self.assertNotIn("mailto:", page)
                self.assertNotIn("https://wa.me/", page)

            form = {
                "module": "prospeccion-mensual", "title": "Cuenta de prueba",
                "contact": "direccion@empresa-prueba.invalid", "amount_eur": "120",
                **self.valid_data(),
            }
            for invalid_field, value in (
                ("base_legal", ""), ("base_legal", "otra"),
                ("origen_dato", ""), ("origen_dato", "fuente no permitida: scraping"),
                ("mes_lote", "2026-99"), ("contact", "sin contacto"),
            ):
                with self.subTest(invalid_field=invalid_field, value=value):
                    invalid = {**form, invalid_field: value}
                    with urllib.request.urlopen(root + "/items/create", urllib.parse.urlencode(invalid).encode(), timeout=5) as resp:
                        self.assertNotIn("Registro guardado en local", resp.read().decode("utf-8"))
            with urllib.request.urlopen(root + "/api/modules/prospeccion-mensual/items", timeout=5) as resp:
                self.assertTrue(all(item["data"].get("demo") for item in json.load(resp)["items"]))
            self.assertEqual(list_outbox(app.conn), [])

            with urllib.request.urlopen(root + "/items/create", urllib.parse.urlencode(form).encode(), timeout=5) as resp:
                page = resp.read().decode("utf-8")
                self.assertIn("Registro guardado en local", page)
                self.assertIn("Preparar correo", page)
            with urllib.request.urlopen(root + "/api/modules/prospeccion-mensual/items", timeout=5) as resp:
                items = json.load(resp)["items"]
                item = next(item for item in items if item["title"] == form["title"])
                for field, value in self.valid_data().items():
                    self.assertEqual(item["data"][field], value)
            with urllib.request.urlopen(root + "/items/status", urllib.parse.urlencode({
                "module": "prospeccion-mensual", "item_id": item["id"], "status": "aprobado_insaidr",
            }).encode(), timeout=5) as resp:
                self.assertIn("Estado actualizado", resp.read().decode("utf-8"))
            with urllib.request.urlopen(url, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                payload = json.load(resp)
                self.assertTrue(payload["requires_human_approval"])
                self.assertFalse(payload["auto_send"])
                self.assertEqual(payload["summary"]["exported_count"], 1)
                self.assertEqual(payload["candidates"][0]["local_item_id"], item["id"])
                self.assertEqual(payload["candidates"][0]["rgpd"]["legal_basis"], "consentimiento_explicito")
            with urllib.request.urlopen(root + "/api/modules/prospeccion-mensual/export.csv", timeout=5) as resp:
                csv_text = resp.read().decode()
                self.assertIn("direccion@empresa-prueba.invalid", csv_text)
                self.assertNotIn("contacto-ejemplo@", csv_text)
            # El punto de entrada JSON usa los mismos controles de persistencia.
            request = urllib.request.Request(root + "/api/modules/prospeccion-mensual/items",
                data=json.dumps({
                    "title": "Otro registro", "contact": "otra@empresa-prueba.invalid",
                    "data": self.valid_data(base_legal=""),
                }).encode(), headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=5)
            self.assertEqual(ctx.exception.code, 400)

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
