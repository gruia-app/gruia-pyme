"""Datos inventados y reglas de las dos pantallas. Todo vive en memoria y se pierde al cerrar."""

from __future__ import annotations

from datetime import date, timedelta
import secrets
import sqlite3
import threading
import time
from typing import Callable

CLINICA = "Clínica de ejemplo"
TEXTO_AVISO = "Hay una hora libre el {fecha} a las {hora} en {clínica}. Responde si la quieres."

ESTADOS_ABIERTOS = ("por llamar", "sin respuesta", "volver a llamar")
ESTADOS_CERRADOS = ("pide cita", "no le interesa")
RESULTADOS = ("sin respuesta", "volver a llamar", "pide cita", "no le interesa")
# En la pantalla del hueco, un clic que llega antes de este tiempo es el segundo golpe de un doble clic.
SEGUNDOS_DOBLE_CLIC = 1.0

ESQUEMA = """
DROP TABLE IF EXISTS presupuestos;
DROP TABLE IF EXISTS personas;
DROP TABLE IF EXISTS hueco;
CREATE TABLE presupuestos (id INTEGER PRIMARY KEY, nombre TEXT, entregado TEXT, ultimo TEXT, proxima TEXT, importe INTEGER, estado TEXT);
CREATE TABLE personas (id INTEGER PRIMARY KEY, nombre TEXT, apuntada TEXT, permiso INTEGER, situacion TEXT DEFAULT 'espera');
CREATE TABLE hueco (fecha TEXT, hora TEXT, clinica TEXT);
"""

# Días respecto a hoy: entrega, último intento y próxima llamada. Después, importe y estado.
PRESUPUESTOS = (
    (-23, None, None, 1840, "por llamar"),
    (-19, -5, 0, 620, "sin respuesta"),
    (-16, None, None, 2950, "por llamar"),
    (-12, -8, -1, 1175, "volver a llamar"),
    (-9, None, None, 480, "por llamar"),
    (-6, -2, 6, 3260, "volver a llamar"),
    (-20, -4, None, 890, "pide cita"),
    (-14, -7, None, 2100, "no le interesa"),
)
# Días que lleva cada persona en la lista de espera y si ha dado permiso para avisarle.
PERSONAS = ((-31, 0), (-26, 1), (-18, 1), (-11, 0), (-7, 1))


def siguiente_laborable(dia: date) -> date:
    """Devuelve el siguiente día de lunes a viernes. No conoce los festivos."""
    dia += timedelta(days=1)
    while dia.weekday() > 4:
        dia += timedelta(days=1)
    return dia


