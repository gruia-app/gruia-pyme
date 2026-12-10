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

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

DEFAULT_TEMPLATE = (
    "Hola {cliente}, te escribo desde {empresa} sobre {concepto}. "
    "Si te encaja, lo vemos 10 minutos esta semana; si no, dime y no te vuelvo a escribir."
)


def validate_rgpd_record(item: dict[str, Any]) -> tuple[bool, str | None]:
    """Valida trazabilidad RGPD/LOPDGDD y bloquea registros sin origen legitimo o con opt-out."""
    data = item.get("data") if isinstance(item.get("data"), dict) else {}
    status = str(item.get("status") or "").strip().lower()

    if status == "descartado" or bool(data.get("opt_out")):
        return False, "opt_out_o_descartado"

    origen = str(data.get("origen_dato") or "").strip()
    if len(origen) < 4:
        return False, "falta_origen_dato"
    if FORBIDDEN_PROVENANCE_RE.search(origen):
        return False, "origen_prohibido_scraping"

    base_legal = str(data.get("base_legal") or "interes_legitimo_b2b_art_19_lopdgdd").strip()
    if base_legal not in ALLOWED_LEGAL_BASES:
        return False, f"base_legal_no_permitida:{base_legal}"

    contact = str(item.get("contact") or "").strip()
    if not contact:
        return False, "falta_contacto_profesional"

    return True, None


def _render_draft_message(item: dict[str, Any], company_name: str, template: str) -> str:
    data = item.get("data") if isinstance(item.get("data"), dict) else {}
    cliente = str(data.get("cliente") or item.get("subtitle") or "equipo").strip()
    concepto = str(data.get("concepto") or item.get("title") or "tu proyecto").strip()
    return template.format(cliente=cliente, empresa=company_name.strip(), concepto=concepto)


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

    for item in sorted(items, key=lambda x: int(x.get("id") or 0)):
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        item_month = str(data.get("mes_lote") or "").strip()
        if clean_month and item_month != clean_month:
            continue

        status = str(item.get("status") or "").strip().lower()
        if status not in allowed_statuses:
            excluded.append(
                {
                    "local_item_id": item.get("id"),
                    "title": item.get("title"),
                    "reason": f"estado_no_exportable:{status}",
                }
            )
            continue

        ok, reason = validate_rgpd_record(item)
        if not ok:
            excluded.append(
                {
                    "local_item_id": item.get("id"),
                    "title": item.get("title"),
                    "reason": reason,
                }
            )
            continue

        base_legal = str(data.get("base_legal") or "interes_legitimo_b2b_art_19_lopdgdd").strip()
        candidates.append(
            {
                "local_item_id": item.get("id"),
                "contact_name": str(data.get("cliente") or "").strip(),
                "company_name": str(data.get("empresa") or item.get("title") or "").strip(),
                "professional_contact": str(item.get("contact") or "").strip(),
                "month": item_month or clean_month or "sin_mes",
                "status": status,
                "estimated_value_eur": float(item.get("amount_eur") or 0),
                "draft_message": _render_draft_message(item, company_name, template),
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
