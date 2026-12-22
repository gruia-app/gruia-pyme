"""HTML de las dos pantallas. Todo texto variable pasa por _esc."""

from __future__ import annotations

from datetime import date
import html

from demo_clinica.estado import CLINICA, ESTADOS_CERRADOS, RESULTADOS, TEXTO_AVISO, Demo, siguiente_laborable

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
MENU = (("/presupuestos", "Presupuestos"), ("/hueco", "Hueco y espera"))
# La dirección solo lleva la clave: nadie puede colar un texto propio en la pantalla.
MENSAJES = {
    "guardada": "Llamada guardada.",
    "revisa": "No se ha guardado. Elige un resultado y una fecha que no haya pasado.",
    "cambio": "Ese clic no cuenta: la pantalla ya había cambiado. Mira cómo está ahora.",
    "reinicio": "Los datos inventados vuelven a estar como al principio.",
}


def _esc(valor: object) -> str:
    return html.escape("" if valor is None else str(valor), quote=True)


def fecha_larga(iso: str) -> str:
    dia = date.fromisoformat(iso)
    return f"{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}"


def fecha_corta(iso: str) -> str:
    dia = date.fromisoformat(iso)
    return f"{dia.day} {MESES[dia.month - 1][:3]}"


def euros(importe: int) -> str:
    return f"{importe:,} €".replace(",", ".")


def texto_aviso(hueco: dict) -> str:
    """Texto único del aviso: solo lleva fecha, hora y clínica."""
    return TEXTO_AVISO.format(**{"fecha": fecha_larga(hueco["fecha"]), "hora": hueco["hora"], "clínica": hueco["clinica"]})


def _pagina(ruta: str, titulo: str, cuerpo: str, mensaje: str) -> str:
    actual = ' aria-current="page"'
    menu = "".join(f'<a href="{_esc(href)}"{actual if href == ruta else ""}>{_esc(texto)}</a>' for href, texto in MENU)
    aviso = f'<p class="mensaje" role="status">{_esc(MENSAJES[mensaje])}</p>' if mensaje in MENSAJES else ""
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(titulo)} | {_esc(CLINICA)}</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/estilos.css">
</head>
<body>
<header><div class="ancho">
<p class="clinica">{_esc(CLINICA)}</p>
<nav aria-label="Pantallas">{menu}</nav>
<p class="rotulo">Datos inventados</p>
</div></header>
<main class="ancho">
<h1>{_esc(titulo)}</h1>
{aviso}
{cuerpo}
</main>
<footer><div class="ancho">
<p>Demostración en este ordenador. No envía nada y olvida los cambios al cerrarse.</p>
<form method="post" action="/reiniciar"><button name="volver" value="{_esc(ruta)}">Empezar de nuevo</button></form>
</div></footer>
</body>
</html>"""


def _formulario(fila: dict, hoy: date) -> str:
    opciones = "".join(
        f'<label><input type="radio" name="resultado" value="{_esc(r)}" required> {_esc(r.capitalize())}</label>'
        for r in RESULTADOS
    )
    return f"""<tr class="anotar"><td colspan="8"><form method="post" action="/presupuestos/anotar">
<input type="hidden" name="id" value="{_esc(fila["id"])}">
<fieldset><legend>¿Cómo ha ido la llamada con {_esc(fila["nombre"])}?</legend>{opciones}</fieldset>
<label class="fecha">Próxima llamada, si hace falta
<input type="date" name="proxima" min="{hoy.isoformat()}" value="{siguiente_laborable(hoy).isoformat()}"></label>
<div class="botones"><button class="principal">Guardar llamada</button><a class="boton" href="/presupuestos#p{_esc(fila["id"])}">Cancelar</a></div>
</form></td></tr>"""


def _tabla(filas: list[dict], hoy: date, abierta: int, clase: str, titulo: str) -> str:
    cuerpo = ""
    for fila in filas:
        cerrado = fila["estado"] in ESTADOS_CERRADOS
        proxima = "No hace falta" if cerrado else "Sin fecha"
        if fila["proxima"]:
            falta = (date.fromisoformat(fila["proxima"]) - hoy).days
            proxima = "Hoy" if falta == 0 else fecha_corta(fila["proxima"]) + (" (atrasada)" if falta < 0 else "")
        ultimo = fecha_corta(fila["ultimo"]) if fila["ultimo"] else "Ninguno"
        unidad = "día" if fila["dias"] == 1 else "días"
        cuerpo += f"""<tr id="p{_esc(fila["id"])}">
<td class="dias"><b>{_esc(fila["dias"])}</b> {unidad}<span class="solo-movil"> sin llamar</span></td>
<th scope="row">{_esc(fila["nombre"])}</th>
<td data-rotulo="Entregado">{_esc(fecha_corta(fila["entregado"]))}</td>
<td data-rotulo="Último intento">{_esc(ultimo)}</td>
<td data-rotulo="Próxima llamada">{_esc(proxima)}</td>
<td class="importe">{_esc(euros(fila["importe"]))}</td>
<td class="estado">{_esc(fila["estado"].capitalize())}</td>
<td class="accion"><a class="boton" href="/presupuestos?anotar={_esc(fila["id"])}#p{_esc(fila["id"])}">{"Corregir" if cerrado else "Anotar llamada"}<span class="oculto"> de {_esc(fila["nombre"])}</span></a></td>
</tr>"""
        if fila["id"] == abierta:
            cuerpo += _formulario(fila, hoy)
    return f"""<table class="{clase}"><caption>{_esc(titulo)}</caption>
