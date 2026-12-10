# PulsoMensual — Prospeccion B2B mensual ligera (puente a INSAIDR)

Modulo local de `gruia-pyme` pensado para consultores, comerciales B2B y agencias pequenas que prefieren trabajar un lote mensual acotado (30-50 cuentas) en lugar de mantener un CRM complejo o automatizaciones masivas.

## Flujo en 4 pasos

1. Cargar el lote del mes (`en_lote`) con datos de contacto profesional y su fuente legitima (`origen_dato`).
2. Preparar un mensaje humano por cuenta (`borrador_listo`) y revisarlo uno a uno (`aprobado_insaidr`).
3. Exportar el lote idempotente para `insaidr-v3` (siempre con `requires_human_approval: true` y `auto_send: false`):
   ```bash
   python3 cli.py export-insaidr --month 2026-12 --out lote-2026-12.json
   ```
   O via API local:
   ```
   GET /api/modules/prospeccion-mensual/insaidr-batch?month=2026-12
   ```
4. Registrar respuestas (`respondido`), reuniones (`reunion`) o bajas (`descartado` / `opt_out: true`).

## Cumplimiento RGPD y condiciones de terceros

- **Prohibido raspar LinkedIn:** este modulo no realiza scraping ni usa cookies/sesiones de LinkedIn. El exportador rechaza automaticamente registros cuyo `origen_dato` declare scraping o carezca de trazabilidad.
- **Base legal documentada:** articulo 6.1.f del RGPD (interes legitimo B2B) y articulo 19 de la LOPDGDD (datos de contacto profesional de personas fisicas que prestan servicios en personas juridicas, limitados a la localizacion profesional), ademas de consentimiento explicito, relacion precontractual o cliente previo.
- **Revision humana obligatoria:** `PulsoMensual` nunca envia mensajes automaticamente. Cada borrador lleva indicacion de origen y mecanismo claro de oposicion/baja (art. 14 y 21 RGPD).
