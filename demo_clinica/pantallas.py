"""HTML de las tres pantallas. Todo texto variable pasa por _esc."""

from __future__ import annotations

from datetime import date
import html

from demo_clinica.estado import (
    CABINAS, CITAS, CLINICA, DIAS_MAXIMOS, GRUPOS, GRUPOS_VISITAS, HORAS, RESULTADOS, TEXTO_AVISO, TEXTO_FALTA, TEXTO_INVITACION, TEXTO_PREGUNTA,
    Demo, siguiente_laborable,
)

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
# Hasta aquí, «el lunes 28» solo puede ser un día. Más lejos hace falta decir el mes.
DIAS_SIN_MES = 27
MENU = (("/presupuestos", "Presupuestos"), ("/hueco", "Huecos"), ("/resenas", "Reseñas"))
# La dirección solo lleva la clave: nadie puede colar un texto propio en la pantalla.
MENSAJES = {
    "resultado": ("No se ha guardado.", "Elige un resultado."),
    "dia": ("No se ha guardado.", "Elige antes un día."),
    "fecha": ("No se ha guardado.", "Elige un día laborable de los próximos seis meses."),
    "cambio": ("Ese clic no cuenta.", "La pantalla había cambiado."),
    "reinicio": ("Empiezas de nuevo.", "Todo está como al principio."),
}
PASOS = {
    "sin respuesta": "Llamaste y no hubo respuesta",
    "volver a llamar": "Pidió que le llamaras otro día",
    "pide cita": "Dijo que quiere una cita",
    "no le interesa": "Dijo que no le interesa",
}
COLORES = {"sin respuesta": "arena", "volver a llamar": "amarillo", "pide cita": "verde", "no le interesa": "rosa"}


def _esc(valor: object) -> str:
    return html.escape("" if valor is None else str(valor), quote=True)


def _junto(nombre: str) -> str:
    """Nombre que no se parte en dos líneas."""
    return _esc(nombre).replace(" ", "&nbsp;")


def fecha_larga(iso: str) -> str:
    dia = date.fromisoformat(iso)
    return f"{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}"


def fecha_corta(iso: str) -> str:
    dia = date.fromisoformat(iso)
    return f"{dia.day} {MESES[dia.month - 1][:3]}"


def el_dia(iso: str, hoy: date) -> str:
    """«el lunes 28». Dice también el mes si el número del día puede confundirse."""
    dia = date.fromisoformat(iso)
    if abs((dia - hoy).days) > DIAS_SIN_MES:
        return f"el {fecha_larga(iso)}"
    return f"el {DIAS[dia.weekday()]} {dia.day}"


def cuando(iso: str, hoy: date) -> str:
    """«ayer», «hoy» y «mañana» solo cuando lo son; si no, el día de la semana y su número."""
    cerca = {-1: "ayer", 0: "hoy", 1: "mañana"}
    return cerca.get((date.fromisoformat(iso) - hoy).days) or el_dia(iso, hoy)


def leer_fecha(texto: str) -> str:
    """La fecha en su forma normal, o nada si no es una fecha."""
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError:
        return ""


def euros(importe: int) -> str:
    """El importe con el espacio que no se parte: la cifra y su símbolo van juntos."""
    return f"{importe:,}\u00a0€".replace(",", ".")


def texto_aviso(hueco: dict) -> str:
    """Texto único del aviso: solo lleva fecha, hora y clínica."""
    return TEXTO_AVISO.format(**{"fecha": fecha_larga(hueco["fecha"]), "hora": hueco["hora"], "clínica": f"{hueco['clinica']}, centro {hueco['centro']}"})


def _imagen(ruta: str, ancho: int, alto: int, clase: str = "") -> str:
    clase = f' class="{clase}"' if clase else ""
    return f'<img{clase} src="{ruta}" width="{ancho}" height="{alto}" alt="" decoding="sync">'


TELEFONO = _imagen("/img/objeto-telefono.webp", 384, 351, "telefono")
MUELA = f'<span class="estante">{_imagen("/img/objeto-muela.webp", 302, 360)}</span>'
CAMPANILLA = _imagen("/img/objeto-campanilla.webp", 363, 346, "campanilla")


def _pagina(ruta: str, clase: str, titulo: str, cuerpo: str, pie: str = "") -> str:
    actual = ' aria-current="page"'
    menu = "".join(f'<a href="{href}"{actual if href == ruta else ""}>{texto}</a>' for href, texto in MENU)
    fondos = () if ruta != "/hueco" else ("marco", "luz", "pared-cami", "grano")
    previas = "".join(f'<link rel="preload" as="image" href="/img/{n}.webp">\n' for n in fondos)
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(titulo)} | {_esc(CLINICA)}</title>
<link rel="icon" href="data:,">
<link rel="preload" href="/fuentes/bricolage-grotesque.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fuentes/inter.woff2" as="font" type="font/woff2" crossorigin>
{previas}<link rel="stylesheet" href="/estilos.css">
</head>
<body class="{clase}">
<header class="cabecera">
<div class="rumbo"><p class="marca">{_esc(CLINICA)}</p>
<nav aria-label="Pantallas">{menu}</nav></div>
<div><p class="rotulo">Datos inventados</p></div>
</header>
<main>
{cuerpo}
</main>
<footer class="canto">
{pie}<div class="demo"><p>Demostración. No envía nada ni guarda los cambios.</p>
<form method="post" action="/reiniciar"><button class="enlace" name="volver" value="{ruta}">Empezar de nuevo</button></form></div>
</footer>
</body>
</html>"""


def _hoja(pestana: str, dentro: str, tira: str = "", etiqueta: str = "div", atributos: str = "") -> str:
    return f"""<section class="hoja" aria-label="{_esc(pestana)}">
