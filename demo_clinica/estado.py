"""Datos inventados y reglas de las tres pantallas. Todo vive en memoria y se pierde al cerrar."""

from __future__ import annotations

from datetime import date, timedelta
import secrets
import sqlite3
import threading
import time
from typing import Callable

CLINICA = "Clínica de ejemplo"
TEXTO_AVISO = "Hay una hora libre el {fecha} a las {hora} en {clínica}. Responde si la quieres."

RESULTADOS = ("sin respuesta", "volver a llamar", "pide cita", "no le interesa")
ESTADOS_CERRADOS = ("pide cita", "no le interesa")
GRUPOS = ("Atrasada", "Hoy", "Sin fecha", "Más adelante")
# Un clic que llega antes de este tiempo tras un cambio es el segundo golpe de un doble clic.
SEGUNDOS_DOBLE_CLIC = 1.0
# Tras anotar una llamada, los botones de la persona siguiente quedan en el mismo sitio: el margen es mayor.
SEGUNDOS_OTRA_LLAMADA = 2.0
# «Otro día» admite fechas hasta este plazo: medio año, para que un día y su mes solo puedan ser de un año.
DIAS_MAXIMOS = 182

HORAS = ("9:30", "10:30", "11:30", "12:30", "16:00", "17:00", "18:00")
# Cada fila del tablero es una cabina de uno de los dos centros.
CABINAS = (("Centro", 1), ("Centro", 2), ("Norte", 1))
HORA_LIBRE, CENTRO_LIBRE, CABINA_LIBRE = "11:30", "Norte", 1
# Quien tiene esa hora al empezar y llama para cancelarla.
QUIEN_CANCELA = "Lía B."
# None identifica la cita que se puede cancelar.
CITAS = (
    ("Nora C.", "Iván T.", "Lola G.", "Aina N.", "Saúl I.", "Gala L.", "Marc F."),
    ("Hugo N.", "Irene F.", "Sofía E.", "Raúl M.", "Jorge Q.", "Olga N.", "Leo E."),
    ("Bea H.", "Dani R.", None, "Óscar D.", "Rubén D.", "Julio M.", "Sara S."),
)

ESQUEMA = """
DROP TABLE IF EXISTS llamadas;
DROP TABLE IF EXISTS presupuestos;
DROP TABLE IF EXISTS personas;
DROP TABLE IF EXISTS hueco;
DROP TABLE IF EXISTS visitas;
CREATE TABLE presupuestos (id INTEGER PRIMARY KEY, nombre TEXT, importe INTEGER, entregado TEXT, version TEXT, anotado TEXT);
CREATE TABLE llamadas (id INTEGER PRIMARY KEY AUTOINCREMENT, presupuesto INTEGER, fecha TEXT, resultado TEXT, proxima TEXT);
CREATE TABLE personas (id INTEGER PRIMARY KEY, nombre TEXT, apuntada TEXT, permiso INTEGER, situacion TEXT DEFAULT 'espera', version TEXT,
  tratamiento TEXT, centro TEXT, franja TEXT, visita INTEGER);
CREATE TABLE hueco (fecha TEXT, hora TEXT, centro TEXT, cabina INTEGER, clinica TEXT, reservada TEXT, tratamiento TEXT DEFAULT 'Primera visita', alterna INTEGER DEFAULT 0);
CREATE TABLE visitas (id INTEGER PRIMARY KEY, nombre TEXT, hora TEXT, fecha TEXT, tratamiento TEXT, permiso INTEGER, situacion TEXT,
  respuesta TEXT, llamada INTEGER DEFAULT 0, version TEXT);
"""

