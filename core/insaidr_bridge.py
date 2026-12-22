"""Puente local RGPD-safe de PulsoMensual hacia lotes revisables en INSAIDR."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from core.db import utc_now_iso

ALLOWED_LEGAL_BASES = frozenset(
    {
        "interes_legitimo_b2b_art_19_lopdgdd",
        "consentimiento_explicito",
        "relacion_precontractual",
        "cliente_previo",
    }
)

FORBIDDEN_PROVENANCE_RE = re.compile(
    r"\b(scrap\w*|raspad\w*|raspar|cookie\s+linkedin|li_at|extension\s+scraping)\b",
    re.IGNORECASE,
)

PULSO_SLUG = "prospeccion-mensual"
OPT_OUT_NOTICE = "Si no quieres recibir más mensajes, dímelo y no volveré a escribirte."

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

DEFAULT_TEMPLATE = (
    "Hola {cliente}, te escribo desde {empresa} sobre {concepto}. "
    "Si te encaja, lo vemos 10 minutos esta semana."
)


def contact_key(contact: str) -> str:
    """Identidad estable de correo o teléfono profesional entre lotes."""
    contact = str(contact or "").strip()
    if re.fullmatch(r"[^\s@,?;#]+@[^\s@,?;#]+\.[^\s@,?;#]+", contact):
        return contact.lower()
    if not re.fullmatch(r"\+?[0-9 ()-]+", contact):
        return ""
    digits = re.sub(r"\D", "", contact)
    if digits.startswith("00"):
        digits = digits[2:]
    elif len(digits) == 9 and digits.startswith(("6", "7", "8", "9")) and not contact.startswith("+"):
        digits = "34" + digits
    return digits if 8 <= len(digits) <= 15 else ""


def monthly_key(item: dict) -> tuple[str, str]:
    month = str((item.get("data") or {}).get("mes_lote") or "").strip()
    return contact_key(item.get("contact") or ""), month


def monthly_winners(items: list[dict]) -> list[dict]:
    """Elige un registro por contacto y mes. Conserva el orden de entrada."""
    def priority(item):
        approved = str(item.get("status")).strip().lower() == "aprobado_insaidr"
        return (not approved, int(item.get("id") or 0))

    winners = {}
    for item in items:
        key = monthly_key(item)
        if key[0] and (key not in winners or priority(item) < priority(winners[key])):
            winners[key] = item
    return [item for item in items if winners.get(monthly_key(item), item) is item]


def is_demo(item: dict[str, Any]) -> bool:
    data = item.get("data") or {}
    # Las primeras versiones sembraban los ejemplos sin una marca explícita.
    return bool(data.get("demo")) or (
        str(item.get("contact") or "").lower().startswith("contacto-ejemplo@")
        and str(item.get("contact") or "").lower().endswith(".invalid")
    )


def is_opted_out(item: dict[str, Any]) -> bool:
    return str(item.get("status") or "").lower() == "descartado" or bool((item.get("data") or {}).get("opt_out"))


def suppressed_contacts(items: list[dict[str, Any]]) -> set[str]:
    return {
        key
        for item in items
        if not is_demo(item) and is_opted_out(item)
        if (key := contact_key(item.get("contact") or ""))
    }


def validate_rgpd_fields(item: dict[str, Any]) -> tuple[bool, str | None]:
    """Comprueba los campos antes de guardar y antes de preparar borradores."""
    data = item.get("data") if isinstance(item.get("data"), dict) else {}

    origen = str(data.get("origen_dato") or "").strip()
    if len(origen) < 4:
        return False, "falta_origen_dato"
    if FORBIDDEN_PROVENANCE_RE.search(origen):
        return False, "origen_prohibido_scraping"

    base_legal = str(data.get("base_legal") or "").strip()
    if not base_legal:
        return False, "falta_base_legal"
    if base_legal not in ALLOWED_LEGAL_BASES:
        return False, f"base_legal_no_permitida:{base_legal}"

    contact = str(item.get("contact") or "").strip()
    if not contact:
        return False, "falta_contacto_profesional"
    if not contact_key(contact):
        return False, "contacto_profesional_no_valido"
    month = str(data.get("mes_lote") or "").strip()
    if month and not MONTH_RE.fullmatch(month):
        return False, "mes_lote_no_valido"

    return True, None


def validate_rgpd_record(item: dict[str, Any]) -> tuple[bool, str | None]:
    """Comprueba la validez y la elegibilidad operativa de un registro."""
    if is_demo(item):
        return False, "registro_demo"
    if is_opted_out(item):
        return False, "opt_out_o_descartado"
    return validate_rgpd_fields(item)


def draft_notice(item: dict[str, Any]) -> str:
    provenance = str(item["data"]["origen_dato"]).strip()
    return f"Origen del dato: {provenance}. {OPT_OUT_NOTICE}"


def render_draft_message(item: dict[str, Any], company_name: str, template: str) -> str:
    data = item.get("data") if isinstance(item.get("data"), dict) else {}
    cliente = str(data.get("cliente") or item.get("subtitle") or "equipo").strip()
    concepto = str(data.get("concepto") or item.get("title") or "tu proyecto").strip()
    message = (template or DEFAULT_TEMPLATE).format(
        cliente=cliente, empresa=company_name.strip(), concepto=concepto
    )
    return f"{message} {draft_notice(item)}"


def build_insaidr_monthly_batch(
    items: list[dict[str, Any]],
    *,
    company_name: str,
    month: str | None = None,
    include_drafts: bool = False,
    template: str = DEFAULT_TEMPLATE,
) -> dict[str, Any]:
    """Construye un lote JSON idempotente listo para revision humana en INSAIDR (sin auto-envio)."""
    clean_month = (month or "").strip()
    if clean_month and not MONTH_RE.fullmatch(clean_month):
        raise ValueError("El parametro month debe tener formato YYYY-MM.")

    allowed_statuses = {"aprobado_insaidr"}
    if include_drafts:
        allowed_statuses.add("borrador_listo")

    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    eligible = []
    blocked = suppressed_contacts(items)

    for item in sorted(items, key=lambda x: int(x.get("id") or 0)):
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        item_month = str(data.get("mes_lote") or "").strip()
        if clean_month and item_month != clean_month:
            continue

        status = str(item.get("status") or "").strip().lower()
        ok, reason = validate_rgpd_record(item)
        if ok and contact_key(item.get("contact") or "") in blocked:
            reason = "contacto_con_baja"
        elif ok and status not in allowed_statuses:
            reason = f"estado_no_exportable:{status}"
        if reason:
            excluded.append({"local_item_id": item.get("id"), "reason": reason})
        else:
            eligible.append(item)

    winners = monthly_winners(eligible)
    winner_ids = {item["id"] for item in winners}
    for item in eligible:
        if item["id"] not in winner_ids:
            excluded.append({"local_item_id": item["id"], "reason": "duplicado_mismo_mes"})
    excluded.sort(key=lambda entry: int(entry["local_item_id"] or 0))

    for item in winners:
        data = item["data"]
        item_month = monthly_key(item)[1]
        status = item["status"].strip().lower()
        base_legal = str(data.get("base_legal") or "").strip()
        candidates.append(
            {
                "local_item_id": item.get("id"),
                "contact_name": str(data.get("cliente") or "").strip(),
                "company_name": str(data.get("empresa") or item.get("title") or "").strip(),
                "professional_contact": str(item.get("contact") or "").strip(),
                "month": item_month or clean_month or "sin_mes",
                "status": status,
                "estimated_value_eur": float(item.get("amount_eur") or 0),
                "draft_message": render_draft_message(item, company_name, template),
                "rgpd": {
                    "legal_basis": base_legal,
                    "source_provenance": str(data.get("origen_dato") or "").strip(),
                    "opt_out_notice_included": True,
                },
            }
        )

    canonical_fingerprint = json.dumps(
        {
            "month": clean_month or "all",
            "include_drafts": include_drafts,
            "candidates": candidates,
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    idempotency_key = "pulso-" + hashlib.sha256(canonical_fingerprint).hexdigest()[:24]

    return {
        "schema_version": "gruia.insaidr_monthly_batch.v1",
        "source_app": "gruia-pyme:prospeccion-mensual",
        "generated_at": utc_now_iso(),
        "month": clean_month or "all",
        "idempotency_key": idempotency_key,
        "requires_human_approval": True,
        "auto_send": False,
        "rgpd_compliance": {
            "framework": "RGPD art. 6.1.f / art. 14 / art. 21 + LOPDGDD art. 19",
            "linkedin_scraping": False,
            "human_review_required": True,
        },
        "summary": {
            "exported_count": len(candidates),
            "excluded_count": len(excluded),
            "estimated_pipeline_eur": round(sum(c["estimated_value_eur"] for c in candidates), 2),
        },
        "candidates": candidates,
        "excluded": excluded,
    }