<p class="pestana">{_esc(pestana)}</p>
{tira}<{etiqueta} class="cara"{atributos}>
{dentro}
</{etiqueta}>
<div class="pie"></div>
</section>"""


def _tira(mensaje: str, demo: Demo) -> str:
    """Tira de papel con un mensaje, junto a la pestaña de la hoja."""
    if mensaje not in MENSAJES or (mensaje == "reinicio" and not demo.sin_cambios):
        return ""
    fuerte, resto = MENSAJES[mensaje]
    clase = "" if mensaje == "reinicio" else " ojo"
    return f'<div class="guardado{clase}" id="mensaje" role="status" tabindex="-1"><p><b>{_esc(fuerte)}</b> {_esc(resto)}</p></div>\n'


def _con_mensaje(titulo: str, mensaje: str, tira: str) -> str:
    """Título de la pestaña del navegador. Empieza por el mensaje: es lo primero que lee un lector de pantalla."""
    return f"{MENSAJES[mensaje][0] if mensaje in MENSAJES else 'Guardado.'} {titulo}" if tira else titulo


# ---------- Presupuestos ----------


def _tira_guardado(fila: dict | None, hoy: date, doble: bool) -> str:
    """Tira verde con sello: dice lo que ha quedado guardado hoy de esa persona."""
    if not fila or fila["anotado"] != hoy.isoformat():
        return ""
    nombre, proxima = fila["nombre"], fila["proxima"]
    if fila["estado"] == "pide cita":
        texto = f"{nombre} pide cita y sale de la lista."
    elif fila["estado"] == "no le interesa":
        texto = f"A {nombre} no le interesa y sale de la lista."
    elif fila["estado"] == "sin respuesta":
        texto = f"Vuelves a llamar a {nombre} {cuando(proxima, hoy)}."
    else:
        texto = f"Llamas a {nombre} {'hoy' if proxima == hoy.isoformat() else el_dia(proxima, hoy)}."
    extra = " <br>El segundo clic no cuenta." if doble else ""
    return f"""<div class="guardado{' doble' if doble else ''}" id="mensaje" role="status"><p><b>Guardado.</b> {_esc(texto)}{extra}</p>
<a class="enlace" href="/presupuestos?corregir={_esc(fila["id"])}">Corregir<span class="oculto"> lo de {_esc(nombre)}</span></a>{_imagen("/img/objeto-sello.webp", 226, 300)}</div>
"""


def _cola(fila: dict, hoy: date) -> str:
    """Una línea de la lista: por qué está en ese grupo."""
    if fila["grupo"] == "Sin fecha":
        return f"Aún sin llamar, {fila['dias']} {'día' if fila['dias'] == 1 else 'días'}"
    if fila["estado"] == "sin respuesta":
        ultimo = "hoy" if fila["ultimo"] == hoy.isoformat() else f"el {fecha_corta(fila['ultimo'])}"
        return f"Sin respuesta {ultimo}"
    if fila["grupo"] == "Más adelante":
        lejos = (date.fromisoformat(fila["proxima"]) - hoy).days > DIAS_SIN_MES
        return f"Le llamas el {fecha_corta(fila['proxima'])}" if lejos else f"Le llamas {el_dia(fila['proxima'], hoy)}"
    return f"Quedasteis en hablar {cuando(fila['proxima'], hoy)}"


def _pasos(fila: dict, hoy: date) -> str:
    """Historial real: la entrega, cada llamada y lo que toca."""
    pasos = [(fecha_corta(fila["entregado"]), "Se entregó el presupuesto")]
    pasos += [(fecha_corta(ll["fecha"]), PASOS[ll["resultado"]]) for ll in fila["llamadas"]]
    if fila["grupo"] == "Sin fecha":
        pasos.append(("Hoy", "Nadie le ha llamado todavía"))
    elif fila["proxima"]:
        toca = "Tocaba llamar y no se llamó" if fila["grupo"] == "Atrasada" else "Toca llamar"
        if fila["grupo"] == "Hoy" and fila["estado"] == "sin respuesta":
            toca = "Toca llamar otra vez"
        pasos.append((fecha_corta(fila["proxima"]), toca))
    return "\n".join(f"<li><b>{_esc(f)}</b> {_esc(t)}</li>" for f, t in pasos)


def _arriba(fila: dict, hoy: date) -> str:
    """Importe, motivo e historial de la persona abierta."""
    clase = ' class="tarde"' if fila["grupo"] == "Atrasada" else ""
    if fila["cerrado"]:
        motivo = fila["estado"].capitalize()
    elif not fila["proxima"]:
        motivo = "Sin fecha para llamar"
    else:
        motivo = f"{'Atrasada desde' if fila['grupo'] == 'Atrasada' else 'Toca'} {cuando(fila['proxima'], hoy)}"
    if fila["cerrado"] or not fila["dias"]:
        dias = "Última llamada, " + (f"el {fecha_corta(fila['ultimo'])}".replace(" ", "\u00a0") if fila["dias"] else "hoy")
    else:
        dias = f"{fila['dias']} {'día' if fila['dias'] == 1 else 'días'} sin llamar"
    return f"""<div class="importe"><p class="cifra">{_esc(euros(fila["importe"]))}</p><p class="dias"><strong{clase}>{_esc(motivo)}</strong><br>{_esc(dias)}</p></div>