# Las fechas son días laborables respecto a hoy: -1 es el anterior y 1 es el siguiente.
# Nombre, importe, entrega y última llamada, si la hay: fecha, resultado y próxima.
PRESUPUESTOS = (
    ("Andrés V.", 1175, -8, (-6, "volver a llamar", -1)),
    ("Carmen T.", 620, -12, (-3, "sin respuesta", 0)),
    ("Marta R.", 1840, -16, None),
    ("Javier M.", 2950, -11, None),
    ("Lucía P.", 480, -7, None),
    ("Nuria B.", 3260, -4, (-2, "volver a llamar", 3)),
    ("Elena C.", 890, -13, (-2, "pide cita", None)),
    ("Sergio L.", 2100, -9, (-5, "no le interesa", None)),
)
# Nombre, día en que se apuntó, permiso para avisarle, qué espera, a qué centro va y a qué horas. Sin centro o sin franja, le da igual.
PERSONAS = (
    ("Rosa G.", -21, 0, "Primera visita", "", ""),
    ("Pablo S.", -17, 1, "Primera visita", "", "mañana"),
    ("Inés M.", -11, 1, "Primera visita", "Norte", ""),
    ("Tomás H.", -7, 1, "Láser", "Centro", ""),
    ("Clara V.", -5, 1, "Revisión", "", ""),
)

# Las visitas terminadas: nombre, día, hora, tratamiento, permiso para escribirle, situación y respuesta.
# El día 0 es hoy, o el último de trabajo si hoy no se trabaja. El -1 es el anterior.
VISITAS = (
    ("Alba C.", -1, "9:30", "Limpieza facial", 1, "por preguntar", None),
    ("Luis T.", 0, "10:30", "Láser", 1, "por preguntar", None),
    ("Eva G.", -1, "11:30", "Primera visita", 1, "preguntada", None),
    ("Julia N.", -1, "12:30", "Revisión", 0, "por preguntar", None),
    ("Paula I.", 0, "9:30", "Láser", 1, "por preguntar", None),
    ("Noa F.", -1, "18:00", "Limpieza facial", 1, "invitada", "bien"),
    ("Víctor L.", -1, "17:00", "Primera visita", 1, "no vino", None),
)
RESPUESTAS = ("bien", "regular", "mal", "sin respuesta")
GRUPOS_VISITAS = ("Llamar hoy", "Falta la invitación", "Por preguntar", "No vino", "Esperan respuesta", "Sin permiso")
TEXTO_PREGUNTA = "Hola, {nombre}. Te escribimos de {clínica}. ¿Qué tal te fue {día}? Si algo no te encajó, dínoslo y te llamamos."
# Para quien pidió la primera visita en la web y no apareció.
RESPUESTAS_FALTA = ("otra cita", "no quiere", "sin respuesta")
TEXTO_FALTA = "Hola, {nombre}. Te esperábamos {día} en {clínica}. Si te sigue interesando, te buscamos otra hora. ¿Qué día te viene bien?"
# Un solo texto para todo el mundo: no depende de lo que haya respondido ni de si ha respondido.
TEXTO_INVITACION = "Gracias por venir, {nombre}. Si te apetece, deja tu opinión en Google, sea la que sea. [Enlace de ejemplo]"

FESTIVOS_FIJOS = {(1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)}


def viernes_santo(anio: int) -> date:
    """Dos días antes del Domingo de Pascua, con el cálculo gregoriano de siempre."""
    a, b, c = anio % 19, anio // 100, anio % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    s = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * s) // 451
    mes, dia = divmod(h + s - 7 * m + 114, 31)
    return date(anio, mes, dia + 1) - timedelta(days=2)


def es_laborable(dia: date) -> bool:
    """De lunes a viernes, sin los festivos nacionales. No conoce los autonómicos ni los locales."""
    return dia.weekday() < 5 and (dia.month, dia.day) not in FESTIVOS_FIJOS and dia != viernes_santo(dia.year)


def mover_laborables(dia: date, pasos: int) -> date:
    """Avanza o retrocede días laborables. Con 0, devuelve ese día o, si no se trabaja, el siguiente."""
    if not pasos:
        return dia if es_laborable(dia) else mover_laborables(dia, 1)
    sentido = timedelta(days=1 if pasos > 0 else -1)
    for _ in range(abs(pasos)):
        dia += sentido
        while not es_laborable(dia):
            dia += sentido
    return dia


def siguiente_laborable(dia: date) -> date:
    return mover_laborables(dia, 1)


