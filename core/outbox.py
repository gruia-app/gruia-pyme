"""Bandeja segura de avisos: genera enlaces wa.me y mailto sin enviar por su cuenta."""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.parse

from core.db import utc_now_iso
from core.insaidr_bridge import (
    PULSO_SLUG, contact_key, draft_notice, render_draft_message,
    suppressed_contacts, validate_rgpd_record,
)


def _digits_only(phone: str) -> str:
    digits = re.sub(r"\D+", "", phone or "")
    if digits.startswith("00"):
        return digits[2:]
    if len(digits) == 9 and digits.startswith(("6", "7", "8", "9")) and not (phone or "").strip().startswith("+"):
        return "34" + digits
    return digits


def build_whatsapp_link(phone: str, message: str) -> str:
    """Construye un enlace https://wa.me/... listo para revisar antes de enviar."""
    digits = _digits_only(phone)
    encoded = urllib.parse.quote(message.strip())
    if digits:
        return f"https://wa.me/{digits}?text={encoded}"
    return f"https://wa.me/?text={encoded}"


def build_mailto_link(email: str, subject: str, body: str) -> str:
    """Construye un borrador mailto: para abrir en el cliente de correo del equipo."""
    qs = urllib.parse.urlencode({"subject": subject.strip(), "body": body.strip()}, quote_via=urllib.parse.quote)
    return f"mailto:{urllib.parse.quote(email.strip())}?{qs}"


def build_professional_draft(item: dict, company_name: str, template: str) -> tuple[str, str, str]:
    """Genera un borrador PulsoMensual, nunca realiza el envío."""
    contact = contact_key(item["contact"])
    body = render_draft_message(item, company_name, template)
    if "@" in contact:
        return "email", body, build_mailto_link(item["contact"], item["title"], body)
    return "whatsapp", body, build_whatsapp_link(item["contact"], body)


def enqueue_draft(
    conn: sqlite3.Connection,
    *,
    module_slug: str,
    item_id: int | None,
    channel: str,
    recipient: str,
    body_text: str,
    draft_url: str,
) -> int:
    """Guarda un borrador de aviso para revision humana antes de enviarlo."""
    with conn:
        cur = conn.execute(
            """
            INSERT INTO outbox_messages (module_slug, item_id, channel, recipient, body_text, draft_url, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'borrador', ?);
            """,
            (module_slug, item_id, channel, recipient[:120], body_text, draft_url, utc_now_iso()),
        )
        return int(cur.lastrowid)


def list_outbox(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    """Lista los borradores recientes preparados por la aplicacion."""
    limit = max(1, min(limit, 100))
    # Una baja o un registro de demostración nunca debe conservar un enlace
    # accionable en la bandeja, aunque el borrador sea de otro mes.
    pulso_items = {}
    for row in conn.execute(
        "SELECT id, contact, status, payload_json FROM module_items WHERE module_slug = ?",
        (PULSO_SLUG,),
    ):
        pulso_items[row["id"]] = {
            "id": row["id"], "contact": row["contact"], "status": row["status"],
            "data": json.loads(row["payload_json"]),
        }
    blocked = suppressed_contacts(list(pulso_items.values()))
    messages = []
    rows = conn.execute(
        "SELECT id, module_slug, item_id, channel, recipient, body_text, draft_url, status, created_at FROM outbox_messages ORDER BY id DESC;"
    )
    for row in rows:
        message = dict(row)
        if message["module_slug"] == PULSO_SLUG:
            item = pulso_items.get(message["item_id"])
            if not item or not validate_rgpd_record(item)[0] or contact_key(item["contact"]) in blocked:
                continue
            # Los borradores de versiones anteriores no incluían la fuente
            # y podían tratar un correo como teléfono.
            channel = "email" if "@" in contact_key(item["contact"]) else "whatsapp"
            if message["channel"] != channel or draft_notice(item) not in message["body_text"]:
                continue
        messages.append(message)
        if len(messages) == limit:
            break
    return messages