<ol class="pasos">
{_pasos(fila, hoy)}
</ol>"""


def _ocultos(fila: dict, corrige: bool) -> str:
    """Campos que viajan con cada envío: la persona, su versión y si corrige la última llamada."""
    campos = {"id": fila["id"], "version": fila["version"], **({"corrige": 1} if corrige else {})}
    return "".join(f'<input type="hidden" name="{nombre}" value="{_esc(valor)}">' for nombre, valor in campos.items())


def _resultados(fila: dict, hoy: date, corrige: bool) -> str:
    """Los cuatro papeles: tres guardan con un toque y uno lleva a elegir el día."""
    notas = {
        "sin respuesta": f"Otra vez {cuando(siguiente_laborable(hoy).isoformat(), hoy)}",
        "volver a llamar": "Elige el día",
        "pide cita": "Sale de la lista",
        "no le interesa": "Sale de la lista",
    }
    if corrige:
        notas[fila["estado"]] = "Anotado " + ("hoy" if fila["ultimo"] == hoy.isoformat() else f"el {fecha_corta(fila['ultimo'])}")
    papeles = ""
    for r in RESULTADOS:
        dentro = f"{_esc(r.capitalize())} <small>{_esc(notas[r])}</small>"
        if r == "volver a llamar":
            extra = f"&amp;corregir={_esc(fila['id'])}" if corrige else ""
            papeles += f'<a class="papel {COLORES[r]}" href="/presupuestos?anotar={_esc(fila["id"])}{extra}">{dentro}</a>\n'
        else:
            papeles += f'<button class="papel {COLORES[r]}" name="resultado" value="{_esc(r)}">{dentro}</button>\n'
    return f"""<div class="cinta"><p>Comprueba con quién hablas antes de hablar del presupuesto</p><p>No dejes el tratamiento en el buzón de voz</p></div>
<div class="llamada">
<h2>¿Cómo ha ido la llamada?</h2>
<form class="resultados" method="post" action="/presupuestos/anotar">
{_ocultos(fila, corrige)}
{papeles}</form>
</div>"""


def _elegir_dia(demo: Demo, fila: dict, corrige: bool, cancelar: str, tira: str, mensaje: str, escrita: str) -> str:
    """Cuatro días laborables y «Otro día». El botón dice el día elegido sin usar JavaScript.

    Los botones de cada día llevan «hidden» y los enseñan los estilos: sin ellos queda «Guardar llamada».
    """
    hoy, dias = demo.hoy(), demo.dias_para_elegir()
    meses = list(dict.fromkeys(MESES[d.month - 1] for d in dias))
    pregunta = f"¿Qué día de {' o de '.join(meses)} le llamas?"
    hojas = "\n".join(
        f'<label class="dia d-{n}"><input type="radio" name="dia" value="{d.isoformat()}" required><span>{DIAS[d.weekday()].capitalize()}</span> <b>{d.day}</b></label>'
        for n, d in enumerate(dias, 1)
    )
    botones = "\n".join(
        f'<button class="boton para-{n}" hidden>Guardar para {_esc(el_dia(d.isoformat(), hoy))}</button>' for n, d in enumerate(dias, 1)
    )
    otro, error = "", ""
    if mensaje == "fecha":
        otro, error = " checked", f' value="{_esc(escrita)}" aria-invalid="true" aria-describedby="mensaje" autofocus'
    tope = date.fromordinal(hoy.toordinal() + DIAS_MAXIMOS).isoformat()
    return f"""<div class="cuando" role="radiogroup" aria-labelledby="pregunta">
<h2 id="pregunta">{_esc(pregunta)}</h2>
<div class="fechas">
{hojas}
<label class="dia otro"><input type="radio" name="dia" value="otro" required{otro}><span>Otro día</span> <b aria-hidden="true">?</b></label>
</div>
</div>
<div class="guardar">
{tira}{_ocultos(fila, corrige)}<input type="hidden" name="resultado" value="volver a llamar">
<label class="fecha">Fecha<input type="date" name="otro" min="{hoy.isoformat()}" max="{tope}"{error}></label>
<button class="boton sin-dia">Guardar llamada</button>
{botones}
<a class="enlace" href="{cancelar}">Cancelar</a></div>"""


def _lado(filas: list[dict], titulo: str, hoy: date) -> str:
    grupos = ""
    for n, grupo in enumerate(GRUPOS, 1):
        suyas = "".join(
            f'<li><a href="/presupuestos?ver={_esc(f["id"])}"><b>{_esc(f["nombre"])}</b> <span>{_esc(_cola(f, hoy))}</span> <strong>{_esc(euros(f["importe"]))}</strong></a></li>\n'
            for f in filas
            if f["grupo"] == grupo
        )
        if suyas:
            grupos += f'<section class="grupo tono-{n}"><h3>{grupo}</h3><ul>\n{suyas}</ul></section>\n'
    return f'<aside class="lado" aria-label="Los demás">\n<h2>{titulo}</h2>\n{grupos}</aside>'


def _hechos(cerrados: list[dict]) -> str:
    filas = "".join(
        f'<li><b>{_esc(f["nombre"])}</b> <span>{_esc(f["estado"].capitalize())}</span> <strong>{_esc(euros(f["importe"]))}</strong> '
        f'<a class="enlace" href="/presupuestos?corregir={_esc(f["id"])}">Corregir<span class="oculto"> lo de {_esc(f["nombre"])}</span></a></li>\n'
        for f in cerrados
    )
    return f'<section class="hechos" aria-label="Ya han respondido"><ul>\n{filas}</ul></section>\n' if filas else ""


AL_HUECO = """<div class="llamada">
<h2>Ahora, mira si hay una hora libre</h2>
<a class="boton" href="/hueco">Ir a los huecos</a>
</div>"""


def _todo_hecho(cerrados: list[dict]) -> str:
    """Hoja de cuando no queda nadie por llamar, con los totales de cada respuesta."""
    lineas = ""
    for estado, uno, varios in (("pide cita", "Pide cita", "Piden cita"), ("no le interesa", "No le interesa", "No les interesa")):
        suyos = [f for f in cerrados if f["estado"] == estado]
        if suyos:
            suma = euros(sum(f["importe"] for f in suyos))
            lineas += f"<li><b>{len(suyos)}</b> {uno if len(suyos) == 1 else varios}, {_esc(suma)} en total</li>\n"
    return f"""<div class="importe"><p class="cifra">{euros(0)}</p><p class="dias"><strong>Lista terminada</strong><br>Todos han respondido</p></div>