<thead><tr><th scope="col">Sin llamar</th><th scope="col">Paciente</th><th scope="col">Entregado</th><th scope="col">Último intento</th>
<th scope="col">Próxima llamada</th><th scope="col" class="importe">Importe</th><th scope="col">Estado</th><th scope="col"><span class="oculto">Acción</span></th></tr></thead>
<tbody>{cuerpo}</tbody></table>"""


def pantalla_presupuestos(demo: Demo, abierta: int = 0, mensaje: str = "") -> str:
    """Lista interna de recepción. No tiene ningún botón de mensaje."""
    filas, hoy = demo.presupuestos(), demo.hoy()
    abiertos = [f for f in filas if f["estado"] not in ESTADOS_CERRADOS]
    cerrados = [f for f in filas if f["estado"] in ESTADOS_CERRADOS]
    if abiertos:
        cuantos = "Queda 1 presupuesto" if len(abiertos) == 1 else f"Quedan {len(abiertos)} presupuestos"
        resumen = f"{cuantos} sin respuesta final. En total, {euros(sum(f['importe'] for f in abiertos))}."
    else:
        resumen = "No queda ningún presupuesto por llamar."
    cuerpo = f"""<p class="entrada">{_esc(resumen)}</p>
<ul class="cuidado"><li>Comprueba con quién hablas antes de hablar del presupuesto.</li><li>No dejes el tratamiento en el buzón de voz.</li></ul>"""
    if abiertos:
        cuerpo += _tabla(abiertos, hoy, abierta, "abiertos", "Primero, quien lleva más días sin una llamada")
    if cerrados:
        cuerpo += _tabla(cerrados, hoy, abierta, "cerrados", "Ya han respondido")
    return _pagina("/presupuestos", "Presupuestos por llamar", cuerpo, mensaje)


def pantalla_hueco(demo: Demo, mensaje: str = "") -> str:
    """Un hueco y su lista de espera. El aviso solo se lee: no se envía."""
    hueco = demo.hueco()
    propuesta, aceptada = hueco["propuesta"], hueco["aceptada"]
    aviso = f"""<h2>Texto del aviso</h2><blockquote>{_esc(texto_aviso(hueco))}</blockquote>
<p class="nota">Aquí solo se lee. La demostración no lo envía.</p>"""
    formulario = f'<form method="post" action="/hueco" class="botones"><input type="hidden" name="version" value="{_esc(hueco["version"])}">'
    if aceptada:
        estado = f'<p class="situacion cubierto">Hueco cubierto</p><p>{_esc(aceptada["nombre"])} se queda con la hora. No se propone a nadie más.</p>'
    elif propuesta:
        # Las respuestas van debajo del aviso: no caen en el sitio donde estaba «Proponer al siguiente».
        estado = f"""<p class="situacion">Propuesto a {_esc(propuesta["nombre"])}</p>{aviso}
<h2>¿Qué ha respondido?</h2>
{formulario}<input type="hidden" name="persona" value="{_esc(propuesta["id"])}">
<button class="principal" name="accion" value="acepta">Acepta</button><button name="accion" value="no-puede">No puede</button></form>"""
    elif hueco["quedan"]:
        estado = f"""<p class="situacion">Hueco libre</p><p>Se elige a la primera persona con permiso.</p>
{formulario}<button class="principal" name="accion" value="proponer">Proponer al siguiente</button></form>{aviso}"""
    else:
        nota = "No queda nadie con permiso en la lista. Marca una casilla para poder proponerlo." if hueco["en_espera"] else "Todas las personas han respondido que no."
        estado = f'<p class="situacion">Hueco libre</p><p>{nota}</p>'

    filas = ""
    for n, persona in enumerate(hueco["personas"], 1):
        situacion = persona["situacion"]
        if situacion == "espera":
            texto = "En espera" if persona["permiso"] else "Sin permiso: no se le propone"
        else:
            texto = {"propuesta": "Tiene la propuesta", "no puede": "No puede", "acepta": "Acepta"}[situacion]
        fija = " disabled" if aceptada or situacion != "espera" else ""
        marca, accion = ("true", "quitar-permiso") if persona["permiso"] else ("false", "dar-permiso")
        actual = ' class="actual"' if situacion in ("propuesta", "acepta") else ""
        filas += f"""<li{actual}><span class="orden">{n}</span>
<div><b>{_esc(persona["nombre"])}</b><span>En la lista desde el {_esc(fecha_corta(persona["apuntada"]))}</span><span class="turno">{_esc(texto)}</span></div>
<form method="post" action="/hueco"><input type="hidden" name="persona" value="{_esc(persona["id"])}">
<button class="permiso" id="permiso-{_esc(persona["id"])}" role="checkbox" aria-checked="{marca}" name="accion" value="{accion}"{fija}>Permiso<span class="oculto"> de {_esc(persona["nombre"])}</span></button></form></li>"""
    cuerpo = f"""<div class="dos">
<section aria-label="Hueco"><p class="cuando"><span>{_esc(fecha_larga(hueco["fecha"]).capitalize())}</span><b>{_esc(hueco["hora"])}</b></p>
{estado}</section>
<section><h2>Lista de espera, por orden de llegada</h2>
<p class="nota">La casilla indica si la persona ha dado permiso para avisarle. Se guarda al pulsarla.</p>
<ol>{filas}</ol></section>
</div>"""
    return _pagina("/hueco", "Hueco y lista de espera", cuerpo, mensaje)