class Demo:
    """Estado compartido de la demostración, con un cerrojo porque el servidor usa hilos."""

    def __init__(self, hoy: Callable[[], date] = date.today, reloj: Callable[[], float] = time.monotonic):
        self.hoy = hoy
        self.reloj = reloj
        self.cerrojo = threading.RLock()
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.reiniciar()

    def reiniciar(self) -> None:
        """Vuelve a los datos inventados del principio."""
        hoy = self.hoy()

        def fecha(dias: int | None) -> str | None:
            return None if dias is None else (hoy + timedelta(days=dias)).isoformat()

        with self.cerrojo, self.conn:
            self.conn.executescript(ESQUEMA)
            self.conn.executemany(
                "INSERT INTO presupuestos (nombre, entregado, ultimo, proxima, importe, estado) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (f"Paciente ejemplo {n}", fecha(entrega), fecha(ultimo), fecha(proxima), importe, estado)
                    for n, (entrega, ultimo, proxima, importe, estado) in enumerate(PRESUPUESTOS, 1)
                ],
            )
            self.conn.executemany(
                "INSERT INTO personas (nombre, apuntada, permiso) VALUES (?, ?, ?)",
                [
                    (f"Paciente ejemplo {n}", fecha(dias), permiso)
                    for n, (dias, permiso) in enumerate(PERSONAS, len(PRESUPUESTOS) + 1)
                ],
            )
            self.conn.execute("INSERT INTO hueco VALUES (?, ?, ?)", (siguiente_laborable(hoy).isoformat(), "11:30", CLINICA))
            self._cambiar_version()

    def _cambiar_version(self) -> None:
        """Marca que el hueco o su lista han cambiado. Así se reconocen una pestaña antigua y un doble clic."""
        self.version = secrets.token_hex(4)
        self.cambio_en = self.reloj()

    # Presupuestos por llamar

    def presupuestos(self) -> list[dict]:
        """Lista ordenada: primero quien lleva más días sin una llamada."""
        with self.cerrojo:
            filas = [dict(f) for f in self.conn.execute("SELECT * FROM presupuestos ORDER BY id")]
        for fila in filas:
            fila["dias"] = (self.hoy() - date.fromisoformat(fila["ultimo"] or fila["entregado"])).days
        return sorted(filas, key=lambda f: -f["dias"])

    def anotar_llamada(self, presupuesto_id: int, resultado: str, proxima: str = "") -> None:
        """Guarda la llamada de hoy. Lanza ValueError si el resultado o la fecha no valen."""
        if resultado not in RESULTADOS:
            raise ValueError("resultado")
        dia = None
        if resultado in ESTADOS_ABIERTOS:
            dia = date.fromisoformat(proxima) if proxima else siguiente_laborable(self.hoy())
            if dia < self.hoy():
                raise ValueError("fecha")
        with self.cerrojo, self.conn:
            cambio = self.conn.execute(
                "UPDATE presupuestos SET estado = ?, ultimo = ?, proxima = ? WHERE id = ?",
                (resultado, self.hoy().isoformat(), dia and dia.isoformat(), presupuesto_id),
            )
        if not cambio.rowcount:
            raise ValueError("presupuesto")

    # Hueco y lista de espera

    def hueco(self) -> dict:
        """Devuelve el hueco, la lista por orden de llegada y la persona elegida, si la hay."""
        with self.cerrojo:
            datos = dict(self.conn.execute("SELECT * FROM hueco").fetchone(), version=self.version)
            personas = [dict(f) for f in self.conn.execute("SELECT * FROM personas ORDER BY apuntada, id")]
        datos["personas"] = personas
        datos["propuesta"] = next((p for p in personas if p["situacion"] == "propuesta"), None)
        datos["aceptada"] = next((p for p in personas if p["situacion"] == "acepta"), None)
        datos["en_espera"] = any(p["situacion"] == "espera" for p in personas)
        datos["quedan"] = any(p["situacion"] == "espera" and p["permiso"] for p in personas)
        return datos

    def pulsar(self, accion: str, persona_id: int, version: str) -> bool:
        """Aplica un clic de la pantalla del hueco. Devuelve False si no cuenta y no guarda nada."""
        with self.cerrojo:
            if self.reloj() - self.cambio_en < SEGUNDOS_DOBLE_CLIC:
                return False
            if accion in ("dar-permiso", "quitar-permiso"):
                # Solo toca a esa persona y dice el valor final: vale también desde una pestaña antigua.
                return self.guardar_permiso(persona_id, accion == "dar-permiso")
            if version != self.version:
                return False
            if accion == "proponer":
                return self.proponer()
            return accion in ("acepta", "no-puede") and self.responder(persona_id, accion == "acepta")

    def guardar_permiso(self, persona_id: int, permiso: bool) -> bool:
        """Guarda el permiso de una persona que sigue en espera, mientras el hueco no esté cubierto."""
        with self.cerrojo, self.conn:
            if self.hueco()["aceptada"]:
                return False
            cambio = self.conn.execute(
                "UPDATE personas SET permiso = ? WHERE id = ? AND situacion = 'espera'", (int(permiso), persona_id)
            )
            if cambio.rowcount:
                self._cambiar_version()
            return bool(cambio.rowcount)

    def proponer(self) -> bool:
        """Elige a la primera persona en espera con permiso, si nadie tiene ya el hueco."""
        with self.cerrojo, self.conn:
            actual = self.hueco()
            if actual["propuesta"] or actual["aceptada"]:
                return False
            cambio = self.conn.execute(
                "UPDATE personas SET situacion = 'propuesta' WHERE id = "
                "(SELECT id FROM personas WHERE situacion = 'espera' AND permiso = 1 ORDER BY apuntada, id LIMIT 1)"
            )
            if cambio.rowcount:
                self._cambiar_version()
            return bool(cambio.rowcount)

    def responder(self, persona_id: int, acepta: bool) -> bool:
        """Anota la respuesta de quien tiene la propuesta. Si no puede, propone a la persona siguiente."""
        with self.cerrojo:
            with self.conn:
                cambio = self.conn.execute(
                    "UPDATE personas SET situacion = ? WHERE id = ? AND situacion = 'propuesta'",
                    ("acepta" if acepta else "no puede", persona_id),
                )
            if cambio.rowcount:
                self._cambiar_version()
                if not acepta:
                    self.proponer()
            return bool(cambio.rowcount)