<ol class="pasos cuentas">
{lineas}</ol>
{AL_HUECO}"""


def _fin_de_hoy(filas: list[dict], hoy: date) -> str:
    """Hoja de cuando lo que queda toca otro día: el recuento de las llamadas de hoy."""
    de_hoy = [ll["resultado"] for f in filas for ll in f["llamadas"] if ll["fecha"] == hoy.isoformat()]
    lineas = ""
    for resultado, uno, varios in (
        ("sin respuesta", "Sin respuesta", "Sin respuesta"),
        ("volver a llamar", "Para otro día", "Para otro día"),
        ("pide cita", "Pide cita", "Piden cita"),
        ("no le interesa", "No le interesa", "No les interesa"),
    ):
        cuantas = de_hoy.count(resultado)
        if cuantas:
            lineas += f"<li><b>{cuantas}</b> {uno if cuantas == 1 else varios}</li>\n"
    pasos = f'<ol class="pasos cuentas">\n{lineas}</ol>\n' if lineas else ""
    return f"""<div class="importe"><p class="cifra">{len(de_hoy)}</p><p class="dias"><strong>{'Llamada anotada' if len(de_hoy) == 1 else 'Llamadas anotadas'} hoy</strong><br>Las demás tocan otro día</p></div>
{pasos}{AL_HUECO}"""


def _escena(titulo: str, resumen: str, objeto: str, personajes: bool) -> str:
    if personajes:
        fondo = f"""<picture class="fondo"><source media="(max-width: 1199px)" srcset="/personajes/escena-tiro-movil.webp" width="1024" height="760">{_imagen("/personajes/escena-tiro.webp", 2323, 770)}</picture>"""
    else:
        fondo = f'<div class="fondo objetos">{MUELA}{CAMPANILLA}{TELEFONO}</div>'
    return f"""<div class="escena">
{fondo}
<div class="titular">
<h1>{titulo}</h1>
{resumen}</div>
{objeto}
</div>"""


def pantalla_presupuestos(
    demo: Demo, ver: int = 0, anotar: int = 0, mensaje: str = "", de: int = 0, corregir: int = 0, fecha: str = "", personajes: bool = False
) -> str:
    """La persona a la que toca llamar, su historial y la lista de las demás.

    «ver» abre a una persona, «anotar» elige el día, «corregir» cambia lo último anotado y «fecha» es la que no valía.
    """
    filas, hoy = demo.presupuestos(), demo.hoy()
    por_id = {f["id"]: f for f in filas}
    abiertos = [f for f in filas if not f["cerrado"]]
    cerrados = [f for f in filas if f["cerrado"]]
    primera = abiertos[0] if abiertos else None
    fila = por_id.get(anotar) or por_id.get(corregir) or por_id.get(ver)
    # Si a la primera le toca otro día y nadie la ha abierto, por hoy no hay más llamadas.
    fin_de_hoy = not fila and primera is not None and primera["grupo"] == "Más adelante"
    if not fila and not fin_de_hoy:
        fila = primera
    es_primera = fila is primera
    corrige = bool(fila) and (fila["cerrado"] or (fila["id"] == corregir and fila["corregible"]))
    tira = _tira_guardado(por_id.get(de), hoy, mensaje == "doble") if mensaje in ("guardada", "doble") else _tira(mensaje, demo)

    clase = "tiro" if personajes else "tiro sin-personajes"
    if mensaje == "cancelado":
        # Sin texto en la pantalla: solo alarga la pausa de los botones.
        clase += " cancelado"
    titulo = "Presupuestos por llamar"
    ring = '<span class="ring" aria-hidden="true"><i></i><i></i><i></i></span>'
    total = _esc(euros(sum(f["importe"] for f in abiertos)))
    resumen = f"<p>{'Queda' if len(abiertos) == 1 else 'Quedan'} {len(abiertos)} por llamar, {total} en total.</p>\n"
    if not abiertos:
        resumen = "<p>Ya no queda ningún presupuesto sin respuesta.</p>\n"

    if fin_de_hoy:
        hoja = _hoja("Por hoy", _fin_de_hoy(filas, hoy), tira)
        resumen = resumen.replace("<p>", f"<p>La próxima es {_junto(primera['nombre'])}, {_esc(cuando(primera['proxima'], hoy))}. ")
        llamadas = any(ll["fecha"] == hoy.isoformat() for f in filas for ll in f["llamadas"])
        escena = _escena("Por hoy, has&nbsp;terminado" if llamadas else "Hoy no toca llamar", resumen, "", personajes)
    elif not fila:
        escena = _escena("No queda nadie por&nbsp;llamar", resumen, "", personajes)
        hoja = _hoja("Al día", _todo_hecho(cerrados), tira)
    elif fila["id"] == anotar:
        clase, titulo = clase + " anotar", "Elegir el día"
        cancelar = f"/presupuestos?{'corregir' if corrige else 'ver'}={fila['id']}&amp;mensaje=cancelado"
        if es_primera and not corrige and fila["grupo"] != "Más adelante":
            cancelar = "/presupuestos?mensaje=cancelado"
        calendario = _imagen("/img/objeto-calendario.webp", 420, 342, "calendario")
        escena = _escena(f"¿Cuándo vuelves a<br> llamar a {_junto(fila['nombre'])}?", "", calendario, personajes)
        # El motivo va junto al campo, para que se vea también en una pantalla pequeña.
        dentro = _arriba(fila, hoy) + "\n" + _elegir_dia(demo, fila, corrige, cancelar, tira, mensaje, leer_fecha(fecha))
        # Comprueba el servidor: el navegador bloquearía el envío por una fecha a medias que ya no se ve.
        hoja = _hoja("Volver a llamar", dentro, "", "form", ' method="post" action="/presupuestos/anotar" novalidate')
    else:
        escena = _escena(f"{'Corrige lo de' if corrige else 'Llama a'} {_junto(fila['nombre'])}", resumen, ring, personajes)
        pestana = "Ahora" if es_primera and fila["grupo"] != "Más adelante" else fila["grupo"] or "Ya ha respondido"
        hoja = _hoja(pestana, _arriba(fila, hoy) + "\n" + _resultados(fila, hoy, corrige), tira)

    demas, pie = [f for f in abiertos if f is not fila], _hechos(cerrados)
    lado = _lado(demas, "Luego, en este orden" if es_primera or fin_de_hoy else "Los demás, en orden", hoy)
    if not demas:
        # Sin nadie más por llamar, quienes ya han respondido suben al sitio de la lista.
        lado, pie = f'<div class="lado">\n<h2>No hay nadie más por llamar</h2>\n{pie}</div>', ""
    return _pagina("/presupuestos", clase, _con_mensaje(titulo, mensaje, tira), f'{escena}\n<div class="mesa">\n{hoja}\n{lado}\n</div>', pie)


# ---------- Hueco ----------


def _casilla(estado: str, nombre: str) -> str:
    if estado == "reservada":
        return f"<b>{_junto(nombre)}</b>"
    if estado == "cubierto":
        return f'<b class="puesta">{_esc(nombre)}</b>'
    if estado == "propuesto":
        return f'<b class="calco">¿{_junto(nombre)}?</b>'
    return "<b>Libre</b>"


def _tablero(hueco: dict, casilla: str) -> str:
    horas = "".join(
        f'<span class="hora h-{n}{" la-hora" if h == hueco["hora"] else ""}" role="columnheader">{h}</span> ' for n, h in enumerate(HORAS, 1)
    )
    filas = ""
    for g, ((centro, cabina), citas) in enumerate(zip(CABINAS, CITAS), 1):
        filas += f'<div class="g-{g}" role="row"><span class="gabinete" role="rowheader">{_esc(centro)}, {cabina}</span> '
        for n, nombre in enumerate(citas, 1):
            if nombre:
                filas += f'<span class="cita h-{n}{" tarde" if n > 4 else ""}" role="cell">{_esc(nombre)}</span> '
            else:
                filas += f'<span class="agujero h-{n}" role="cell">{casilla}</span> '
        filas += "</div>\n"
    return f"""<div class="tablero" role="table" aria-label="Citas del {_esc(fecha_larga(hueco["fecha"]))}">