class Demo:
    """Estado compartido de la demostración, con un cerrojo porque el servidor usa hilos."""

    def __init__(self, hoy: Callable[[], date] = date.today, reloj: Callable[[], float] = time.monotonic):
        self.hoy = hoy
        self.reloj = reloj
        self.cerrojo = threading.RLock()
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.reiniciar()

    def cerrar(self) -> None:
        """Suelta los datos. Después no se puede usar."""
        with self.cerrojo:
            self.conn.close()

    def reiniciar(self) -> None:
        """Vuelve a los datos inventados del principio."""
        hoy = self.hoy()

        def fecha(pasos: int | None) -> str | None:
            return None if pasos is None else mover_laborables(hoy, pasos).isoformat()

        with self.cerrojo, self.conn:
            self.conn.executescript(ESQUEMA)
            for n, (nombre, importe, entrega, llamada) in enumerate(PRESUPUESTOS, 1):
                self.conn.execute(
                    "INSERT INTO presupuestos VALUES (?, ?, ?, ?, ?, NULL)", (n, nombre, importe, fecha(entrega), secrets.token_hex(4))
                )
                if llamada:
                    self._guardar_llamada(n, fecha(llamada[0]), llamada[1], fecha(llamada[2]))
            for nombre, apuntada, permiso, tratamiento, centro, franja in PERSONAS:
                self.conn.execute(
                    "INSERT INTO personas (nombre, apuntada, permiso, version, tratamiento, centro, franja) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (nombre, fecha(apuntada), permiso, secrets.token_hex(4), tratamiento, centro, franja),
                )
            self.conn.execute(
                "INSERT INTO hueco (fecha, hora, centro, cabina, clinica, reservada) VALUES (?, ?, ?, ?, ?, ?)",
                (siguiente_laborable(hoy).isoformat(), HORA_LIBRE, CENTRO_LIBRE, CABINA_LIBRE, CLINICA, QUIEN_CANCELA),
            )
            ultimo = 0 if es_laborable(hoy) else -1
            for nombre, dia, hora, tratamiento, permiso, situacion, respuesta in VISITAS:
                self.conn.execute(
                    "INSERT INTO visitas (nombre, hora, fecha, tratamiento, permiso, situacion, respuesta, version) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (nombre, hora, fecha(ultimo + dia), tratamiento, permiso, situacion, respuesta, secrets.token_hex(4)),
                )
            # Lo que había antes de cada respuesta, para poder corregirla.
            self.antes_hueco: list[tuple[str, dict[int, str], int]] = []
            self.antes_visita: dict[int, list[tuple]] = {}
            self.clic_visita: tuple | None = None
            self.visita_en = self.reloj() - SEGUNDOS_DOBLE_CLIC
            self.ultimo_envio: tuple | None = None
            self.ultimo_clic: tuple | None = None
            self.llamada_en = self.reloj()
            self._cambiar_version()
            self.sin_cambios = True

    # Presupuestos por llamar

    def _guardar_llamada(self, presupuesto_id: int, fecha: str | None, resultado: str, proxima: str | None) -> None:
        self.conn.execute(
            "INSERT INTO llamadas (presupuesto, fecha, resultado, proxima) VALUES (?, ?, ?, ?)",
            (presupuesto_id, fecha, resultado, proxima),
        )

    def presupuestos(self) -> list[dict]:
        """Los presupuestos en el orden de llamada y, al final, los que ya tienen respuesta."""
        with self.cerrojo:
            filas = [dict(f) for f in self.conn.execute("SELECT * FROM presupuestos ORDER BY id")]
            llamadas = [dict(f) for f in self.conn.execute("SELECT * FROM llamadas ORDER BY id")]
            hoy = self.hoy()
        for fila in filas:
            fila["llamadas"] = [ll for ll in llamadas if ll["presupuesto"] == fila["id"]]
            ultima = fila["llamadas"][-1] if fila["llamadas"] else {"id": 0, "fecha": None, "resultado": "por llamar", "proxima": None}
            fila.update(estado=ultima["resultado"], ultimo=ultima["fecha"], proxima=ultima["proxima"], turno=ultima["id"])
            fila["cerrado"] = fila["estado"] in ESTADOS_CERRADOS
            fila["corregible"] = fila["cerrado"] or fila["anotado"] == hoy.isoformat()
            fila["dias"] = (hoy - date.fromisoformat(fila["ultimo"] or fila["entregado"])).days
            if fila["proxima"]:
                proxima = date.fromisoformat(fila["proxima"])
                fila["grupo"] = "Hoy" if proxima == hoy else "Atrasada" if proxima < hoy else "Más adelante"
            else:
                fila["grupo"] = None if fila["cerrado"] else "Sin fecha"
        abiertos = [f for f in filas if not f["cerrado"]]
        # Con fecha, manda la fecha. Sin fecha, primero quien lleva más días sin una llamada.
        abiertos.sort(key=lambda f: (GRUPOS.index(f["grupo"]), f["proxima"] or "", 0 if f["proxima"] else -f["dias"], f["turno"], f["id"]))
        cerrados = sorted((f for f in filas if f["cerrado"]), key=lambda f: (f["ultimo"], f["turno"]), reverse=True)
        return abiertos + cerrados

    def presupuesto(self, presupuesto_id: int) -> dict | None:
        return next((f for f in self.presupuestos() if f["id"] == presupuesto_id), None)

    def dias_para_elegir(self) -> list[date]:
        """Los cuatro días laborables siguientes."""
        return [mover_laborables(self.hoy(), n) for n in range(1, 5)]

    def _proxima(self, resultado: str, dia: str) -> str | None:
        """Comprueba la próxima llamada. Lanza ValueError con la clave del mensaje que explica el fallo."""
        if resultado not in RESULTADOS:
            raise ValueError("resultado")
        if resultado in ESTADOS_CERRADOS:
            return None
        if resultado == "sin respuesta":
            return siguiente_laborable(self.hoy()).isoformat()
        if not dia:
            raise ValueError("dia")
        try:
            proxima = date.fromisoformat(dia)
        except ValueError:
            raise ValueError("fecha") from None
        if not 0 <= (proxima - self.hoy()).days <= DIAS_MAXIMOS or not es_laborable(proxima):
            raise ValueError("fecha")
        return proxima.isoformat()

    def anotar_llamada(self, presupuesto_id: int, resultado: str, dia: str = "", corrige: bool = False) -> None:
        """Guarda la llamada de hoy. Al corregir, sustituye la última llamada y conserva su fecha.

        Quien ya ha respondido no recibe más llamadas: lo que se anota en su hoja siempre corrige.
        """
        fecha = hoy = self.hoy().isoformat()
        with self.cerrojo, self.conn:
            proxima = self._proxima(resultado, dia)
            fila = self.presupuesto(presupuesto_id)
            if not fila:
                raise ValueError("resultado")
            if fila["cerrado"] or (corrige and fila["corregible"]):
                fecha = fila["ultimo"]
                self.conn.execute("DELETE FROM llamadas WHERE id = ?", (fila["turno"],))
            self.conn.execute(
                "UPDATE presupuestos SET version = ?, anotado = ? WHERE id = ?", (secrets.token_hex(4), hoy, presupuesto_id)
            )
            self._guardar_llamada(presupuesto_id, fecha, resultado, proxima)
            self.sin_cambios = False

    def enviar_llamada(self, presupuesto_id: int, resultado: str, dia: str, version: str, corrige: bool = False) -> tuple[str, int]:
        """Aplica un envío de la pantalla. Devuelve la clave de su mensaje y la persona de la que habla.

        «guardada»: queda anotado, también si es el mismo envío repetido.
        «doble»: es el segundo golpe de un doble clic y ha caído en otra persona. No guarda nada.
        «cambio»: la página era antigua. No guarda nada.
        """
        envio = (presupuesto_id, resultado, dia, version)
        with self.cerrojo:
            reciente = self.reloj() - self.llamada_en < SEGUNDOS_OTRA_LLAMADA
            if reciente and envio == self.ultimo_envio:
                return "guardada", presupuesto_id
            fila = self.presupuesto(presupuesto_id)
            if not fila or fila["version"] != version:
                return "cambio", presupuesto_id
            if reciente:
                return ("doble", self.ultimo_envio[0]) if self.ultimo_envio else ("cambio", presupuesto_id)
            self.anotar_llamada(presupuesto_id, resultado, dia, corrige)
            self.ultimo_envio, self.llamada_en = envio, self.reloj()
            return "guardada", presupuesto_id

    # Hueco y lista de espera

    def _cambiar_version(self, persona_id: int = 0) -> None:
        """Marca que el hueco o su lista han cambiado. Así se reconocen una pestaña antigua y un doble clic."""
        self.version = secrets.token_hex(4)
        self.cambio_en = self.reloj()
        self.sin_cambios = False
        if persona_id:
            self.conn.execute("UPDATE personas SET version = ? WHERE id = ?", (secrets.token_hex(4), persona_id))

    def hueco(self) -> dict:
        """Devuelve el hueco, la lista por orden de llegada y la persona elegida, si la hay."""
        with self.cerrojo:
            datos = dict(self.conn.execute("SELECT * FROM hueco").fetchone(), version=self.version)
            personas = [dict(f) for f in self.conn.execute("SELECT * FROM personas ORDER BY apuntada, id")]
        for persona in personas:
            persona["pega"] = self._pega(persona, datos)
        datos["personas"] = personas
        datos["propuesta"] = next((p for p in personas if p["situacion"] == "propuesta"), None)
        datos["aceptada"] = next((p for p in personas if p["situacion"] == "acepta"), None)
        datos["siguiente"] = None if datos["reservada"] else next((p for p in personas if p["situacion"] == "espera" and p["permiso"] and not p["pega"]), None)
        datos["en_espera"] = any(p["situacion"] == "espera" and not p["pega"] for p in personas)
        datos["han_dicho_no"] = any(p["situacion"] == "no puede" for p in personas)
        # Sin respuestas que deshacer, lo último que se puede corregir es la cancelación.
        cancelada = not (datos["reservada"] or self.antes_hueco or datos["propuesta"] or datos["aceptada"])
        datos["cancelada"] = QUIEN_CANCELA if cancelada else ""
        datos["corregible"] = self.antes_hueco[-1][0] if self.antes_hueco else datos["cancelada"]
        return datos

    @staticmethod
    def _pega(persona: dict, hueco: dict) -> str:
        """Por qué esa hora no le sirve a esa persona. Vacío si le sirve."""
        if persona["centro"] and persona["centro"] != hueco["centro"]:
            return f"Solo {persona['centro']}"
        franja = "mañana" if int(hueco["hora"].split(":")[0]) < 14 else "tarde"
        if persona["franja"] and persona["franja"] != franja:
            return f"Solo {persona['franja']}s"
        if persona["tratamiento"] != hueco["tratamiento"]:
            return "Otra cita"
        return ""

    def cancelar(self) -> bool:
        """Libera la reserva original una sola vez. Una aceptación posterior queda a salvo."""
        with self.cerrojo, self.conn:
            if not self.conn.execute("UPDATE hueco SET reservada = NULL WHERE reservada IS NOT NULL").rowcount:
                return False
            self._cambiar_version()
            return True

    def corregir_respuesta(self) -> bool:
        """Deshace la última respuesta del hueco o, si no hay ninguna, la cancelación."""
        with self.cerrojo, self.conn:
            if self.hueco()["cancelada"]:
                self.conn.execute("UPDATE hueco SET reservada = ?", (QUIEN_CANCELA,))
                self._cambiar_version()
                return True
            if not self.antes_hueco:
                return False
            _, situaciones, alterna = self.antes_hueco.pop()
            # Quien entró en la lista después no está en la copia: si tenía la hora propuesta, vuelve a esperar.
            self.conn.execute("UPDATE personas SET situacion = 'espera' WHERE situacion = 'propuesta'")
            for persona_id, situacion in situaciones.items():
                self.conn.execute("UPDATE personas SET situacion = ? WHERE id = ?", (situacion, persona_id))
            # El botón «Corregir» no puede caer donde van a salir «Acepta» y «No puede».
            self.conn.execute("UPDATE hueco SET alterna = ?", (alterna,))
            self._cambiar_version()
            return True

    def pulsar(self, accion: str, persona_id: int, version: str) -> bool:
        """Aplica un clic de la pantalla del hueco. Devuelve False si no cuenta y no guarda nada.

        Un permiso lleva la versión de su persona: dos permisos seguidos de personas distintas se guardan.
        Lo demás lleva la versión del hueco entero. Tras un permiso se puede proponer o responder enseguida:
        esos botones están en otro sitio, así que no es un doble clic.
        """
        clic = (accion, persona_id, version)
        permiso = accion in ("dar-permiso", "quitar-permiso")
        with self.cerrojo:
            if self.reloj() - self.cambio_en < SEGUNDOS_DOBLE_CLIC:
                if clic == self.ultimo_clic:
                    return True
                anterior = self.ultimo_clic or ("", 0, "")
                if not anterior[0].endswith("-permiso") or (permiso and anterior[1] == persona_id):
                    return False
            if permiso:
                persona = next((p for p in self.hueco()["personas"] if p["id"] == persona_id), None)
                hecho = bool(persona) and persona["version"] == version and self.guardar_permiso(persona_id, accion == "dar-permiso")
            elif version != self.version:
                hecho = False
            elif accion == "cancelar":
                hecho = self.cancelar()
            elif accion == "proponer":
                hecho = self.proponer()
            elif accion == "corregir":
                hecho = self.corregir_respuesta()
            else:
                hecho = accion in ("acepta", "no-puede") and self.responder(persona_id, accion == "acepta")
            if hecho:
                self.ultimo_clic = clic
            return hecho

    def guardar_permiso(self, persona_id: int, permiso: bool) -> bool:
        """Guarda el permiso de una persona que sigue en espera, mientras el hueco no esté cubierto."""
        with self.cerrojo, self.conn:
            if self.hueco()["aceptada"]:
                return False
            cambio = self.conn.execute(
                "UPDATE personas SET permiso = ? WHERE id = ? AND situacion = 'espera'", (int(permiso), persona_id)
            )
            if cambio.rowcount:
                self._cambiar_version(persona_id)
            return bool(cambio.rowcount)

    def proponer(self, alterna: bool = False) -> bool:
        """Elige a la primera persona en espera con permiso, si nadie tiene ya el hueco."""
        with self.cerrojo, self.conn:
            actual = self.hueco()
            elegida = actual["siguiente"]
            if actual["propuesta"] or actual["aceptada"] or not elegida:
                return False
            self.conn.execute("UPDATE personas SET situacion = 'propuesta' WHERE id = ?", (elegida["id"],))
            self.conn.execute("UPDATE hueco SET alterna = ?", (int(alterna),))
            self._cambiar_version(elegida["id"])
            return True

    def responder(self, persona_id: int, acepta: bool) -> bool:
        """Anota la respuesta de quien tiene la propuesta. Si no puede, propone a la persona siguiente."""
        with self.cerrojo, self.conn:
            antes = self.hueco()
            cambio = self.conn.execute(
                "UPDATE personas SET situacion = ? WHERE id = ? AND situacion = 'propuesta'",
                ("acepta" if acepta else "no puede", persona_id),
            )
            if cambio.rowcount:
                situaciones = {p["id"]: p["situacion"] for p in antes["personas"]}
                self.antes_hueco.append((antes["propuesta"]["nombre"], situaciones, antes["alterna"]))
                self._cambiar_version(persona_id)
                if not acepta:
                    # Los botones cambian de sitio con cada persona.
                    self.proponer(alterna=not self.hueco()["alterna"])
            return bool(cambio.rowcount)

    # Cómo ha ido la visita

    def visitas(self) -> list[dict]:
        """Las visitas de los dos últimos días, por grupos: primero lo que no puede esperar y al final lo terminado."""
        with self.cerrojo:
            filas = [dict(f) for f in self.conn.execute("SELECT * FROM visitas ORDER BY id")]
            corregibles = {n for n, antes in self.antes_visita.items() if antes}
            personas = {f["visita"]: f for f in self.conn.execute("SELECT visita, permiso, situacion FROM personas WHERE visita IS NOT NULL")}
        for fila in filas:
            persona = personas.get(fila["id"])
            fila["situacion_hueco"] = persona["situacion"] if persona else None
            if persona:
                fila["permiso"] = persona["permiso"]
            fila["corregible"] = fila["id"] in corregibles and fila["situacion_hueco"] in (None, "espera")
            fila["por_llamar"] = fila["respuesta"] in ("regular", "mal") and not fila["llamada"]
            if not fila["permiso"]:
                fila["grupo"] = "Sin permiso"
            elif fila["situacion"] == "respondida":
                # La invitación sale siempre y antes que nada, haya ido como haya ido.
                fila["grupo"] = "Falta la invitación"
            elif fila["por_llamar"]:
                fila["grupo"] = "Llamar hoy"
            else:
                fila["grupo"] = {"por preguntar": "Por preguntar", "no vino": "No vino", "preguntada": "Esperan respuesta", "avisada": "Esperan respuesta"}.get(fila["situacion"])
        orden = {grupo: n for n, grupo in enumerate(GRUPOS_VISITAS)}
        return sorted(filas, key=lambda f: (orden.get(f["grupo"], len(orden)), f["id"]))

    def visita(self, visita_id: int) -> dict | None:
        return next((f for f in self.visitas() if f["id"] == visita_id), None)

    def anotar_visita(self, accion: str, visita_id: int) -> bool:
        """Aplica un paso si toca. «invitar» no mira la respuesta: vale igual para todas las personas."""
        with self.cerrojo, self.conn:
            fila = self.visita(visita_id)
            if not fila:
                return False
            # Anotar una respuesta recibida o corregirla no requiere escribir a la persona.
            if not fila["permiso"] and accion != "corregir" and accion not in RESPUESTAS_FALTA:
                return False
            antes = (fila["situacion"], fila["respuesta"], fila["llamada"])
            if accion == "corregir":
                if not fila["corregible"]:
                    return False
                nuevo = self.antes_visita[visita_id].pop()
                if self.conn.execute("DELETE FROM personas WHERE visita = ?", (visita_id,)).rowcount:
                    self._cambiar_version()
            else:
                if accion == "preguntar" and fila["situacion"] == "por preguntar":
                    nuevo = ("preguntada", None, 0)
                elif accion == "avisar" and fila["situacion"] == "no vino":
                    nuevo = ("avisada", None, 0)
                elif accion in RESPUESTAS_FALTA and fila["situacion"] == "avisada":
                    nuevo = ("cerrada", accion, 0)
                    if accion == "otra cita":
                        # Se apunta la última en la lista de espera: no adelanta a nadie.
                        self.conn.execute(
                            "INSERT INTO personas (nombre, apuntada, permiso, version, tratamiento, centro, franja, visita) VALUES (?, ?, ?, ?, ?, '', '', ?)",
                            (fila["nombre"], self.hoy().isoformat(), fila["permiso"], secrets.token_hex(4), fila["tratamiento"], visita_id),
                        )
                        self._cambiar_version()
                elif accion in RESPUESTAS and fila["situacion"] == "preguntada":
                    nuevo = ("respondida", accion, 0)
                elif accion == "invitar" and fila["situacion"] == "respondida":
                    nuevo = ("invitada", fila["respuesta"], 0)
                elif accion == "llamada" and fila["grupo"] == "Llamar hoy":
                    nuevo = ("invitada", fila["respuesta"], 1)
                else:
                    return False
                self.antes_visita.setdefault(visita_id, []).append(antes)
            # Al deshacer se conserva el permiso actual de Huecos, fuera del historial de respuestas.
            self.conn.execute(
                "UPDATE visitas SET situacion = ?, respuesta = ?, llamada = ?, permiso = ?, version = ? WHERE id = ?",
                (*nuevo, fila["permiso"], secrets.token_hex(4), visita_id),
            )
            self.sin_cambios = False
            return True

    def pulsar_visita(self, accion: str, visita_id: int, version: str) -> bool:
        """Aplica un clic de la pantalla. El segundo golpe de un doble clic y las páginas antiguas no guardan nada."""
        clic = (accion, visita_id, version)
        with self.cerrojo:
            if self.reloj() - self.visita_en < SEGUNDOS_DOBLE_CLIC:
                return clic == self.clic_visita
            fila = self.visita(visita_id)
            if not fila or fila["version"] != version or not self.anotar_visita(accion, visita_id):
                return False
            self.clic_visita, self.visita_en = clic, self.reloj()
            return True
