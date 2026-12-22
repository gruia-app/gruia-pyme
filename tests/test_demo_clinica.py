"""Pruebas de la demostración para clínicas: reglas, textos y recorridos por HTTP."""

from __future__ import annotations

from datetime import date, timedelta
import http.client
import re
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from demo_clinica.estado import TEXTO_AVISO, Demo, siguiente_laborable
from demo_clinica.pantallas import pantalla_hueco, pantalla_presupuestos, texto_aviso
from demo_clinica.servidor import DIRECCION, crear_servidor

HOY = date(2026, 3, 6)  # Viernes: el siguiente laborable es el lunes 9.


class Reloj:
    """Reloj de prueba: cada consulta avanza los segundos indicados."""

    def __init__(self, paso: float):
        self.ahora, self.paso = 0.0, paso

    def __call__(self) -> float:
        self.ahora += self.paso
        return self.ahora


def nueva_demo() -> Demo:
    return Demo(hoy=lambda: HOY, reloj=Reloj(5))


def quitar_permisos(demo: Demo) -> None:
    for persona in demo.hueco()["personas"]:
        demo.guardar_permiso(persona["id"], False)


class PresupuestosTests(unittest.TestCase):
    def test_ordena_por_dias_sin_llamar(self) -> None:
        dias = [f["dias"] for f in nueva_demo().presupuestos()]
        self.assertEqual(dias, sorted(dias, reverse=True))
        self.assertEqual(dias[0], 23)

    def test_anotar_una_llamada_la_manda_al_final(self) -> None:
        demo = nueva_demo()
        primero = demo.presupuestos()[0]["id"]
        demo.anotar_llamada(primero, "sin respuesta")
        ultimo = demo.presupuestos()[-1]
        self.assertEqual((ultimo["id"], ultimo["dias"], ultimo["estado"]), (primero, 0, "sin respuesta"))
        self.assertEqual(ultimo["proxima"], "2026-03-09")

    def test_una_respuesta_final_borra_la_proxima_llamada(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(2, "pide cita", "2026-03-20")
        fila = next(f for f in demo.presupuestos() if f["id"] == 2)
        self.assertIsNone(fila["proxima"])
        abiertos, cerrados = pantalla_presupuestos(demo).split("Ya han respondido")
        self.assertNotIn("Paciente ejemplo 2<", abiertos)
        self.assertIn("Paciente ejemplo 2<", cerrados)

    def test_rechaza_resultados_y_fechas_que_no_valen(self) -> None:
        demo = nueva_demo()
        antes = demo.presupuestos()
        ayer = (HOY - timedelta(days=1)).isoformat()
        for datos in ((1, "inventado"), (1, "volver a llamar", ayer), (1, "volver a llamar", "mañana"), (99, "pide cita")):
            with self.subTest(datos=datos), self.assertRaises(ValueError):
                demo.anotar_llamada(*datos)
        self.assertEqual(demo.presupuestos(), antes)


class HuecoTests(unittest.TestCase):
    def test_propone_al_primero_con_permiso_y_avanza(self) -> None:
        demo = nueva_demo()
        personas = demo.hueco()["personas"]
        self.assertFalse(personas[0]["permiso"])
        demo.proponer()
        self.assertEqual(demo.hueco()["propuesta"]["id"], personas[1]["id"])
        demo.responder(personas[1]["id"], acepta=False)
        self.assertEqual(demo.hueco()["propuesta"]["id"], personas[2]["id"])

    def test_sin_permiso_no_hay_propuesta(self) -> None:
        demo = nueva_demo()
        quitar_permisos(demo)
        self.assertFalse(demo.proponer())
        self.assertIsNone(demo.hueco()["propuesta"])
        pagina = pantalla_hueco(demo)
        self.assertIn("No queda nadie con permiso", pagina)
        self.assertNotIn("Proponer al siguiente", pagina)

    def test_un_hueco_cubierto_no_se_vuelve_a_ofrecer(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        elegida = demo.hueco()["propuesta"]["id"]
        demo.responder(elegida, acepta=True)
        antes = demo.hueco()
        demo.proponer()
        for persona in antes["personas"]:
            self.assertFalse(demo.guardar_permiso(persona["id"], True))
        demo.responder(elegida, acepta=False)
        self.assertEqual(demo.hueco(), antes)
        botones = re.findall(r'<button[^>]*name="accion"[^>]*>', pantalla_hueco(demo))
        self.assertTrue(all(" disabled" in b for b in botones), botones)

    def test_el_segundo_clic_sobre_la_pagina_nueva_no_cuenta(self) -> None:
        reloj = Reloj(0)
        demo = Demo(hoy=lambda: HOY, reloj=reloj)
        reloj.ahora += 1
        self.assertTrue(demo.pulsar("proponer", 0, demo.version))
        for elegida, siguiente in ((2, 3), (3, 5)):
            reloj.ahora += 0.9
            for accion, persona in (("acepta", elegida), ("no-puede", elegida), ("dar-permiso", 4)):
                self.assertFalse(demo.pulsar(accion, persona, demo.version))
            self.assertFalse(demo.hueco()["personas"][3]["permiso"])
            self.assertEqual(demo.hueco()["propuesta"]["id"], elegida)
            reloj.ahora += 0.1
            self.assertTrue(demo.pulsar("no-puede", elegida, demo.version))
            self.assertEqual(demo.hueco()["propuesta"]["id"], siguiente)

    def test_la_respuesta_no_ocupa_el_sitio_de_proponer(self) -> None:
        demo = nueva_demo()
        libre = pantalla_hueco(demo)
        self.assertLess(libre.index("Proponer al siguiente"), libre.index("<blockquote>"))
        demo.proponer()
        propuesto = pantalla_hueco(demo)
        self.assertLess(propuesto.index("<blockquote>"), propuesto.index('value="acepta"'))

    def test_una_pestana_antigua_no_cambia_nada(self) -> None:
        demo = nueva_demo()
        antigua = demo.version
        self.assertTrue(demo.pulsar("quitar-permiso", 3, antigua))
        self.assertTrue(demo.pulsar("proponer", 0, demo.version))
        propuesta = demo.version
        antes = demo.hueco()
        for accion in ("proponer", "acepta", "no-puede"):
            self.assertFalse(demo.pulsar(accion, 2, antigua))
        self.assertEqual(demo.hueco(), antes)
        demo.pulsar("no-puede", 2, demo.version)
        self.assertEqual(demo.hueco()["propuesta"]["id"], 5)
        demo.reiniciar()
        inicio = demo.hueco()
        self.assertFalse(demo.pulsar("no-puede", 2, propuesta))
        self.assertEqual(demo.hueco(), inicio)

    def test_un_permiso_solo_cambia_a_esa_persona(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        antes = {p["id"]: p["permiso"] for p in demo.hueco()["personas"]}
        self.assertTrue(demo.pulsar("dar-permiso", 4, "otra"))
        self.assertFalse(demo.pulsar("quitar-permiso", 2, demo.version))
        hueco = demo.hueco()
        self.assertEqual({p["id"]: p["permiso"] for p in hueco["personas"]}, {**antes, 4: 1})
        self.assertEqual(hueco["propuesta"]["id"], 2)

    def test_si_nadie_puede_el_hueco_sigue_libre(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        while demo.hueco()["propuesta"]:
            demo.responder(demo.hueco()["propuesta"]["id"], acepta=False)
        self.assertIsNone(demo.hueco()["aceptada"])
        self.assertIn("Marca una casilla", pantalla_hueco(demo))

    def test_si_todas_dicen_que_no_no_pide_marcar_casillas(self) -> None:
        demo = nueva_demo()
        for persona in demo.hueco()["personas"]:
            demo.guardar_permiso(persona["id"], True)
        demo.proponer()
        while demo.hueco()["propuesta"]:
            demo.responder(demo.hueco()["propuesta"]["id"], acepta=False)
        pagina = pantalla_hueco(demo)
        self.assertIn("Todas las personas han respondido que no.", pagina)
        self.assertNotIn("Marca una casilla", pagina)
        self.assertNotIn("Proponer al siguiente", pagina)

    def test_texto_unico_del_aviso(self) -> None:
        self.assertEqual(TEXTO_AVISO, "Hay una hora libre el {fecha} a las {hora} en {clínica}. Responde si la quieres.")
        self.assertEqual(
            texto_aviso(nueva_demo().hueco()),
            "Hay una hora libre el lunes 9 de marzo a las 11:30 en Clínica de ejemplo. Responde si la quieres.",
        )

    def test_el_hueco_no_cae_en_fin_de_semana(self) -> None:
        for n in range(14):
            self.assertLess(siguiente_laborable(HOY + timedelta(days=n)).weekday(), 5)


class TextoSeguroTests(unittest.TestCase):
    def test_escapa_los_textos(self) -> None:
        demo = nueva_demo()
        malo = '<script>alert("x")</script>'
        for sql in ("UPDATE presupuestos SET nombre = ?", "UPDATE personas SET nombre = ?", "UPDATE hueco SET clinica = ?"):
            demo.conn.execute(sql, (malo,))
        demo.proponer()
        for pagina in (pantalla_presupuestos(demo, abierta=1, mensaje=malo), pantalla_hueco(demo, mensaje=malo)):
            self.assertNotIn("<script", pagina)
            self.assertIn("&lt;script&gt;alert(&quot;x&quot;)", pagina)


class RecorridoHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.servidor = crear_servidor(0, nueva_demo())
        self.base = f"http://{DIRECCION}:{self.servidor.server_address[1]}"
        self.vistas: list[str] = []
        hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        hilo.start()
        self.addCleanup(hilo.join, 5)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, ruta: str, campos: list[tuple[str, object]] | None = None) -> str:
        datos = None if campos is None else urllib.parse.urlencode(campos).encode()
        with urllib.request.urlopen(self.base + ruta, data=datos, timeout=5) as respuesta:
            self.assertIn("default-src 'none'", respuesta.headers["Content-Security-Policy"])
            pagina = respuesta.read().decode("utf-8")
        self.vistas.append(pagina)
        return pagina

    def revisar_vistas(self) -> None:
        """Ninguna pantalla enseña contactos, enlaces externos, oferta comercial o tratamientos."""
        for pagina in self.vistas:
            self.assertIn("Datos inventados", pagina)
            self.assertNotRegex(pagina, r"(?i)wa\.me|whatsapp|mailto:|tel:|https?://|@|1 EUR|limpieza|ortodoncia|implante")
            self.assertNotRegex(pagina, r"(?:\d[ .-]?){9}")

    def test_solo_escucha_en_este_ordenador(self) -> None:
        self.assertEqual(self.servidor.server_address[0], "127.0.0.1")

    def test_recorrido_de_presupuestos(self) -> None:
        pagina = self.pedir("/")
        self.assertIn("Comprueba con quién hablas antes de hablar del presupuesto", pagina)
        self.assertIn("No dejes el tratamiento en el buzón de voz", pagina)
        self.assertIn("Quedan 6 presupuestos", pagina)
        self.assertIn("¿Cómo ha ido la llamada con Paciente ejemplo 1?", self.pedir("/presupuestos?anotar=1"))
        self.assertIn("No se ha guardado", self.pedir("/presupuestos/anotar", [("id", 1), ("resultado", "otro")]))
        pagina = self.pedir("/presupuestos/anotar", [("id", 1), ("resultado", "pide cita")])
        self.assertIn("Llamada guardada", pagina)
        self.assertIn("Quedan 5 presupuestos", pagina)
        self.assertIn("Quedan 6 presupuestos", self.pedir("/reiniciar", [("volver", "/presupuestos")]))
        self.revisar_vistas()

    def pulsar(self, pagina: str, boton: str) -> str:
        """Envía el formulario del botón con los campos que tiene en la página."""
        formulario = next(f for f in re.findall(r"<form.*?</form>", pagina, re.S) if f">{boton}<" in f)
        campos = re.findall(r'<input type="hidden" name="(\w+)" value="(\w+)">', formulario)
        accion = re.search(rf'value="([\w-]+)"[^>]*>{boton}<', formulario).group(1)
        return self.pedir("/hueco", campos + [("accion", accion)])

    def test_recorrido_del_hueco(self) -> None:
        inicio = self.pedir("/hueco")
        self.assertIn("Hueco libre", inicio)
        self.assertEqual(inicio.count('aria-checked="true"'), 3)
        pagina = self.pulsar(inicio, "Proponer al siguiente")
        self.assertIn("Propuesto a Paciente ejemplo 10<", pagina)
        antigua = self.pulsar(inicio, "Proponer al siguiente")
        self.assertIn("Ese clic no cuenta", antigua)
        self.assertIn("Propuesto a Paciente ejemplo 10<", antigua)
        pagina = self.pulsar(pagina, "No puede")
        self.assertIn("Propuesto a Paciente ejemplo 11<", pagina)
        pagina = self.pedir("/hueco", [("accion", "dar-permiso"), ("persona", 4)])
        self.assertEqual(pagina.count('aria-checked="true"'), 4)
        self.assertIn("Propuesto a Paciente ejemplo 11<", pagina)
        pagina = self.pulsar(pagina, "Acepta")
        self.assertIn("Hueco cubierto", pagina)
        self.assertNotIn("Hay una hora libre", pagina)
        self.assertIn("Hueco cubierto", self.pulsar(inicio, "Proponer al siguiente"))
        self.revisar_vistas()

    def test_rechaza_otro_servidor_y_otro_origen(self) -> None:
        puerto = self.servidor.server_address[1]
        propio = f"127.0.0.1:{puerto}"
        casos = (
            ("evil.example", None, 403),
            (propio, "http://evil.example", 403),
            (propio, "null", 403),
            (propio, "http://127.0.0.1:1", 403),
            (propio, f"http://{propio}", 303),
            (f"localhost:{puerto}", f"http://localhost:{puerto}", 303),
        )
        for nombre, origen, esperado in casos:
            with self.subTest(nombre=nombre, origen=origen):
                conexion = http.client.HTTPConnection(DIRECCION, puerto, timeout=5)
                cabeceras = {"Host": nombre, **({"Origin": origen} if origen else {})}
                conexion.request("POST", "/reiniciar", "volver=/hueco", cabeceras)
                respuesta = conexion.getresponse()
                respuesta.read()
                conexion.close()
                self.assertEqual(respuesta.status, esperado)

    def test_no_hay_mas_rutas(self) -> None:
        for ruta, datos in (("/api/outbox", None), ("/items/create", b"")):
            with self.subTest(ruta=ruta), self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(self.base + ruta, data=datos, timeout=5)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()


if __name__ == "__main__":
    unittest.main()