<div role="row"><span class="oculto" role="columnheader">Centro y cabina</span> {horas}</div>
{filas}</div>"""


def _persona(n: int, persona: dict, hueco: dict) -> str:
    """Un pliegue de la lista. Mientras se puede cambiar, el permiso es una casilla."""
    situacion, permiso = persona["situacion"], persona["permiso"]
    turno = situacion in ("propuesta", "acepta") or (persona is hueco["siguiente"] and not hueco["propuesta"] and not hueco["aceptada"])
    texto = {"propuesta": "Por responder", "acepta": "Viene", "no puede": "No puede"}.get(situacion)
    if not texto:
        texto = persona["pega"] or "Le toca" if persona["pega"] or turno else "Con permiso" if permiso else "Sin permiso"
    clase = ' class="turno"' if turno else "" if permiso and situacion != "no puede" and not persona["pega"] else ' class="sin"'
    if situacion != "espera" or hueco["aceptada"] or persona["pega"]:
        pie = f"<span>{texto}</span>"
    else:
        marca, accion = ("true", "quitar-permiso") if permiso else ("false", "dar-permiso")
        pie = f"""<form method="post" action="/hueco"><input type="hidden" name="persona" value="{_esc(persona["id"])}"><input type="hidden" name="version" value="{_esc(persona["version"])}">
<button class="permiso" id="permiso-{_esc(persona["id"])}" role="checkbox" aria-checked="{marca}" aria-label="Permiso de {_esc(persona["nombre"])}, {texto.lower()}" name="accion" value="{accion}"><em>{texto}</em></button></form>"""
    return f"""<li{clase}><i>{n}</i> <b>{_esc(persona["nombre"])}</b> <small>{_esc(persona["tratamiento"])}</small> {pie}</li>
"""


def _figura(estado: str, mano: str, personajes: bool) -> str:
    """Quien enseña la tarjeta de la hora. Sin personajes, la tarjeta cuelga de la pared."""
    tarjeta = "" if estado == "cubierto" else f'<b aria-hidden="true">{_esc(mano)}</b>'
    celebra = " celebra" if estado == "cubierto" else ""
    papelitos = f'<div class="papelitos" aria-hidden="true">{"<i></i>" * 14}</div>' if celebra else ""
    if not personajes:
        return f'<div class="figura objetos{celebra}">{papelitos}{MUELA}{TELEFONO}{tarjeta}</div>'
    imagen = _imagen("/personajes/figura-cami-celebra.webp", 984, 1000) if celebra else _imagen("/personajes/figura-cami.webp", 1000, 934)
    return f'<div class="figura{celebra}">{papelitos}{imagen}{tarjeta}</div>'


def pantalla_hueco(demo: Demo, mensaje: str = "", personajes: bool = False) -> str:
    """Un hueco y su lista de espera. El aviso solo se lee: no se envía."""
    hueco, hoy = demo.hueco(), demo.hoy()
    propuesta, aceptada, siguiente = hueco["propuesta"], hueco["aceptada"], hueco["siguiente"]
    hora, dia = _esc(hueco["hora"]), cuando(hueco["fecha"], hoy)
    a_la_hora = f"a&nbsp;las&nbsp;{hora}"
    aviso = f'<div class="aviso"><p>Texto del aviso, solo para leer</p><blockquote>«{_esc(texto_aviso(hueco))}»</blockquote></div>'
    formulario = f'<form method="post" action="/hueco"><input type="hidden" name="version" value="{_esc(hueco["version"])}">'
    seguir = '<a class="boton" href="/resenas">Ver cómo fueron las visitas</a>'
    corregir = ""
    if hueco["corregible"]:
        corregir = f'{formulario}<button class="enlace" name="accion" value="corregir">Corregir lo de {_junto(hueco["corregible"])}</button></form>'

    def con_nota(titulo: str, nota: str) -> list[str]:
        return [f'<div class="bloque"><h2>{titulo}</h2>{seguir}{corregir}</div>', f'<div class="aviso nota"><p>{nota}</p></div>']

    clase, pestana, mano = "", f"{hueco['hora']}, hora libre", hueco["hora"]
    falta = next((v for v in demo.visitas() if v["situacion"] == "no vino" and v["permiso"]), None)
    if hueco["reservada"]:
        estado, pestana = "reservada", f"{hora}, reservada"
        titulo = f"{_junto(hueco['reservada'])} cancela su cita"
        partes = [f"""<div class="bloque"><h2>{_esc(hueco["centro"])} · {hora} · {_esc(hueco["tratamiento"])}</h2>
<p>Anota la cancelación y verás a quién de la lista de espera le sirve esa hora.</p>
{formulario}<button class="boton" name="accion" value="cancelar">Anotar cancelación</button></form></div>"""]
        if falta:
            partes.append(f'<div class="aviso nota"><p>{_junto(falta["nombre"])} pidió cita en la web y no vino.</p><a class="enlace" href="/resenas?ver={falta["id"]}">Ofrecerle otra hora</a></div>')
    elif aceptada:
        estado, pestana = "cubierto", f"{hueco['hora']}, ocupada"
        titulo = f"{_junto(aceptada['nombre'])} viene {_esc(dia)} {a_la_hora}"
        clase = " largo" if dia not in ("hoy", "mañana") else ""
        partes = con_nota(f"Es en {_esc(hueco['centro'])}, cabina&nbsp;{_esc(hueco['cabina'])}", "No se propone a nadie más. Los demás siguen en la lista, por orden de llegada.")
    elif propuesta:
        estado, pestana, mano = "propuesto", f"{hueco['hora']}, sin confirmar", propuesta["nombre"]
        nombre = _junto(propuesta["nombre"])
        titulo = f"Falta que responda {nombre}"
        partes = [aviso, f"""<div class="bloque"><h2>¿Qué ha dicho {nombre}?</h2>
{formulario}<input type="hidden" name="persona" value="{_esc(propuesta["id"])}"><div class="dos"><button class="boton" name="accion" value="acepta">Acepta</button><button class="boton claro" name="accion" value="no-puede">No puede</button></div></form>{corregir}</div>"""]
    elif siguiente:
        estado, titulo, nombre = "libre", f"Queda libre la hora de&nbsp;las&nbsp;{hora}", _junto(siguiente["nombre"])
        partes = [f"""<div class="bloque"><h2>Le toca a {nombre}</h2><p>{_esc(hueco["tratamiento"])} en {_esc(hueco["centro"])}. Es la primera persona con permiso que puede venir a esa hora.</p>
<div class="al-lado">{formulario}<button class="boton" name="accion" value="proponer">Proponer a {nombre}</button></form>{corregir if hueco["cancelada"] else ""}</div></div>""", aviso]
    elif not hueco["en_espera"]:
        estado, titulo = "nadie", f"Nadie puede venir {a_la_hora}"
        partes = con_nota("La hora sigue libre", "No queda nadie en la lista a quien le sirva esta hora.")
    elif hueco["han_dicho_no"]:
        estado, titulo = "nadie", f"Nadie puede venir {a_la_hora}"
        partes = con_nota("La hora sigue libre", "No queda nadie con permiso en la lista de espera. Si alguien te lo da, marca su casilla.")
    else:
        estado, titulo = "nadie", f"Queda libre la hora de&nbsp;las&nbsp;{hora}"
        partes = con_nota("Nadie ha dado permiso", "Marca en la lista de espera la casilla de quien te dé permiso. Después podrás proponerle la hora.")
    # Los botones cambian de sitio en cada paso: un doble clic no responde por nadie.
    if hueco["alterna"] and estado != "libre":
        partes.reverse()

    nombre = (aceptada or propuesta or {"nombre": ""})["nombre"]
    casilla = _casilla(estado, hueco["reservada"] or nombre)
    larga = fecha_larga(hueco["fecha"])
    letrero = f"{dia.capitalize()}, {larga}" if dia in ("hoy", "mañana") else larga.capitalize()
    agenda = f"Agenda de {dia}" if dia in ("hoy", "mañana") else f"Agenda del {larga}"
    tira = _tira(mensaje, demo)
    lista = "".join(_persona(n, p, hueco) for n, p in enumerate(hueco["personas"], 1))
    cuerpo = f"""<h1>{titulo}</h1>
<div class="vista">
<div class="mini" aria-hidden="true"><span>{hora}</span><div class="agujero">{casilla}</div></div>
{_figura(estado, mano, personajes)}
{CAMPANILLA}
</div>
{_hoja(pestana, chr(10).join(partes), tira)}
<section class="agenda" aria-label="{_esc(agenda)}"><p class="fecha-dia">{_esc(letrero)}</p>
{_tablero(hueco, casilla)}
</section>
<aside class="espera" aria-label="Lista de espera">
<h2>Lista de espera, por orden de llegada</h2>
<ol>
{lista}</ol>
</aside>"""
    clase = f"cami {estado}{clase}" + ("" if personajes else " sin-personajes")
    # El título dice en qué ha quedado la hora: así se nota el cambio sin ver la pantalla.
    en_que_queda = html.unescape(titulo).replace("\u00a0", " ")
    return _pagina("/hueco", clase, _con_mensaje(en_que_queda, mensaje, tira), cuerpo)


# ---------- Reseñas ----------

RESPUESTAS_VISTA = (("bien", "Bien", "verde"), ("regular", "Regular", "amarillo"), ("mal", "Mal", "rosa"), ("sin respuesta", "No contesta", "arena"))
COMO_FUE = {
    "bien": "Dijo que le fue bien",
    "regular": "Dijo que le fue regular",
    "mal": "Dijo que le fue mal",
    "otra cita": "Quiere otra cita",
    "no quiere": "Ya no le interesa",
    "sin respuesta": "No ha contestado",
}
FALTAS = ("no vino", "avisada", "cerrada")


def _de_pila(nombre: str) -> str:
    return nombre.split()[0]


def texto_pregunta(visita: dict, hoy: date) -> str:
    dia = cuando(visita["fecha"], hoy)
    return TEXTO_PREGUNTA.format(**{"nombre": _de_pila(visita["nombre"]), "clínica": CLINICA, "día": dia})


def texto_falta(visita: dict, hoy: date) -> str:
    return TEXTO_FALTA.format(**{"nombre": _de_pila(visita["nombre"]), "clínica": CLINICA, "día": cuando(visita["fecha"], hoy)})


def texto_invitacion(visita: dict) -> str:
    """El mismo texto para todas las personas: solo cambia el nombre."""
    return TEXTO_INVITACION.format(nombre=_de_pila(visita["nombre"]))


def _cola_visita(visita: dict, hoy: date) -> str:
    """Una línea de la lista: en qué ha quedado."""
    if visita["grupo"] in ("Llamar hoy", "Falta la invitación"):
        return COMO_FUE[visita["respuesta"]]
    return f"{visita['tratamiento']}, {cuando(visita['fecha'], hoy)}"


def _pasos_visita(visita: dict) -> str:
    pasos = [("Visita", f"{visita['tratamiento']}, a las {visita['hora']}")]
    if not visita["permiso"]:
        pasos.append(("Permiso", "No ha dado permiso para escribirle"))
    elif visita["situacion"] in FALTAS:
        pasos.append(("Falta", "Pidió la cita en la web y no vino"))
        if visita["situacion"] == "no vino":
            pasos.append(("Ahora", "Toca ofrecerle otra hora"))
        else:
            pasos.append(("Mensaje", "Ya se le ha ofrecido otra hora"))
            pasos.append(("Respuesta", COMO_FUE[visita["respuesta"]]) if visita["respuesta"] else ("Ahora", "Falta que responda"))
    elif visita["situacion"] == "por preguntar":
        pasos.append(("Ahora", "Toca preguntarle qué tal"))
    else:
        pasos.append(("Pregunta", "Ya se le ha preguntado"))
        pasos.append(("Respuesta", COMO_FUE[visita["respuesta"]]) if visita["respuesta"] else ("Ahora", "Falta que responda"))
    if visita["situacion"] == "invitada":
        pasos.append(("Reseña", "Invitación preparada, como a todo el mundo"))
    if visita["llamada"]:
        pasos.append(("Llamada", "Ya se ha hablado con esta persona"))
    elif visita["por_llamar"]:
        pasos.append(("Aviso", "El responsable debe llamar hoy"))
    return "\n".join(f"<li><b>{_esc(f)}</b> {_esc(t)}</li>" for f, t in pasos)


def _accion_visita(visita: dict, hoy: date, siguiente: dict | None) -> str:
    """Lo que toca hacer con esa persona: un texto para leer y un botón, o las tres respuestas."""
    ocultos = "".join(f'<input type="hidden" name="{n}" value="{_esc(visita[c])}">' for n, c in (("persona", "id"), ("version", "version")))
    formulario = f'<form method="post" action="/resenas">{ocultos}'
    corregir = f'{formulario}<button class="enlace" name="accion" value="corregir">Corregir el último paso</button></form>' if visita["corregible"] else ""
    seguir = f'<a class="enlace" href="/resenas?ver={_esc(siguiente["id"])}">Seguir con {_junto(siguiente["nombre"])}</a>' if siguiente else ""
    enlaces = f'<div class="enlaces">{corregir}{seguir}</div>' if corregir or seguir else ""

    def con_texto(rotulo: str, texto: str, accion: str, boton: str) -> str:
        return f"""<div class="aviso"><p>{rotulo}</p><blockquote>«{_esc(texto)}»</blockquote></div>
<div class="llamada">{formulario}<button class="boton" name="accion" value="{accion}">{boton}</button></form>{enlaces}</div>"""

    if not visita["permiso"] and visita["situacion"] != "avisada":
        return f"""<div class="aviso"><p>Sin permiso no se le escribe. Puedes preguntarle en persona la próxima vez que venga.</p></div>
<div class="llamada">{enlaces}</div>"""
    if visita["situacion"] == "no vino":
        return con_texto("Texto para ofrecerle otra hora, solo para leer", texto_falta(visita, hoy), "avisar", "Anotar aviso")
    if visita["situacion"] == "avisada":
        return f"""<div class="llamada">
<h2>¿Qué ha respondido {_junto(_de_pila(visita["nombre"]))}?</h2>
{formulario}<div class="resultados tres">
<button class="papel verde" name="accion" value="otra cita">Quiere otra cita</button>
<button class="papel arena" name="accion" value="no quiere">Ya no le interesa</button>
<button class="papel rosa" name="accion" value="sin respuesta">No contesta</button>
</div></form>{enlaces}</div>"""
    if visita["situacion"] == "por preguntar":
        return con_texto("Texto de la pregunta, solo para leer", texto_pregunta(visita, hoy), "preguntar", "Anotar pregunta")
    if visita["situacion"] == "preguntada":
        papeles = "".join(
            f'<button class="papel {color}" name="accion" value="{valor}">{texto} <small>{"Avisa para llamar hoy" if valor in ("regular", "mal") else "Sin aviso"}</small></button>\n'
            for valor, texto, color in RESPUESTAS_VISTA
        )
        return f"""<div class="llamada">
<h2>¿Qué ha respondido {_junto(_de_pila(visita["nombre"]))}?</h2>
{formulario}<div class="resultados">
{papeles}</div></form>{enlaces}</div>"""
    if visita["situacion"] == "respondida":
        return con_texto("Invitación para Google, el mismo texto para todo el mundo", texto_invitacion(visita), "invitar", "Anotar invitación")
    if visita["por_llamar"]:
        return f"""<div class="aviso"><p>Llama hoy y escucha. La reseña es suya: no le pidas que la cambie ni que la quite.</p></div>
<div class="llamada">{formulario}<button class="boton" name="accion" value="llamada">Anotar llamada</button></form>{enlaces}</div>"""
    if visita["respuesta"] == "otra cita":
        detalle = {
            "espera": "Ya está en la lista de espera, la última. Se le propondrá una hora cuando le toque.",
            "propuesta": "Ya tiene una hora propuesta. Falta su respuesta.",
            "acepta": "Ha aceptado la hora propuesta.",
            "no puede": "No puede venir a la hora propuesta.",
        }[visita["situacion_hueco"]]
        return f"""<div class="aviso"><p>{detalle}</p></div>
<div class="llamada"><a class="boton" href="/hueco">Ver la agenda</a>{enlaces}</div>"""
    cierre = "Con esta persona ya está todo hecho."
    return f"""<div class="aviso"><p>{cierre}</p></div>
<div class="llamada">{enlaces}</div>"""


def pantalla_resenas(demo: Demo, ver: int = 0, mensaje: str = "", personajes: bool = False) -> str:
    """Cómo fueron las visitas de los dos últimos días y a quién toca escribir o llamar. No envía nada."""
    filas, hoy = demo.visitas(), demo.hoy()
    abiertas = [f for f in filas if f["grupo"] in GRUPOS_VISITAS[:-1]]
    hechas = [f for f in filas if not f["grupo"]]
    primera = next((f for f in abiertas if f["grupo"] != "Esperan respuesta"), abiertas[0] if abiertas else None)
    fila = next((f for f in filas if f["id"] == ver), None) or primera
    siguiente = next((f for f in abiertas if f is not fila and f["grupo"] != "Esperan respuesta"), None)
    siguiente = siguiente or next((f for f in abiertas if f is not fila), None)
    tira = _tira(mensaje, demo)
    clase = "tiro resenas" + ("" if personajes else " sin-personajes")
    llamadas = sum(f["por_llamar"] for f in filas)
    dias = " y ".join(f"de {cuando(d, hoy)}".replace("de el ", "del ") for d in sorted({f["fecha"] for f in filas}))
    resumen = f"<p>Visitas {_esc(dias)}. {'Nadie espera una llamada.' if not llamadas else 'Una persona espera tu llamada.' if llamadas == 1 else f'{llamadas} personas esperan tu llamada.'}</p>\n"
    if fila:
        nombre = _junto(fila["nombre"])
        titulo = {
            "Llamar hoy": f"Llama a {nombre}",
            "Falta la invitación": f"Invita a {nombre}",
            "Por preguntar": f"Pregunta a {nombre}",
            "No vino": f"Escribe a {nombre}",
            "Esperan respuesta": f"Falta que responda {nombre}",
            "Sin permiso": f"No escribas a {nombre}",
        }.get(fila["grupo"], f"{nombre}, terminado")
        dentro = f"""<div class="importe"><p class="cifra">{_esc(fila["hora"])}</p><p class="dias"><strong>{_esc(cuando(fila["fecha"], hoy).capitalize())}</strong><br>{_esc(fila["tratamiento"])}</p></div>
<ol class="pasos">
{_pasos_visita(fila)}
</ol>
{_accion_visita(fila, hoy, siguiente)}"""
        hoja = _hoja(fila["grupo"] or "Terminada", dentro, tira)
    else:
        titulo = "Has terminado con las&nbsp;visitas"
        dentro = f"""<div class="importe"><p class="cifra">{len(hechas)}</p><p class="dias"><strong>Visitas revisadas</strong><br>La misma invitación para quien vino</p></div>
<div class="llamada"><h2>Ahora, mira si hay una hora libre</h2>
<a class="boton" href="/hueco">Ir a los huecos</a></div>"""
        hoja = _hoja("Al día", dentro, tira)
    grupos = ""
    for n, grupo in enumerate(GRUPOS_VISITAS, 1):
        suyas = "".join(
            f'<li><a href="/resenas?ver={_esc(f["id"])}"><b>{_esc(f["nombre"])}</b> <span>{_esc(_cola_visita(f, hoy))}</span> <strong>{_esc(f["hora"])}</strong></a></li>\n'
            for f in filas
            if f["grupo"] == grupo and f is not fila
        )
        if suyas:
            grupos += f'<section class="grupo tono-{min(n, 4)}"><h3>{grupo}</h3><ul>\n{suyas}</ul></section>\n'
    lado = f'<aside class="lado" aria-label="Las demás visitas">\n<h2>{"Las demás visitas" if grupos else "No queda nadie más"}</h2>\n{grupos}</aside>'
    lineas = "".join(
        f'<li><b>{_esc(f["nombre"])}</b> <span>{_esc(COMO_FUE[f["respuesta"]])}</span> <strong>{_esc(f["hora"])}</strong> '
        f'<a class="enlace" href="/resenas?ver={_esc(f["id"])}">Ver<span class="oculto"> lo de {_esc(f["nombre"])}</span></a></li>\n'
        for f in hechas
        if f is not fila
    )
    pie = f'<section class="hechos" aria-label="Terminadas"><ul>\n{lineas}</ul></section>\n' if lineas else ""
    escena = _escena(titulo, resumen, "", personajes)
    en_que_queda = html.unescape(titulo).replace("\u00a0", " ")
    return _pagina("/resenas", clase, _con_mensaje(en_que_queda, mensaje, tira), f"{escena}\n<div class=\"mesa\">\n{hoja}\n{lado}\n</div>", pie)
