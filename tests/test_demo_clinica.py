"""Pruebas de la demostración para clínicas: fechas, reglas, textos y recorridos por HTTP."""

from __future__ import annotations

import contextlib
from datetime import date, timedelta
import html
import http.client
import io
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request

from demo_clinica.__main__ import main
from demo_clinica.estado import (
    PRESUPUESTOS, RESPUESTAS, SEGUNDOS_OTRA_LLAMADA, TEXTO_AVISO, TEXTO_INVITACION, VISITAS, Demo, es_laborable, mover_laborables, siguiente_laborable, viernes_santo,
)
from demo_clinica.pantallas import pantalla_hueco, pantalla_presupuestos, pantalla_resenas, texto_aviso, texto_falta, texto_invitacion, texto_pregunta
from demo_clinica.servidor import DIRECCION, IMAGENES_PERSONAJES, PERSONAJES, Servidor, Visitantes, crear_manejador, crear_servidor, rutas_estaticas

HOY = date(2026, 12, 22)  # Martes. El 25 es festivo: los laborables siguientes son 23, 24, 28 y 29.
ANDRES, CARMEN, MARTA, JAVIER, LUCIA, NURIA, ELENA, SERGIO = range(1, 9)
ROSA, PABLO, INES, TOMAS, CLARA = range(1, 6)
ALBA, LUIS, EVA, JULIA, PAULA, NOA, VICTOR = range(1, 8)
OTROS_DIAS = (
    date(2026, 12, 18),  # viernes
    date(2026, 12, 19),  # sábado
    date(2026, 12, 20),  # domingo
    date(2026, 12, 21),  # lunes
    date(2026, 12, 24),
    date(2026, 12, 25),
    date(2026, 12, 31),
    date(2027, 1, 1),
    date(2027, 3, 25),  # víspera de Viernes Santo
    date(2027, 3, 26),
    date(2027, 8, 13),
    date(2028, 2, 29),
)


class Reloj:
    """Reloj de prueba: cada consulta avanza los segundos indicados."""

    def __init__(self, paso: float):
        self.ahora, self.paso = 0.0, paso

    def __call__(self) -> float:
        self.ahora += self.paso
        return self.ahora


def nueva_demo(hoy: date = HOY, paso: float = 5) -> Demo:
    demo = Demo(hoy=lambda: hoy, reloj=Reloj(paso))
    demo.cancelar()
    demo.sin_cambios = True
    unittest.addModuleCleanup(demo.cerrar)
    return demo


def demo_parada() -> tuple[Demo, Reloj]:
    """Demo con el reloj quieto, ya fuera del margen del doble clic."""
    demo = nueva_demo(paso=0)
    demo.reloj.ahora += 2
    return demo, demo.reloj


def texto(pagina: str) -> str:
    """Lo que se lee: sin etiquetas y con los espacios normales."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", pagina)).split())


def titular(pagina: str) -> str:
    return texto(re.search(r"<h1>.*?</h1>", pagina, re.S).group())


def lista(pagina: str) -> list[int]:
    """Las personas de la lista de la derecha, en su orden."""
    return [int(n) for n in re.findall(r'<li><a href="/presupuestos\?ver=(\d+)"', pagina)]


def permiso(demo: Demo, persona: int, dar: bool = True) -> bool:
    version = next(p["version"] for p in demo.hueco()["personas"] if p["id"] == persona)
    return demo.pulsar("dar-permiso" if dar else "quitar-permiso", persona, version)


def permisos(demo: Demo) -> dict[int, int]:
    return {p["id"]: p["permiso"] for p in demo.hueco()["personas"]}


def poner_permisos(demo: Demo, valor: bool) -> None:
    for persona in demo.hueco()["personas"]:
        demo.guardar_permiso(persona["id"], valor)


def rechazar_todo(demo: Demo) -> None:
    demo.proponer()
    while demo.hueco()["propuesta"]:
        demo.responder(demo.hueco()["propuesta"]["id"], acepta=False)


class FechasTests(unittest.TestCase):
    def test_viernes_santo(self) -> None:
        esperados = {2024: (3, 29), 2025: (4, 18), 2026: (4, 3), 2027: (3, 26), 2028: (4, 14), 2030: (4, 19), 2038: (4, 23)}
        for anio, (mes, dia) in esperados.items():
            self.assertEqual(viernes_santo(anio), date(anio, mes, dia))

    def test_festivos_nacionales(self) -> None:
        for mes, dia in ((1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25)):
            for anio in range(2026, 2033):
                self.assertFalse(es_laborable(date(anio, mes, dia)))
        self.assertTrue(es_laborable(date(2026, 12, 24)))

    def test_siguiente_laborable(self) -> None:
        for hoy, siguiente in (
            (date(2026, 12, 18), date(2026, 12, 21)),
            (date(2026, 12, 19), date(2026, 12, 21)),
            (date(2026, 12, 24), date(2026, 12, 28)),
            (date(2026, 12, 31), date(2027, 1, 4)),
            (date(2027, 1, 5), date(2027, 1, 7)),
            (date(2027, 3, 25), date(2027, 3, 29)),
        ):
            self.assertEqual(siguiente_laborable(hoy), siguiente)
        self.assertEqual(mover_laborables(date(2026, 12, 19), 0), date(2026, 12, 21))
        self.assertEqual(mover_laborables(date(2026, 12, 19), -1), date(2026, 12, 18))

    def test_los_datos_son_coherentes_cualquier_dia(self) -> None:
        for n in range(0, 800):
            hoy = date(2026, 9, 1) + timedelta(days=n)
            demo = nueva_demo(hoy)
            for fila in demo.presupuestos():
                entregado = date.fromisoformat(fila["entregado"])
                self.assertTrue(es_laborable(entregado) and entregado < hoy, (hoy, fila))
                for llamada in fila["llamadas"]:
                    fecha = date.fromisoformat(llamada["fecha"])
                    self.assertTrue(es_laborable(fecha) and entregado < fecha < hoy, (hoy, fila))
                if fila["proxima"]:
                    self.assertTrue(es_laborable(date.fromisoformat(fila["proxima"])), (hoy, fila))
            hueco = demo.hueco()
            self.assertTrue(es_laborable(date.fromisoformat(hueco["fecha"])) and hueco["fecha"] > hoy.isoformat())
            for persona in hueco["personas"]:
                self.assertTrue(es_laborable(date.fromisoformat(persona["apuntada"])) and persona["apuntada"] < hoy.isoformat())
            self.assertEqual([p["id"] for p in hueco["personas"]], [ROSA, PABLO, INES, TOMAS, CLARA])
            demo.cerrar()

    def test_ayer_hoy_y_manana_solo_cuando_lo_son(self) -> None:
        for hoy in (HOY, *OTROS_DIAS):
            with self.subTest(hoy=hoy):
                demo = nueva_demo(hoy)
                es_manana = siguiente_laborable(hoy) - hoy == timedelta(days=1)
                presupuestos, hueco = texto(pantalla_presupuestos(demo)), texto(pantalla_hueco(demo))
                self.assertEqual("Otra vez mañana" in presupuestos, es_manana)
                self.assertEqual("Mañana, " in hueco, es_manana)
                self.assertEqual("Atrasada desde ayer" in presupuestos, es_laborable(hoy - timedelta(days=1)))
                demo.proponer()
                demo.responder(PABLO, acepta=True)
                self.assertEqual("viene mañana a las 11:30" in titular(pantalla_hueco(demo)), es_manana)

    def test_textos_en_un_puente(self) -> None:
        demo = nueva_demo(date(2026, 12, 24))
        self.assertIn("Otra vez el lunes 28", texto(pantalla_presupuestos(demo)))
        self.assertIn(" Lunes 28 de diciembre ", texto(pantalla_hueco(demo)))
        demo.proponer()
        demo.responder(PABLO, acepta=True)
        self.assertEqual(titular(pantalla_hueco(demo)), "Pablo S. viene el lunes 28 a las 11:30")
        lunes = pantalla_presupuestos(nueva_demo(date(2026, 12, 21)))
        self.assertIn("Atrasada desde el viernes 18", texto(lunes))

    def test_dias_para_elegir(self) -> None:
        self.assertEqual([d.day for d in nueva_demo().dias_para_elegir()], [23, 24, 28, 29])
        self.assertIn("¿Qué día de diciembre le llamas?", pantalla_presupuestos(nueva_demo(), anotar=ANDRES))
        fin = nueva_demo(date(2026, 12, 29))
        self.assertEqual([d.day for d in fin.dias_para_elegir()], [30, 31, 4, 5])
        self.assertIn("¿Qué día de diciembre o de enero le llamas?", pantalla_presupuestos(fin, anotar=ANDRES))

    def test_dice_el_mes_si_el_numero_del_dia_no_basta(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(ANDRES, "volver a llamar", "2027-02-03")
        self.assertIn("Llamas a Andrés V. el miércoles 3 de febrero.", pantalla_presupuestos(demo, mensaje="guardada", de=ANDRES))
        self.assertIn("Le llamas el 3 feb", texto(pantalla_presupuestos(demo)))


class PresupuestosTests(unittest.TestCase):
    def test_orden_de_llamada(self) -> None:
        self.assertEqual([f["id"] for f in nueva_demo().presupuestos()], [ANDRES, CARMEN, MARTA, JAVIER, LUCIA, NURIA, ELENA, SERGIO])
        for hoy in OTROS_DIAS:
            filas = [f for f in nueva_demo(hoy).presupuestos() if not f["cerrado"]]
            grupos = [("Atrasada", "Hoy", "Sin fecha", "Más adelante").index(f["grupo"]) for f in filas]
            self.assertEqual(grupos, sorted(grupos))
            self.assertEqual(filas[0]["id"], ANDRES)
            sin_fecha = [f["dias"] for f in filas if f["grupo"] == "Sin fecha"]
            self.assertEqual(sin_fecha, sorted(sin_fecha, reverse=True))

    def test_mas_adelante_va_por_fecha(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(MARTA, "volver a llamar", "2026-12-29")
        demo.anotar_llamada(CARMEN, "sin respuesta")
        demo.anotar_llamada(ANDRES, "volver a llamar", "2026-12-28")
        filas = [f["id"] for f in demo.presupuestos() if f["grupo"] == "Más adelante"]
        self.assertEqual(filas, [CARMEN, NURIA, ANDRES, MARTA])

    def test_la_hoja_del_dia_22(self) -> None:
        pagina = pantalla_presupuestos(nueva_demo())
        self.assertEqual(titular(pagina), "Llama a Andrés V.")
        leido = texto(pagina)
        for trozo in (
            "Quedan 6 por llamar, 10.325 € en total.",
            "1.175 € Atrasada desde ayer 8 días sin llamar",
            "10 dic Se entregó el presupuesto 14 dic Pidió que le llamaras otro día 21 dic Tocaba llamar y no se llamó",
            "Carmen T. Sin respuesta el 17 dic 620 €",
            "Marta R. Aún sin llamar, 25 días 1.840 €",
            "Nuria B. Le llamas el lunes 28 3.260 €",
            "Elena C. Pide cita 890 €",
        ):
            self.assertIn(trozo, leido)
        self.assertEqual(lista(pagina), [CARMEN, MARTA, JAVIER, LUCIA, NURIA])

    def test_ver_abre_a_esa_persona_y_conserva_las_demas(self) -> None:
        pagina = pantalla_presupuestos(nueva_demo(), ver=JAVIER)
        self.assertEqual(titular(pagina), "Llama a Javier M.")
        self.assertIn("4 dic Se entregó el presupuesto Hoy Nadie le ha llamado todavía", texto(pagina))
        self.assertEqual(lista(pagina), [ANDRES, CARMEN, MARTA, LUCIA, NURIA])
        self.assertEqual(titular(pantalla_presupuestos(nueva_demo(), ver=99)), "Llama a Andrés V.")

    def test_el_historial_guarda_cada_llamada(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(CARMEN, "volver a llamar", "2026-12-29")
        llamadas = [(ll["fecha"], ll["resultado"], ll["proxima"]) for ll in demo.presupuesto(CARMEN)["llamadas"]]
        self.assertEqual(llamadas, [("2026-12-17", "sin respuesta", "2026-12-22"), ("2026-12-22", "volver a llamar", "2026-12-29")])
        self.assertIn(
            "17 dic Llamaste y no hubo respuesta 22 dic Pidió que le llamaras otro día 29 dic Toca llamar",
            texto(pantalla_presupuestos(demo, ver=CARMEN)),
        )

    def test_corregir_hoy_sustituye_la_llamada(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(ANDRES, "pide cita")
        self.assertTrue(demo.presupuesto(ANDRES)["cerrado"])
        self.assertIn("Quedan 5 por llamar, 9.150 €", texto(pantalla_presupuestos(demo)))
        pagina = pantalla_presupuestos(demo, corregir=ANDRES)
        self.assertEqual(titular(pagina), "Corrige lo de Andrés V.")
        self.assertIn("Pide cita Anotado hoy", texto(pagina))
        demo.anotar_llamada(ANDRES, "sin respuesta", corrige=True)
        fila = demo.presupuesto(ANDRES)
        self.assertEqual([ll["resultado"] for ll in fila["llamadas"]], ["volver a llamar", "sin respuesta"])
        self.assertEqual((fila["grupo"], fila["proxima"], fila["dias"]), ("Más adelante", "2026-12-23", 0))
        self.assertIn("Quedan 6 por llamar, 10.325 €", texto(pantalla_presupuestos(demo)))

    def test_corregir_abre_a_quien_ya_respondio(self) -> None:
        demo = nueva_demo()
        self.assertIn(f'href="/presupuestos?corregir={ELENA}">Corregir', pantalla_presupuestos(demo))
        leido = texto(pantalla_presupuestos(demo, corregir=ELENA))
        self.assertIn("Pide cita Anotado el 18 dic", leido)
        self.assertIn("890 € Pide cita Última llamada, el 18 dic", leido)
        self.assertNotIn("días sin llamar", leido.split("Los demás")[0])

    def test_corregir_una_respuesta_de_otro_dia_conserva_su_fecha(self) -> None:
        for resultado, dia, proxima in (("no le interesa", "", None), ("sin respuesta", "", "2026-12-23"), ("volver a llamar", "2026-12-28", "2026-12-28")):
            with self.subTest(resultado=resultado):
                demo = nueva_demo()
                demo.anotar_llamada(ELENA, resultado, dia)
                fila = demo.presupuesto(ELENA)
                self.assertEqual([(ll["fecha"], ll["resultado"]) for ll in fila["llamadas"]], [("2026-12-18", resultado)])
                self.assertEqual(fila["proxima"], proxima)
                self.assertIn("Guardado.", pantalla_presupuestos(demo, mensaje="guardada", de=ELENA))
                # Se puede volver a corregir, aunque haya vuelto a la lista.
                demo.anotar_llamada(ELENA, "pide cita", corrige=True)
                self.assertEqual([ll["resultado"] for ll in demo.presupuesto(ELENA)["llamadas"]], ["pide cita"])

    def test_otra_llamada_el_mismo_dia_se_anade(self) -> None:
        demo = nueva_demo()
        demo.anotar_llamada(ANDRES, "sin respuesta")
        self.assertEqual(titular(pantalla_presupuestos(demo, ver=ANDRES)), "Llama a Andrés V.")
        self.assertEqual(titular(pantalla_presupuestos(demo, corregir=ANDRES)), "Corrige lo de Andrés V.")
        demo.anotar_llamada(ANDRES, "pide cita")
        self.assertEqual([ll["resultado"] for ll in demo.presupuesto(ANDRES)["llamadas"]], ["volver a llamar", "sin respuesta", "pide cita"])

    def test_no_se_corrige_lo_que_no_se_ha_anotado(self) -> None:
        demo = nueva_demo()
        self.assertEqual(titular(pantalla_presupuestos(demo, corregir=CARMEN)), "Llama a Carmen T.")
        demo.anotar_llamada(CARMEN, "pide cita", corrige=True)
        self.assertEqual(len(demo.presupuesto(CARMEN)["llamadas"]), 2)

    def test_por_hoy_no_queda_nadie(self) -> None:
        demo = nueva_demo()
        for persona in (ANDRES, CARMEN, MARTA, JAVIER):
            demo.anotar_llamada(persona, "sin respuesta")
        self.assertEqual(titular(pantalla_presupuestos(demo)), "Llama a Lucía P.")
        demo.anotar_llamada(LUCIA, "pide cita")
        pagina = pantalla_presupuestos(demo, mensaje="guardada", de=LUCIA)
        self.assertEqual(titular(pagina), "Por hoy, has terminado")
        leido = texto(pagina)
        for trozo in (
            "La próxima es Andrés V., mañana. Quedan 5 por llamar, 9.845 € en total.",
            "5 Llamadas anotadas hoy Las demás tocan otro día 4 Sin respuesta 1 Pide cita",
            "Guardado. Lucía P. pide cita",
        ):
            self.assertIn(trozo, leido)
        self.assertNotIn('name="resultado"', pagina)
        self.assertEqual(lista(pagina), [ANDRES, CARMEN, MARTA, JAVIER, NURIA])
        # Quien quiera adelantar una llamada abre su hoja.
        self.assertEqual(titular(pantalla_presupuestos(demo, ver=ANDRES)), "Llama a Andrés V.")
        self.assertIn(f'href="/presupuestos?ver={ANDRES}&amp;mensaje=cancelado">Cancelar', pantalla_presupuestos(demo, anotar=ANDRES))

    def test_empezar_de_nuevo_solo_se_dice_si_nada_ha_cambiado(self) -> None:
        for cambiar in (lambda d: d.anotar_llamada(ANDRES, "pide cita"), lambda d: d.cancelar(), lambda d: permiso(d, ROSA)):
            demo = nueva_demo()
            demo.reiniciar()
            for pantalla in (pantalla_presupuestos, pantalla_hueco):
                self.assertIn("Todo está como al principio", pantalla(demo, mensaje="reinicio"))
            cambiar(demo)
            for pantalla in (pantalla_presupuestos, pantalla_hueco):
                self.assertNotIn("Empiezas de nuevo", pantalla(demo, mensaje="reinicio"))

    def test_confirmacion_de_cada_resultado(self) -> None:
        for resultado, dia, frase in (
            ("sin respuesta", "", "Guardado. Vuelves a llamar a Andrés V. mañana."),
            ("volver a llamar", "2026-12-28", "Guardado. Llamas a Andrés V. el lunes 28."),
            ("volver a llamar", "2027-01-11", "Guardado. Llamas a Andrés V. el lunes 11."),
            ("volver a llamar", "2026-12-22", "Guardado. Llamas a Andrés V. hoy."),
            ("pide cita", "", "Guardado. Andrés V. pide cita y sale de la lista."),
            ("no le interesa", "", "Guardado. A Andrés V. no le interesa y sale de la lista."),
        ):
            with self.subTest(resultado=resultado, dia=dia):
                demo = nueva_demo()
                demo.anotar_llamada(ANDRES, resultado, dia)
                pagina = pantalla_presupuestos(demo, mensaje="guardada", de=ANDRES)
                self.assertIn(frase, texto(pagina))
                self.assertIn("objeto-sello", pagina)
                self.assertEqual(titular(pagina), "Llama a Carmen T.")

    def test_no_confirma_lo_que_no_se_ha_guardado(self) -> None:
        self.assertNotIn("Guardado", pantalla_presupuestos(nueva_demo(), mensaje="guardada", de=ANDRES))

    def test_rechaza_resultados_y_fechas_que_no_valen(self) -> None:
        demo = nueva_demo()
        antes = demo.presupuestos()
        for clave, *datos in (
            ("resultado", 1, "inventado"),
            ("resultado", 99, "pide cita"),
            ("dia", 1, "volver a llamar", ""),
            ("fecha", 1, "volver a llamar", "2026-12-21"),
            ("fecha", 1, "volver a llamar", "2026-12-25"),
            ("fecha", 1, "volver a llamar", "2026-12-26"),
            ("fecha", 1, "volver a llamar", "2062-12-28"),
            ("fecha", 1, "volver a llamar", "2027-12-22"),
            ("fecha", 1, "volver a llamar", "mañana"),
        ):
            with self.subTest(datos=datos), self.assertRaises(ValueError) as error:
                demo.anotar_llamada(*datos)
            self.assertEqual(str(error.exception), clave)
        self.assertEqual(demo.presupuestos(), antes)

    def test_un_doble_clic_no_anota_a_la_siguiente(self) -> None:
        demo, reloj = demo_parada()
        version = demo.presupuesto(ANDRES)["version"]
        self.assertEqual(demo.enviar_llamada(ANDRES, "pide cita", "", version), ("guardada", ANDRES))
        reloj.ahora += 0.5
        antes = demo.presupuestos()
        self.assertEqual(demo.enviar_llamada(ANDRES, "pide cita", "", version), ("guardada", ANDRES))
        self.assertEqual(demo.enviar_llamada(CARMEN, "pide cita", "", demo.presupuesto(CARMEN)["version"]), ("doble", ANDRES))
        self.assertEqual(demo.presupuestos(), antes)
        self.assertIn("El segundo clic no cuenta", pantalla_presupuestos(demo, mensaje="doble", de=ANDRES))
        reloj.ahora += 1.5
        self.assertEqual(demo.enviar_llamada(CARMEN, "pide cita", "", demo.presupuesto(CARMEN)["version"]), ("guardada", CARMEN))

    def test_tres_clics_seguidos_anotan_a_una_persona(self) -> None:
        demo, reloj = demo_parada()
        respuestas = []
        for _ in range(3):
            primera = demo.presupuestos()[0]
            respuestas.append(demo.enviar_llamada(primera["id"], "pide cita", "", primera["version"])[0])
            reloj.ahora += 0.5
        self.assertEqual(respuestas, ["guardada", "doble", "doble"])
        self.assertEqual(demo.presupuesto(CARMEN)["ultimo"], "2026-12-17")

    def test_un_formulario_antiguo_no_guarda(self) -> None:
        demo = nueva_demo()
        andres, carmen = demo.presupuesto(ANDRES)["version"], demo.presupuesto(CARMEN)["version"]
        self.assertEqual(demo.enviar_llamada(ANDRES, "pide cita", "", andres)[0], "guardada")
        antes = demo.presupuestos()
        for resultado in ("pide cita", "no le interesa"):
            self.assertEqual(demo.enviar_llamada(ANDRES, resultado, "", andres), ("cambio", ANDRES))
        self.assertEqual(demo.presupuestos(), antes)
        # Lo de otra persona no caduca por eso.
        self.assertEqual(demo.enviar_llamada(CARMEN, "pide cita", "", carmen)[0], "guardada")
        demo.reiniciar()
        self.assertEqual(demo.enviar_llamada(CARMEN, "pide cita", "", carmen)[0], "cambio")

    def test_un_clic_justo_despues_de_reiniciar_no_cuenta(self) -> None:
        demo = nueva_demo(paso=0)
        self.assertEqual(demo.enviar_llamada(ANDRES, "pide cita", "", demo.presupuesto(ANDRES)["version"]), ("cambio", ANDRES))

    def test_un_solo_presupuesto_y_ninguno(self) -> None:
        demo = nueva_demo()
        for persona in (ANDRES, CARMEN, MARTA, JAVIER, LUCIA):
            demo.anotar_llamada(persona, "pide cita")
        pagina = pantalla_presupuestos(demo)
        self.assertEqual(titular(pagina), "Por hoy, has terminado")
        self.assertIn("La próxima es Nuria B., el lunes 28. Queda 1 por llamar, 3.260 €", texto(pagina))
        self.assertIn("No hay nadie más por llamar", pantalla_presupuestos(demo, ver=NURIA))
        demo.anotar_llamada(NURIA, "no le interesa")
        pagina = pantalla_presupuestos(demo)
        self.assertEqual(titular(pagina), "No queda nadie por llamar")
        self.assertIn("6 Piden cita, 7.955 € en total 2 No les interesa, 5.360 € en total", texto(pagina))
        self.assertNotIn('name="resultado"', pagina)

    def test_los_importes_salen_de_los_datos(self) -> None:
        self.assertEqual(sum(p[1] for p in PRESUPUESTOS[:6]), 10325)
        demo = nueva_demo()
        demo.conn.execute("UPDATE presupuestos SET importe = 2000 WHERE id = 1")
        self.assertIn("Quedan 6 por llamar, 11.150 €", texto(pantalla_presupuestos(demo)))


class HuecoTests(unittest.TestCase):
    def test_propone_al_primero_con_permiso_y_avanza(self) -> None:
        demo = nueva_demo()
        self.assertFalse(permisos(demo)[ROSA])
        demo.proponer()
        self.assertEqual(demo.hueco()["propuesta"]["id"], PABLO)
        demo.responder(PABLO, acepta=False)
        self.assertEqual(demo.hueco()["propuesta"]["id"], INES)

    def test_sin_permiso_no_hay_propuesta(self) -> None:
        demo = nueva_demo()
        poner_permisos(demo, False)
        self.assertFalse(demo.proponer())
        pagina = pantalla_hueco(demo)
        self.assertIn("Nadie ha dado permiso", pagina)
        self.assertNotIn('value="proponer"', pagina)
        self.assertTrue(permiso(demo, ROSA))
        self.assertIn("Le toca a Rosa&nbsp;G.", pantalla_hueco(demo))

    def test_un_hueco_cubierto_no_se_vuelve_a_ofrecer(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        demo.responder(PABLO, acepta=True)
        antes = demo.hueco()
        self.assertFalse(demo.proponer())
        for persona in antes["personas"]:
            self.assertFalse(demo.guardar_permiso(persona["id"], True))
        self.assertFalse(demo.responder(PABLO, acepta=False))
        self.assertEqual(demo.hueco(), antes)
        self.assertEqual(re.findall(r'name="accion" value="([^"]+)"', pantalla_hueco(demo)), ["corregir"])

    def test_solo_se_propone_a_quien_le_sirve(self) -> None:
        demo = nueva_demo()
        poner_permisos(demo, True)
        propuestas = []
        demo.proponer()
        while demo.hueco()["propuesta"]:
            propuestas.append(demo.hueco()["propuesta"]["id"])
            demo.responder(propuestas[-1], acepta=False)
        self.assertEqual(propuestas, [ROSA, PABLO, INES])
        self.assertIn("<span>Solo Centro</span>", pantalla_hueco(demo))
        for campo, valor, pega in (("tratamiento", "Láser", "Otra cita"), ("franja", "tarde", "Solo tardes"), ("centro", "Norte", ""), ("centro", "Centro", "Solo Centro")):
            demo = nueva_demo()
            demo.conn.execute(f"UPDATE personas SET {campo} = ? WHERE id = ?", (valor, PABLO))
            self.assertEqual(demo.hueco()["personas"][1]["pega"], pega)
            self.assertEqual(demo.hueco()["siguiente"]["id"], INES if pega else PABLO)

    def test_corregir_una_respuesta(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        self.assertFalse(demo.pulsar("corregir", 0, demo.version))
        self.assertNotIn("Corregir", pantalla_hueco(demo))
        demo.responder(PABLO, acepta=False)
        demo.responder(INES, acepta=True)
        self.assertIn("Corregir lo de Inés&nbsp;M.", pantalla_hueco(demo))
        self.assertTrue(demo.pulsar("corregir", 0, demo.version))
        self.assertEqual(demo.hueco()["propuesta"]["id"], INES)
        self.assertTrue(demo.pulsar("corregir", 0, demo.version))
        self.assertEqual(demo.hueco()["propuesta"]["id"], PABLO)
        self.assertEqual(demo.hueco()["personas"][2]["situacion"], "espera")
        self.assertTrue(demo.pulsar("acepta", PABLO, demo.version))
        self.assertEqual(titular(pantalla_hueco(demo)), "Pablo S. viene mañana a las 11:30")

    def test_corregir_no_borra_un_permiso_posterior(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        demo.responder(PABLO, acepta=False)
        permiso(demo, ROSA)
        demo.corregir_respuesta()
        self.assertTrue(permisos(demo)[ROSA])
        self.assertEqual(demo.hueco()["propuesta"]["id"], PABLO)

    def test_el_segundo_clic_sobre_la_pagina_nueva_no_cuenta(self) -> None:
        demo, reloj = demo_parada()
        self.assertTrue(demo.pulsar("proponer", 0, demo.version))
        for elegida, siguiente in ((PABLO, INES), (INES, None)):
            reloj.ahora += 0.9
            for accion in ("acepta", "no-puede"):
                self.assertFalse(demo.pulsar(accion, elegida, demo.version))
            self.assertFalse(permiso(demo, ROSA))
            self.assertFalse(permisos(demo)[ROSA])
            self.assertEqual(demo.hueco()["propuesta"]["id"], elegida)
            reloj.ahora += 0.1
            self.assertTrue(demo.pulsar("no-puede", elegida, demo.version))
            self.assertEqual((demo.hueco()["propuesta"] or {}).get("id"), siguiente)

    def test_el_mismo_envio_repetido_cuenta_una_vez(self) -> None:
        demo, reloj = demo_parada()
        version = demo.version
        self.assertTrue(demo.pulsar("proponer", 0, version))
        reloj.ahora += 0.5
        antes = demo.hueco()
        self.assertTrue(demo.pulsar("proponer", 0, version))
        self.assertEqual(demo.hueco(), antes)
        reloj.ahora += 0.5
        self.assertFalse(demo.pulsar("proponer", 0, version))
        version = demo.version
        self.assertTrue(demo.pulsar("no-puede", PABLO, version))
        self.assertTrue(demo.pulsar("no-puede", PABLO, version))
        self.assertEqual(demo.hueco()["propuesta"]["id"], INES)

    def test_dos_permisos_seguidos_se_guardan(self) -> None:
        demo, reloj = demo_parada()
        versiones = {p["id"]: p["version"] for p in demo.hueco()["personas"]}
        self.assertTrue(demo.pulsar("dar-permiso", ROSA, versiones[ROSA]))
        reloj.ahora += 0.2
        self.assertTrue(demo.pulsar("dar-permiso", TOMAS, versiones[TOMAS]))
        self.assertTrue(demo.pulsar("quitar-permiso", CLARA, versiones[CLARA]))
        self.assertEqual(permisos(demo), {ROSA: 1, PABLO: 1, INES: 1, TOMAS: 1, CLARA: 0})

    def test_doble_clic_en_un_permiso(self) -> None:
        demo, reloj = demo_parada()
        version = demo.hueco()["personas"][0]["version"]
        self.assertTrue(demo.pulsar("dar-permiso", ROSA, version))
        reloj.ahora += 0.3
        self.assertTrue(demo.pulsar("dar-permiso", ROSA, version))
        self.assertFalse(permiso(demo, ROSA, dar=False))
        self.assertTrue(permisos(demo)[ROSA])
        reloj.ahora += 0.7
        self.assertTrue(permiso(demo, ROSA, dar=False))

    def test_tras_un_permiso_se_puede_proponer_enseguida(self) -> None:
        demo, reloj = demo_parada()
        antigua = demo.version
        self.assertTrue(permiso(demo, ROSA))
        reloj.ahora += 0.3
        self.assertFalse(demo.pulsar("proponer", 0, antigua))
        self.assertTrue(demo.pulsar("proponer", 0, demo.version))
        self.assertEqual(demo.hueco()["propuesta"]["id"], ROSA)
        self.assertFalse(demo.pulsar("acepta", ROSA, demo.version))

    def test_los_botones_cambian_de_sitio(self) -> None:
        demo = nueva_demo()

        def boton_antes_del_aviso() -> bool:
            pagina = pantalla_hueco(demo)
            return pagina.index('name="accion" value="' + ("acepta" if demo.hueco()["propuesta"] else "proponer")) < pagina.index("<blockquote>")

        self.assertTrue(boton_antes_del_aviso())
        demo.proponer()
        self.assertFalse(boton_antes_del_aviso())
        demo.responder(PABLO, acepta=False)
        self.assertTrue(boton_antes_del_aviso())
        demo.responder(INES, acepta=False)
        # Si se vuelve a proponer más tarde, tampoco coincide con «Proponer».
        permiso(demo, ROSA)
        self.assertTrue(boton_antes_del_aviso())
        demo.proponer()
        self.assertFalse(boton_antes_del_aviso())

    def test_una_pestana_antigua_no_cambia_nada(self) -> None:
        demo = nueva_demo()
        antigua, rosa = demo.version, demo.hueco()["personas"][0]["version"]
        self.assertTrue(permiso(demo, INES, dar=False))
        self.assertFalse(demo.pulsar("proponer", 0, antigua))
        self.assertTrue(demo.pulsar("dar-permiso", ROSA, rosa))
        self.assertTrue(permiso(demo, ROSA, dar=False))
        self.assertFalse(demo.pulsar("dar-permiso", ROSA, rosa))
        self.assertTrue(demo.pulsar("proponer", 0, demo.version))
        propuesta = demo.version
        antes = demo.hueco()
        for accion in ("proponer", "acepta", "no-puede", "inventada"):
            self.assertFalse(demo.pulsar(accion, PABLO, antigua))
        self.assertFalse(demo.pulsar("inventada", PABLO, demo.version))
        self.assertFalse(permiso(demo, PABLO, dar=False))
        self.assertEqual(demo.hueco(), antes)
        demo.reiniciar()
        inicio = demo.hueco()
        self.assertFalse(demo.pulsar("no-puede", PABLO, propuesta))
        self.assertEqual(demo.hueco(), inicio)

    def test_permiso_durante_una_propuesta(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        antes = permisos(demo)
        self.assertTrue(permiso(demo, ROSA))
        self.assertEqual(permisos(demo), {**antes, ROSA: 1})
        self.assertEqual(demo.hueco()["propuesta"]["id"], PABLO)

    def test_si_nadie_puede_el_hueco_sigue_libre(self) -> None:
        demo = nueva_demo()
        rechazar_todo(demo)
        pagina = pantalla_hueco(demo)
        self.assertEqual(titular(pagina), "Nadie puede venir a las 11:30")
        self.assertIn("No queda nadie con permiso", pagina)
        self.assertEqual(pagina.count('role="checkbox"'), 1)
        demo = nueva_demo()
        poner_permisos(demo, True)
        rechazar_todo(demo)
        pagina = pantalla_hueco(demo)
        self.assertIn("No queda nadie en la lista a quien le sirva esta hora.", pagina)
        self.assertEqual(re.findall(r'name="accion" value="([^"]+)"', pagina), ["corregir"])

    def test_cada_pliegue_tiene_su_casilla(self) -> None:
        pagina = pantalla_hueco(nueva_demo())
        self.assertEqual(pagina.count('role="checkbox"'), 3)
        self.assertEqual(pagina.count('aria-checked="true"'), 2)
        self.assertIn('aria-label="Permiso de Rosa G., sin permiso"', pagina)

    def test_texto_unico_del_aviso(self) -> None:
        self.assertEqual(TEXTO_AVISO, "Hay una hora libre el {fecha} a las {hora} en {clínica}. Responde si la quieres.")
        self.assertEqual(
            texto_aviso(nueva_demo().hueco()),
            "Hay una hora libre el miércoles 23 de diciembre a las 11:30 en Clínica de ejemplo, centro Norte. Responde si la quieres.",
        )


class ResenasTests(unittest.TestCase):
    def hasta_responder(self, respuesta: str) -> Demo:
        demo = nueva_demo()
        self.assertTrue(demo.anotar_visita("preguntar", ALBA))
        self.assertTrue(demo.anotar_visita(respuesta, ALBA))
        return demo

    def test_la_invitacion_no_depende_de_la_respuesta(self) -> None:
        hojas = set()
        for respuesta in RESPUESTAS:
            demo = self.hasta_responder(respuesta)
            fila = demo.visita(ALBA)
            self.assertEqual(fila["grupo"], "Falta la invitación")
            pagina = pantalla_resenas(demo, ALBA)
            self.assertEqual(titular(pagina), "Invita a Alba C.")
            hoja = pagina[pagina.index("Invitación para Google"):pagina.index('name="accion" value="corregir"')]
            hojas.add(re.sub(r'name="version" value="\w+"', "", hoja))
            self.assertEqual(texto_invitacion(fila), TEXTO_INVITACION.format(nombre="Alba"))
            self.assertTrue(demo.anotar_visita("invitar", ALBA))
        self.assertEqual(len(hojas), 1)

    def test_nadie_termina_sin_invitacion(self) -> None:
        demo = self.hasta_responder("mal")
        self.assertFalse(demo.anotar_visita("llamada", ALBA))
        self.assertTrue(demo.anotar_visita("invitar", ALBA))
        self.assertEqual(demo.visita(ALBA)["grupo"], "Llamar hoy")
        self.assertTrue(demo.anotar_visita("llamada", ALBA))
        self.assertIsNone(demo.visita(ALBA)["grupo"])

    def test_solo_avisa_si_no_fue_bien(self) -> None:
        for respuesta in RESPUESTAS:
            self.assertEqual(self.hasta_responder(respuesta).visita(ALBA)["por_llamar"], respuesta in ("regular", "mal"))

    def test_sin_permiso_no_se_escribe(self) -> None:
        demo = nueva_demo()
        self.assertEqual([v[4] for v in VISITAS].count(0), 1)
        for accion in ("preguntar", "bien", "invitar", "llamada", "corregir"):
            self.assertFalse(demo.anotar_visita(accion, JULIA))
        pagina = pantalla_resenas(demo, JULIA)
        self.assertEqual(titular(pagina), "No escribas a Julia N.")
        self.assertNotIn("<blockquote>", pagina)
        self.assertNotIn('name="accion"', pagina)

    def test_ningun_paso_se_salta(self) -> None:
        demo = nueva_demo()
        for accion in ("bien", "mal", "invitar", "llamada", "corregir", "inventada"):
            self.assertFalse(demo.anotar_visita(accion, ALBA))
        self.assertFalse(demo.anotar_visita("preguntar", EVA))
        self.assertFalse(demo.anotar_visita("preguntar", 99))

    def test_corregir_vuelve_paso_a_paso(self) -> None:
        demo = self.hasta_responder("mal")
        self.assertTrue(demo.anotar_visita("corregir", ALBA))
        self.assertEqual((demo.visita(ALBA)["situacion"], demo.visita(ALBA)["por_llamar"]), ("preguntada", False))
        self.assertTrue(demo.anotar_visita("corregir", ALBA))
        self.assertEqual(demo.visita(ALBA)["situacion"], "por preguntar")
        self.assertFalse(demo.anotar_visita("corregir", ALBA))

    def test_un_doble_clic_no_da_dos_pasos(self) -> None:
        demo, reloj = demo_parada()
        version = demo.visita(ALBA)["version"]
        self.assertTrue(demo.pulsar_visita("preguntar", ALBA, version))
        self.assertTrue(demo.pulsar_visita("preguntar", ALBA, version))
        self.assertFalse(demo.pulsar_visita("bien", ALBA, demo.visita(ALBA)["version"]))
        self.assertEqual(demo.visita(ALBA)["situacion"], "preguntada")
        reloj.ahora += 1
        self.assertFalse(demo.pulsar_visita("bien", ALBA, version))
        self.assertTrue(demo.pulsar_visita("bien", ALBA, demo.visita(ALBA)["version"]))

    def test_al_terminar_dice_que_no_queda_nadie(self) -> None:
        demo = nueva_demo()
        for visita in demo.visitas():
            for accion in ("preguntar", "bien", "invitar", "avisar", "no quiere"):
                demo.anotar_visita(accion, visita["id"])
        self.assertEqual(titular(pantalla_resenas(demo)), "Has terminado con las visitas")

    def test_a_quien_no_vino_se_le_ofrece_otra_hora_y_no_una_resena(self) -> None:
        for respuesta, titulo in (("otra cita", "Ya está en la lista de espera"), ("no quiere", "ya está todo hecho"), ("sin respuesta", "ya está todo hecho")):
            demo = nueva_demo()
            self.assertEqual(titular(pantalla_resenas(demo, VICTOR)), "Escribe a Víctor L.")
            for accion in ("preguntar", "bien", "invitar", respuesta):
                self.assertFalse(demo.anotar_visita(accion, VICTOR))
            self.assertTrue(demo.anotar_visita("avisar", VICTOR))
            for accion in ("bien", "mal", "invitar"):
                self.assertFalse(demo.anotar_visita(accion, VICTOR))
            self.assertTrue(demo.anotar_visita(respuesta, VICTOR))
            self.assertIsNone(demo.visita(VICTOR)["grupo"])
            pagina = pantalla_resenas(demo, VICTOR)
            self.assertIn(titulo, pagina)
            self.assertNotIn("Google", pagina)
            self.assertTrue(demo.anotar_visita("corregir", VICTOR))
            self.assertEqual(demo.visita(VICTOR)["situacion"], "avisada")

    def test_corregir_y_repetir_la_respuesta_conserva_el_permiso_retirado(self) -> None:
        demo = nueva_demo()
        self.assertTrue(demo.anotar_visita("avisar", VICTOR))
        self.assertTrue(demo.anotar_visita("otra cita", VICTOR))
        persona = demo.hueco()["personas"][-1]
        self.assertTrue(demo.guardar_permiso(persona["id"], False))
        self.assertTrue(demo.anotar_visita("corregir", VICTOR))
        self.assertFalse(demo.visita(VICTOR)["permiso"])
        self.assertTrue(demo.anotar_visita("otra cita", VICTOR))
        self.assertFalse(demo.hueco()["personas"][-1]["permiso"])
        self.assertTrue(demo.anotar_visita("corregir", VICTOR))
        self.assertTrue(demo.anotar_visita("corregir", VICTOR))
        self.assertEqual(demo.visita(VICTOR)["situacion"], "no vino")
        self.assertFalse(demo.anotar_visita("avisar", VICTOR))
        self.assertNotIn("<blockquote>", pantalla_resenas(demo, VICTOR))

    def test_quien_quiere_otra_cita_entra_la_ultima_en_la_lista(self) -> None:
        demo = nueva_demo()
        demo.anotar_visita("avisar", VICTOR)
        version = demo.version
        demo.anotar_visita("otra cita", VICTOR)
        self.assertNotEqual(demo.version, version)
        personas = demo.hueco()["personas"]
        self.assertEqual((len(personas), personas[-1]["nombre"]), (6, "Víctor L."))
        self.assertEqual(demo.hueco()["siguiente"]["id"], PABLO)
        demo.anotar_visita("corregir", VICTOR)
        self.assertEqual(len(demo.hueco()["personas"]), 5)
        demo.anotar_visita("otra cita", VICTOR)
        demo.proponer()
        for persona in (PABLO, INES):
            demo.responder(persona, acepta=False)
        self.assertEqual(demo.hueco()["propuesta"]["nombre"], "Víctor L.")
        pagina = pantalla_resenas(demo, VICTOR)
        self.assertIn("Ya tiene una hora propuesta", pagina)
        self.assertNotIn("Se le propondrá", pagina)
        # Con una hora ya propuesta, su respuesta no se deshace desde Reseñas.
        self.assertFalse(demo.visita(VICTOR)["corregible"])
        self.assertFalse(demo.anotar_visita("corregir", VICTOR))
        demo.corregir_respuesta()
        self.assertEqual(demo.hueco()["propuesta"]["id"], INES)
        self.assertTrue(demo.anotar_visita("corregir", VICTOR))

    def test_la_cancelacion_se_corrige_si_nadie_tiene_la_hora(self) -> None:
        demo = nueva_demo()
        self.assertIn("Corregir lo de Lía&nbsp;B.", pantalla_hueco(demo))
        demo.proponer()
        self.assertFalse(demo.corregir_respuesta())
        demo.responder(PABLO, acepta=True)
        # Primero se deshace la respuesta. Con la hora propuesta, la cancelación no se toca.
        self.assertTrue(demo.corregir_respuesta())
        self.assertFalse(demo.corregir_respuesta())
        self.assertIsNone(demo.hueco()["reservada"])
        demo = nueva_demo()
        self.assertTrue(demo.corregir_respuesta())
        self.assertEqual(titular(pantalla_hueco(demo)), "Lía B. cancela su cita")
        self.assertFalse(demo.corregir_respuesta())
        self.assertFalse(demo.proponer())
        self.assertTrue(demo.cancelar())

    def test_la_hora_solo_se_ofrece_a_quien_espera_ese_tratamiento(self) -> None:
        demo = nueva_demo()
        demo.conn.execute("UPDATE personas SET permiso = 1")
        while demo.hueco()["propuesta"] or demo.proponer():
            elegida = demo.hueco()["propuesta"]
            self.assertEqual(elegida["tratamiento"], demo.hueco()["tratamiento"])
            demo.responder(elegida["id"], acepta=False)

    def test_los_textos_de_huecos_no_nombran_a_quien_no_sale(self) -> None:
        demo = Demo(hoy=lambda: HOY)
        self.addCleanup(demo.cerrar)
        pagina = pantalla_hueco(demo)
        self.assertNotIn("Ana ", pagina)
        self.assertIn("Víctor&nbsp;L. pidió cita en la web y no vino.", pagina)
        demo.anotar_visita("avisar", VICTOR)
        self.assertNotIn("no vino", pantalla_hueco(demo))

    def test_corregir_no_deja_la_hora_propuesta_a_dos_personas(self) -> None:
        demo = nueva_demo()
        demo.proponer()
        for persona in (PABLO, INES):
            demo.responder(persona, acepta=False)
        demo.anotar_visita("avisar", VICTOR)
        demo.anotar_visita("otra cita", VICTOR)
        self.assertTrue(demo.proponer())
        self.assertEqual(demo.hueco()["propuesta"]["nombre"], "Víctor L.")
        self.assertTrue(demo.corregir_respuesta())
        self.assertEqual([p["id"] for p in demo.hueco()["personas"] if p["situacion"] == "propuesta"], [INES])
        self.assertEqual(demo.hueco()["personas"][-1]["situacion"], "espera")
        self.assertTrue(demo.visita(VICTOR)["corregible"])

    def test_salen_las_visitas_de_ayer_y_hoy(self) -> None:
        self.assertEqual({v["fecha"] for v in nueva_demo().visitas()}, {"2026-12-21", "2026-12-22"})
        self.assertIn("Visitas de ayer y de hoy.", pantalla_resenas(nueva_demo()))
        domingo = Demo(hoy=lambda: date(2026, 12, 27))
        self.assertEqual({v["fecha"] for v in domingo.visitas()}, {"2026-12-23", "2026-12-24"})
        self.assertIn("Visitas del miércoles 23 y del jueves 24.", pantalla_resenas(domingo))

    def test_los_textos_no_dicen_el_tratamiento(self) -> None:
        for visita in nueva_demo().visitas():
            for escrito in (texto_pregunta(visita, HOY), texto_falta(visita, HOY), texto_invitacion(visita)):
                self.assertNotIn(visita["tratamiento"].lower(), escrito.lower())
        self.assertIn("¿Qué tal te fue ayer?", texto_pregunta(nueva_demo().visita(ALBA), HOY))


class SitioTests(unittest.TestCase):
    """Con «--sitio», cada visitante tiene sus datos y solo vale ese nombre."""

    SITIO = "demo.example.test"

    def setUp(self) -> None:
        self.servidor = crear_servidor(0, nueva_demo(), sitio=self.SITIO)
        hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        hilo.start()
        self.addCleanup(hilo.join, 5)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, metodo: str, ruta: str, campos: dict | None = None, **cabeceras: str) -> tuple[int, http.client.HTTPMessage, str]:
        conexion = http.client.HTTPConnection(DIRECCION, self.servidor.server_address[1], timeout=5)
        conexion.request(metodo, ruta, urllib.parse.urlencode(campos or {}), {"Host": self.SITIO, **cabeceras})
        respuesta = conexion.getresponse()
        cuerpo = respuesta.read().decode("utf-8", "replace")
        conexion.close()
        return respuesta.status, respuesta.headers, cuerpo

    def galleta(self) -> str:
        _, cabeceras, _ = self.pedir("GET", "/hueco")
        puesta = cabeceras["Set-Cookie"]
        for parte in ("HttpOnly", "Secure", "SameSite=Lax"):
            self.assertIn(parte, puesta)
        return puesta.split(";")[0]

    def test_cada_visitante_tiene_sus_datos(self) -> None:
        una, otra = self.galleta(), self.galleta()
        self.assertNotEqual(una, otra)
        pagina = self.pedir("GET", "/hueco", Cookie=una)[2]
        version = re.search(r'name="version" value="(\w+)"><button class="boton"', pagina).group(1)
        with mock.patch("demo_clinica.estado.SEGUNDOS_DOBLE_CLIC", 0):
            estado, cabeceras, _ = self.pedir("POST", "/hueco", {"accion": "cancelar", "version": version}, Cookie=una, Origin=f"https://{self.SITIO}")
        self.assertEqual((estado, cabeceras["Location"]), (303, "/hueco"))
        self.assertEqual(titular(self.pedir("GET", "/hueco", Cookie=una)[2]), "Queda libre la hora de las 11:30")
        self.assertEqual(titular(self.pedir("GET", "/hueco", Cookie=otra)[2]), "Lía B. cancela su cita")
        self.assertEqual(titular(self.pedir("GET", "/hueco", Cookie="visita=inventada")[2]), "Lía B. cancela su cita")

    def test_la_clave_de_la_visita_solo_va_en_la_cookie(self) -> None:
        _, cabeceras, pagina = self.pedir("GET", "/hueco")
        clave = re.search(r"visita=([^;]+)", cabeceras["Set-Cookie"])[1]
        self.assertNotIn(clave, pagina)
        self.assertNotIn("<script", pagina)
        self.assertIn("HttpOnly", cabeceras["Set-Cookie"])

    def test_solo_vale_ese_nombre_y_no_se_indexa(self) -> None:
        self.assertEqual(self.pedir("GET", "/hueco")[1]["X-Robots-Tag"], "noindex, nofollow")
        for cabeceras in ({"Host": "otro.example.test"}, {"Host": "127.0.0.1"}, {"Origin": "https://otro.example.test"}, {"Origin": f"http://{self.SITIO}"}):
            self.assertEqual(self.pedir("GET", "/hueco", **cabeceras)[0], 403)
        self.assertEqual(self.servidor.server_address[0], "127.0.0.1")

    def test_los_visitantes_tienen_tope_y_caducan(self) -> None:
        reloj = Reloj(0)
        visitantes = Visitantes(reloj, tope=2)
        primera, demo = visitantes.buscar("")
        self.assertIs(visitantes.buscar(primera)[1], demo)
        segunda = visitantes.buscar("")[0]
        visitantes.buscar(primera)
        visitantes.buscar("")
        self.assertEqual(len(visitantes.demos), 2)
        self.assertIn(primera, visitantes.demos)
        self.assertNotIn(segunda, visitantes.demos)
        # Quien ya ha hecho algo no pierde sus datos aunque entren muchas visitas nuevas.
        demo.cancelar()
        for _ in range(10):
            visitantes.buscar("")
        self.assertIs(visitantes.buscar(primera)[1], demo)
        reloj.ahora += 3 * 60 * 60
        self.assertNotEqual(visitantes.buscar(primera)[0], primera)
        self.assertEqual(len(visitantes.demos), 1)


class PaginaTests(unittest.TestCase):
    def paginas(self, personajes: bool) -> list[str]:
        demo, cubierto, nadie = nueva_demo(), nueva_demo(), nueva_demo()
        cubierto.proponer()
        cubierto.responder(PABLO, acepta=True)
        for persona in range(1, 7):
            nadie.anotar_llamada(persona, "pide cita")
        guardada = pantalla_presupuestos(nadie, mensaje="guardada", de=ANDRES, personajes=personajes)
        rechazar_todo(nadie)
        return [
            pantalla_presupuestos(demo, personajes=personajes),
            pantalla_presupuestos(demo, anotar=CARMEN, mensaje="fecha", personajes=personajes),
            guardada,
            *(pantalla_hueco(d, personajes=personajes) for d in (demo, cubierto, nadie)),
            *(pantalla_resenas(demo, ver, personajes=personajes) for ver in range(VICTOR + 1)),
        ]

    def test_sin_estilos_ni_programas_dentro_del_html(self) -> None:
        for personajes in (True, False):
            for pagina in self.paginas(personajes):
                self.assertNotRegex(pagina, r"(?i)\sstyle=|<style|<script|\son\w+=|javascript:")
                self.assertEqual(len(re.findall(r'aria-current="page"', pagina)), 1)
                self.assertEqual(pagina.count("<h1>"), 1)

    def test_con_y_sin_personajes(self) -> None:
        for con, sin in zip(self.paginas(True), self.paginas(False)):
            self.assertIn('src="/personajes/', con)
            self.assertNotIn("/personajes/", sin)
            self.assertIn("objeto-telefono", sin)
            self.assertEqual(texto(con), texto(sin))

    def test_el_titulo_de_la_pestana_dice_que_ha_pasado(self) -> None:
        def titulo(pagina: str) -> str:
            return texto(re.search(r"<title>.*?</title>", pagina).group()).split(" | ")[0]

        demo = nueva_demo()
        self.assertEqual(titulo(pantalla_presupuestos(demo)), "Presupuestos por llamar")
        self.assertEqual(titulo(pantalla_presupuestos(demo, mensaje="guardada", de=ANDRES)), "Presupuestos por llamar")
        demo.anotar_llamada(ANDRES, "pide cita")
        self.assertEqual(titulo(pantalla_presupuestos(demo, mensaje="guardada", de=ANDRES)), "Guardado. Presupuestos por llamar")
        self.assertEqual(titulo(pantalla_presupuestos(demo, anotar=CARMEN, mensaje="fecha")), "No se ha guardado. Elegir el día")
        self.assertEqual(titulo(pantalla_hueco(demo)), "Queda libre la hora de las 11:30")
        demo.proponer()
        self.assertEqual(titulo(pantalla_hueco(demo, mensaje="cambio")), "Ese clic no cuenta. Falta que responda Pablo S.")

    def test_elegir_dia_lo_comprueba_el_servidor(self) -> None:
        pagina = pantalla_presupuestos(nueva_demo(), anotar=CARMEN)
        self.assertRegex(pagina, r'<form class="cara" method="post" action="/presupuestos/anotar" novalidate>')
        # Sin estilos solo queda «Guardar llamada», que siempre dice la verdad.
        self.assertEqual(len(re.findall(r'<button class="boton para-\d" hidden>', pagina)), 4)
        self.assertEqual(texto(pagina).count("¿Qué día de diciembre le llamas?"), 1)

    def test_el_motivo_va_junto_a_la_fecha_y_la_conserva(self) -> None:
        demo = nueva_demo()
        pagina = pantalla_presupuestos(demo, anotar=CARMEN, mensaje="fecha", fecha="2026-12-26")
        guardar = pagina[pagina.index('<div class="guardar">'):]
        self.assertLess(guardar.index('id="mensaje"'), guardar.index('name="otro"'))
        self.assertIn('value="2026-12-26" aria-invalid="true" aria-describedby="mensaje" autofocus', guardar)
        self.assertEqual(pagina.count('id="mensaje"'), 1)
        mala = pantalla_presupuestos(demo, anotar=CARMEN, mensaje="fecha", fecha='"><b>')
        self.assertIn('value="" aria-invalid', mala)
        self.assertNotIn('"><b>"', mala)

    def test_los_importes_no_se_parten(self) -> None:
        for pagina in self.paginas(True):
            self.assertNotIn(" €", pagina)

    def test_solo_pide_ficheros_que_se_sirven(self) -> None:
        rutas = rutas_estaticas(Path("personajes"))
        css = Path(__file__).parents[1].joinpath("demo_clinica", "estilos.css").read_text(encoding="utf-8")
        pedidas = {f"/{ruta}" for ruta in re.findall(r'url\("([^"]+)"\)', css)}
        for pagina in (*self.paginas(True), *self.paginas(False)):
            pedidas |= set(re.findall(r'(?:src|srcset|href)="(/(?:img|fuentes|personajes|estilos)[^"]*)"', pagina))
        self.assertEqual(pedidas - set(rutas), set())
        self.assertEqual(set(rutas) - pedidas, set())
        for ruta, (fichero, _) in rutas.items():
            if not ruta.startswith("/personajes/"):
                self.assertTrue(fichero.is_file(), ruta)

    def test_escapa_los_textos(self) -> None:
        malo = '<script>alert("x")</script>'
        demo = nueva_demo()
        for sql in ("UPDATE presupuestos SET nombre = ?", "UPDATE personas SET nombre = ?", "UPDATE hueco SET clinica = ?", "UPDATE visitas SET nombre = ?", "UPDATE visitas SET tratamiento = ?"):
            demo.conn.execute(sql, (malo,))
        demo.anotar_llamada(ANDRES, "sin respuesta")
        paginas = [pantalla_presupuestos(demo, ver, anotar, "guardada", ANDRES) for ver, anotar in ((0, 0), (0, 1), (ELENA, 0))]
        paginas += [pantalla_hueco(demo), pantalla_presupuestos(demo, mensaje=malo), pantalla_hueco(demo, mensaje=malo)]
        demo.proponer()
        paginas.append(pantalla_hueco(demo))
        demo.responder(PABLO, acepta=True)
        paginas.append(pantalla_hueco(demo))
        paginas += [pantalla_resenas(demo, ver, malo) for ver in range(VICTOR + 1)]
        for pagina in paginas:
            self.assertNotIn("<script", pagina)
            self.assertIn("&lt;script&gt;alert(&quot;x&quot;)", pagina)


class EstilosTests(unittest.TestCase):
    """Reglas que evitan que el segundo golpe de un doble clic caiga en otro botón."""

    def setUp(self) -> None:
        css = Path(__file__).parents[1].joinpath("demo_clinica", "estilos.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        self.reglas = [({s.strip() for s in selectores.split(",")}, dentro) for selectores, dentro in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]

    def test_al_volver_a_un_permiso_se_ve_la_lista_entera(self) -> None:
        margenes = [re.search(r"scroll-margin-top: (.*);", dentro).group(1) for selectores, dentro in self.reglas if ".permiso" in selectores and "scroll-margin" in dentro]
        self.assertEqual(margenes, ["calc(100svh - var(--u) * 84)", "max(0px, 100svh - 70px - (4 - var(--n, 0)) * 66px)"])
        # La segunda cuenta con el alto de cada fila y con su número, de 0 a 4.
        filas = [dentro for selectores, dentro in self.reglas if ".espera li" in selectores]
        self.assertTrue(any("height: 66px;" in dentro for dentro in filas))
        for n in range(1, 5):
            self.assertIn(({f".espera li:nth-child({n + 1})"}, f" --n: {n}; "), self.reglas)

    def test_lo_recien_abierto_no_recoge_el_segundo_golpe(self) -> None:
        # Con y sin movimiento reducido.
        calmas = [selectores for selectores, dentro in self.reglas if "animation: calma var(--calma" in dentro]
        self.assertEqual(len(calmas), 2)
        for selectores in calmas:
            self.assertLessEqual({".papel", ".dia", ".mesa a", ".hechos a", ".permiso", ".demo .enlace", ".bloque .boton"}, selectores)
        # Al volver a una casilla se quita la entrada, pero no la calma.
        self.assertTrue(any(".cami:has(.permiso:target) .espera .permiso" in s and "calma" in dentro for s, dentro in self.reglas))

    def test_volver_a_llamar_espera_lo_mismo_que_el_servidor(self) -> None:
        esperas = [dentro.strip() for selectores, dentro in self.reglas if ".hoja:has(.guardado) a.papel" in selectores]
        self.assertEqual(esperas, [f"--calma: {SEGUNDOS_OTRA_LLAMADA:g}s;"])

    def test_tras_cancelar_los_papeles_esperan_mas(self) -> None:
        demo = nueva_demo()
        for enlace, datos in (
            ("/presupuestos?mensaje=cancelado", {"anotar": ANDRES, "mensaje": "fecha"}),
            (f"/presupuestos?ver={CARMEN}&amp;mensaje=cancelado", {"anotar": CARMEN}),
            (f"/presupuestos?corregir={ELENA}&amp;mensaje=cancelado", {"anotar": ELENA, "corregir": ELENA}),
        ):
            self.assertIn(f'href="{enlace}">Cancelar', pantalla_presupuestos(demo, **datos))
        cancelada, normal = pantalla_presupuestos(demo, mensaje="cancelado"), pantalla_presupuestos(demo)
        self.assertIn('<body class="tiro sin-personajes cancelado">', cancelada)
        # La pausa es lo único que cambia.
        self.assertEqual(cancelada.replace(" cancelado", ""), normal)
        self.assertEqual([dentro.strip() for selectores, dentro in self.reglas if ".cancelado .papel" in selectores], ["--calma: 2s;"])


class RecorridoHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.personajes = Path(carpeta.name) / "personajes"
        self.demo = nueva_demo()
        self.servidor = crear_servidor(0, self.demo, self.personajes)
        self.base = f"http://{DIRECCION}:{self.servidor.server_address[1]}"
        self.vistas: list[str] = []
        self.direccion = ""
        hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        hilo.start()
        self.addCleanup(hilo.join, 5)
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def pedir(self, ruta: str, campos: list[tuple[str, object]] | None = None) -> str:
        datos = None if campos is None else urllib.parse.urlencode(campos).encode()
        with urllib.request.urlopen(self.base + ruta, data=datos, timeout=5) as respuesta:
            self.assertEqual(
                respuesta.headers["Content-Security-Policy"],
                "default-src 'none'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
                "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            self.direccion = respuesta.geturl().removeprefix(self.base)
            pagina = respuesta.read().decode("utf-8")
        self.vistas.append(pagina)
        return pagina

    def pedir_crudo(self, metodo: str, ruta: str, cuerpo: str = "", cabeceras: dict | None = None) -> tuple[int, dict, bytes]:
        """Envía la ruta tal cual, sin que el cliente la arregle."""
        conexion = http.client.HTTPConnection(DIRECCION, self.servidor.server_address[1], timeout=5)
        conexion.request(metodo, ruta, cuerpo, cabeceras or {})
        respuesta = conexion.getresponse()
        datos = respuesta.read()
        conexion.close()
        return respuesta.status, dict(respuesta.getheaders()), datos

    def pulsar(self, pagina: str, boton: str, **extra: str) -> str:
        """Envía el formulario del botón con los campos ocultos que tiene en la página."""
        for etiqueta, dentro in re.findall(r"(<form[^>]*>)(.*?)</form>", pagina, re.S):
            hallado = re.search(rf"<button([^>]*)>{re.escape(boton)}[ <]", dentro)
            if hallado:
                campos = re.findall(r'<input type="hidden" name="(\w+)" value="([^"]+)">', dentro)
                campos += re.findall(r'name="(\w+)" value="([^"]+)"', hallado.group(1)) + list(extra.items())
                return self.pedir(re.search(r'action="([^"]+)"', etiqueta).group(1), campos)
        self.fail(f"No está el botón {boton}")

    def revisar_vistas(self) -> None:
        """Ninguna pantalla enseña contactos ni enlaces externos, y ningún texto para enviar dice el tratamiento."""
        for pagina in self.vistas:
            self.assertIn("Datos inventados", pagina)
            self.assertNotRegex(pagina, r"(?i)wa\.me|whatsapp|mailto:|tel:|https?://|@")
            for aviso in re.findall(r"<blockquote>.*?</blockquote>", pagina, re.S):
                self.assertNotRegex(aviso, r"(?i)limpieza|láser|revisión|primera visita|tratamiento")
            self.assertNotRegex(pagina, r"(?:\d[ .-]?){9}")

    def test_solo_escucha_en_este_ordenador(self) -> None:
        self.assertEqual(self.servidor.server_address[0], "127.0.0.1")

    def test_recorrido_de_presupuestos(self) -> None:
        inicio = self.pedir("/")
        self.assertIn("Comprueba con quién hablas antes de hablar del presupuesto", inicio)
        self.assertIn("No dejes el tratamiento en el buzón de voz", inicio)
        pagina = self.pulsar(inicio, "Sin respuesta")
        self.assertIn("Vuelves a llamar a Andrés V. mañana.", pagina)
        self.assertEqual(titular(pagina), "Llama a Carmen T.")
        elegir = self.pedir(f"/presupuestos?anotar={CARMEN}")
        self.assertEqual(titular(elegir), "¿Cuándo vuelves a llamar a Carmen T.?")
        self.assertIn("Guardar para el lunes 28<", elegir)
        self.assertIn("Elige antes un día", self.pulsar(elegir, "Guardar llamada"))
        self.assertEqual(self.direccion, f"/presupuestos?anotar={CARMEN}&mensaje=dia#mensaje")
        pagina = self.pulsar(elegir, "Guardar llamada", dia="otro", otro="2026-12-25")
        self.assertIn("Elige un día laborable", pagina)
        self.assertRegex(pagina, r'value="otro" required checked')
        self.assertEqual(self.direccion, f"/presupuestos?anotar={CARMEN}&mensaje=fecha&fecha=2026-12-25")
        self.assertIn("Elige un día laborable", self.pulsar(elegir, "Guardar llamada", dia="otro", otro=""))
        self.assertIn("Llamas a Carmen T. el viernes 15.", self.pulsar(elegir, "Guardar llamada", dia="otro", otro="2027-01-15"))
        pagina = self.pulsar(inicio, "Pide cita")
        self.assertIn("Ese clic no cuenta", pagina)
        self.assertEqual(titular(pagina), "Corrige lo de Andrés V.")
        self.assertEqual(self.demo.presupuesto(ANDRES)["estado"], "sin respuesta")
        self.assertIn("Andrés V. pide cita", self.pulsar(pagina, "Pide cita"))
        self.assertEqual([ll["resultado"] for ll in self.demo.presupuesto(ANDRES)["llamadas"]], ["volver a llamar", "pide cita"])
        # Al corregir una respuesta de otro día eligiendo una fecha, tampoco se añade una llamada.
        elegir = self.pedir(f"/presupuestos?corregir={ELENA}&anotar={ELENA}")
        self.pulsar(elegir, "Guardar llamada", dia="otro", otro="2026-12-25")
        self.assertEqual(self.direccion, f"/presupuestos?anotar={ELENA}&mensaje=fecha&corregir={ELENA}&fecha=2026-12-25")
        self.assertIn("Llamas a Elena C. el lunes 28.", self.pulsar(elegir, "Guardar llamada", dia="2026-12-28"))
        self.assertEqual([ll["fecha"] for ll in self.demo.presupuesto(ELENA)["llamadas"]], ["2026-12-18"])
        self.assertIn("Todo está como al principio", self.pulsar(pagina, "Empezar de nuevo"))
        self.assertIn("Elige un resultado", self.pedir("/presupuestos/anotar", [
            ("id", 1), ("resultado", "otro"), ("version", self.demo.presupuesto(ANDRES)["version"])]))
        self.revisar_vistas()

    def test_recorrido_del_hueco(self) -> None:
        self.demo.reiniciar()
        reserva = self.pedir("/hueco")
        self.assertNotIn('value="proponer"', reserva)
        self.assertFalse(self.demo.proponer())
        inicio = self.pulsar(reserva, "Anotar cancelación")
        self.assertFalse(self.demo.cancelar())
        self.assertEqual(titular(inicio), "Queda libre la hora de las 11:30")
        pagina = self.pulsar(inicio, "Proponer a Pablo&nbsp;S.")
        self.assertEqual(titular(pagina), "Falta que responda Pablo S.")
        antigua = self.pulsar(inicio, "Proponer a Pablo&nbsp;S.")
        self.assertIn("Ese clic no cuenta", antigua)
        self.assertEqual(titular(antigua), "Falta que responda Pablo S.")
        pagina = self.pulsar(pagina, "No puede")
        self.assertEqual(titular(pagina), "Falta que responda Inés M.")
        antigua = pagina
        pagina = self.pulsar(pagina, "<em>Sin permiso")
        self.assertEqual(self.direccion, f"/hueco#permiso-{ROSA}")
        self.pulsar(antigua, "<em>Sin permiso")
        self.assertEqual(self.direccion, "/hueco?mensaje=cambio#mensaje")
        self.assertIn('aria-checked="true" aria-label="Permiso de Rosa G., con permiso"', pagina)
        pagina = self.pulsar(pagina, "Acepta")
        self.assertEqual(titular(pagina), "Inés M. viene mañana a las 11:30")
        self.assertIn("Es en Norte, cabina&nbsp;1", pagina)
        self.assertNotIn("Hay una hora libre", pagina)
        self.assertIn("viene mañana", self.pulsar(inicio, "Proponer a Pablo&nbsp;S."))
        self.assertIn("cancela su cita", self.pulsar(pagina, "Empezar de nuevo"))
        self.revisar_vistas()

    def test_recorrido_de_resenas(self) -> None:
        inicio = self.pedir("/resenas")
        self.assertEqual(titular(inicio), "Pregunta a Alba C.")
        pagina = self.pulsar(inicio, "Anotar pregunta")
        self.assertEqual(self.direccion, f"/resenas?ver={ALBA}")
        self.assertEqual(titular(pagina), "Falta que responda Alba C.")
        self.assertIn("Ese clic no cuenta", self.pulsar(inicio, "Anotar pregunta"))
        pagina = self.pulsar(pagina, "Mal")
        self.assertEqual(titular(pagina), "Invita a Alba C.")
        self.assertIn("El responsable debe llamar hoy", pagina)
        self.assertIn("Una persona espera tu llamada.", pagina)
        pagina = self.pulsar(pagina, "Anotar invitación")
        self.assertEqual(titular(pagina), "Llama a Alba C.")
        pagina = self.pulsar(pagina, "Anotar llamada")
        self.assertEqual(titular(pagina), "Alba C., terminado")
        self.assertEqual(titular(self.pulsar(pagina, "Corregir el último paso")), "Llama a Alba C.")
        self.assertEqual(titular(self.pulsar(pagina, "Empezar de nuevo")), "Pregunta a Alba C.")
        self.assertEqual(self.direccion, "/resenas?mensaje=reinicio")
        self.revisar_vistas()

    def test_dos_envios_a_la_vez_cuentan_como_uno(self) -> None:
        self.demo.reloj.paso = 0
        self.demo.reloj.ahora += 1
        campos = [("id", ANDRES), ("resultado", "sin respuesta"), ("version", self.demo.presupuesto(ANDRES)["version"])]
        paginas: list[str] = []
        hilos = [threading.Thread(target=lambda: paginas.append(self.pedir("/presupuestos/anotar", campos))) for _ in range(6)]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join(10)
        self.assertEqual([("Vuelves a llamar a Andrés V. mañana." in p) for p in paginas], [True] * 6)
        self.assertEqual(len(self.demo.presupuesto(ANDRES)["llamadas"]), 2)
        self.assertEqual(self.demo.presupuesto(CARMEN)["ultimo"], "2026-12-17")

    def test_rechaza_otro_servidor_y_otro_origen(self) -> None:
        puerto = self.servidor.server_address[1]
        propio = f"127.0.0.1:{puerto}"
        for nombre, origen, esperado in (
            ("evil.example", None, 403),
            (propio, "http://evil.example", 403),
            (propio, "null", 403),
            (propio, "http://127.0.0.1:1", 403),
            (propio, f"http://{propio}", 303),
            (f"localhost:{puerto}", f"http://localhost:{puerto}", 303),
        ):
            with self.subTest(nombre=nombre, origen=origen):
                cabeceras = {"Host": nombre, **({"Origin": origen} if origen else {})}
                self.assertEqual(self.pedir_crudo("POST", "/reiniciar", "volver=/hueco", cabeceras)[0], esperado)
        self.assertEqual(self.pedir_crudo("GET", "/img/luz.webp", cabeceras={"Host": "evil.example"})[0], 403)

    def test_los_errores_llevan_las_mismas_cabeceras(self) -> None:
        for metodo, ruta, esperado in (("HEAD", "/presupuestos", 501), ("PUT", "/hueco", 501), ("GET", "/" + "a" * 70000, 414), ("GET", "HTTP://[", 404)):
            with self.subTest(metodo=metodo, ruta=ruta[:20]):
                estado, cabeceras, datos = self.pedir_crudo(metodo, ruta)
                self.assertEqual((estado, cabeceras["X-Content-Type-Options"], cabeceras["Content-Type"]), (esperado, "nosniff", "text/plain; charset=utf-8"))
                self.assertIn("default-src 'none'", cabeceras["Content-Security-Policy"])
                self.assertEqual(bool(datos), metodo != "HEAD")
        muchas = {f"X-{n}": "1" for n in range(150)}
        estado, cabeceras, _ = self.pedir_crudo("GET", "/presupuestos", cabeceras=muchas)
        self.assertEqual((estado, cabeceras["X-Content-Type-Options"]), (431, "nosniff"))

    def test_cada_envio_lleva_una_cookie_nueva(self) -> None:
        """Con ella, «Atrás» no enseña una página guardada en la memoria del navegador."""
        cookies = []
        for ruta, campos in (("/reiniciar", "volver=/hueco"), ("/reiniciar", "volver=/hueco"), ("/hueco", "accion=proponer"), ("/presupuestos/anotar", "id=1"), ("/no-existe", "")):
            _, cabeceras, _ = self.pedir_crudo("POST", ruta, campos)
            self.assertRegex(cabeceras["Set-Cookie"], r"^envio=[0-9a-f]{8}; Path=/; HttpOnly; SameSite=Strict$")
            self.assertEqual(cabeceras["Cache-Control"], "no-store")
            cookies.append(cabeceras["Set-Cookie"])
        self.assertEqual(len(set(cookies)), len(cookies))
        for ruta in ("/", "/presupuestos", "/hueco", "/hueco?mensaje=reinicio", "/estilos.css", "/no-existe"):
            self.assertNotIn("Set-Cookie", self.pedir_crudo("GET", ruta)[1], ruta)

    def test_ficheros_estaticos(self) -> None:
        for ruta, tipo in (("/estilos.css", "text/css; charset=utf-8"), ("/img/marco.webp", "image/webp"), ("/fuentes/inter.woff2", "font/woff2")):
            estado, cabeceras, datos = self.pedir_crudo("GET", ruta)
            self.assertEqual((estado, cabeceras["Content-Type"], cabeceras["X-Content-Type-Options"]), (200, tipo, "nosniff"))
            self.assertEqual(datos, rutas_estaticas(self.personajes)[ruta][0].read_bytes())

    def test_no_hay_mas_rutas(self) -> None:
        for ruta in (
            "/api/outbox", "/items/create", "/img/", "/img/../estado.py", "/img/%2e%2e/estado.py", "/img/..%5cestado.py", "/../README.md",
            "/fuentes/OFL-Inter.txt", "/estado.py", "/img/luz.webp/", "/IMG/luz.webp", "/img/C:/Windows/win.ini",
        ):
            for metodo in ("GET", "POST"):
                with self.subTest(ruta=ruta, metodo=metodo):
                    self.assertEqual(self.pedir_crudo(metodo, ruta)[0], 404)

    def test_la_carpeta_de_personajes_es_opcional(self) -> None:
        self.assertNotIn("/personajes/", self.pedir("/presupuestos"))
        self.assertEqual(self.pedir_crudo("GET", "/personajes/figura-cami.webp")[0], 404)
        self.personajes.mkdir()
        for nombre in IMAGENES_PERSONAJES[1:]:
            (self.personajes / f"{nombre}.webp").write_bytes(b"prueba")
        self.assertNotIn("/personajes/", self.pedir("/presupuestos"))
        (self.personajes / f"{IMAGENES_PERSONAJES[0]}.webp").write_bytes(b"prueba")
        self.assertIn("/personajes/escena-tiro.webp", self.pedir("/presupuestos"))
        self.assertIn("/personajes/figura-cami.webp", self.pedir("/hueco"))
        estado, cabeceras, datos = self.pedir_crudo("GET", "/personajes/figura-cami.webp")
        self.assertEqual((estado, cabeceras["Content-Type"], datos), (200, "image/webp", b"prueba"))
        (self.personajes / "LICENCIA.md").write_text("prueba", encoding="utf-8")
        for ruta in ("/personajes/LICENCIA.md", "/personajes/licencia.md", "/personajes/LICENCIA", "/personajes/"):
            self.assertEqual(self.pedir_crudo("GET", ruta)[0], 404, ruta)

    @unittest.skipUnless(all((PERSONAJES / f"{n}.webp").is_file() for n in IMAGENES_PERSONAJES), "Falta alguna imagen de los personajes: se pueden borrar")
    def test_los_personajes_van_con_su_licencia(self) -> None:
        self.assertIn("todos los derechos reservados", (PERSONAJES / "LICENCIA.md").read_text(encoding="utf-8").lower())
        for nombre in IMAGENES_PERSONAJES:
            datos = (PERSONAJES / f"{nombre}.webp").read_bytes()
            self.assertEqual((datos[:4], datos[8:12]), (b"RIFF", b"WEBP"))
            for metadatos in (b"EXIF", b"XMP ", b"ICCP"):
                self.assertNotIn(metadatos, datos)


class ArranqueTests(unittest.TestCase):
    def test_un_puerto_ocupado_propone_otro(self) -> None:
        for puerto, otro in ((8791, 8792), (8792, 8793)):
            for sistema, orden in (("nt", "python"), ("posix", "python3")):
                salida = io.StringIO()
                with self.subTest(puerto=puerto, sistema=sistema), contextlib.redirect_stderr(salida):
                    with mock.patch("demo_clinica.__main__.crear_servidor", side_effect=OSError), mock.patch("demo_clinica.__main__.os") as os_falso:
                        os_falso.name = sistema
                        self.assertEqual(main(["--puerto", str(puerto)]), 1)
                    self.assertIn(f"el puerto {puerto}. Prueba con otro: {orden} -m demo_clinica --puerto {otro}\n", salida.getvalue())


class ConexionCortadaTests(unittest.TestCase):
    def responder(self, fallo: Exception) -> object:
        """Escribe una respuesta en una conexión que falla con ese error."""

        class Salida:
            def write(self, datos: bytes) -> None:
                raise fallo

        manejador = object.__new__(crear_manejador(nueva_demo()))
        manejador.wfile, manejador.request_version, manejador.requestline = Salida(), "HTTP/1.1", ""
        manejador.close_connection, manejador.command = False, "GET"
        manejador._responder(200, "hola")
        return manejador

    def test_solo_calla_si_el_navegador_se_ha_ido(self) -> None:
        for fallo in (ConnectionAbortedError(), ConnectionResetError(), BrokenPipeError()):
            self.assertTrue(self.responder(fallo).close_connection)
        with self.assertRaises(OSError):
            self.responder(OSError("disco"))

    def test_un_corte_al_leer_no_llena_la_terminal(self) -> None:
        servidor = crear_servidor(0)
        self.addCleanup(servidor.server_close)
        for fallo, callado in ((ConnectionResetError(), True), (ValueError("otro"), False)):
            salida = io.StringIO()
            with contextlib.redirect_stderr(salida):
                try:
                    raise fallo
                except Exception:
                    servidor.handle_error(None, (DIRECCION, 1))
            self.assertEqual(salida.getvalue() == "", callado)

    def test_cerrar_el_servidor_cierra_los_datos(self) -> None:
        servidor = crear_servidor(0)
        servidor.server_close()
        with self.assertRaises(sqlite3.ProgrammingError):
            servidor.demo.hueco()

    def test_el_servidor_no_se_abre_a_la_red(self) -> None:
        servidor = crear_servidor(0)
        self.addCleanup(servidor.server_close)
        self.assertIsInstance(servidor, Servidor)
        self.assertEqual(servidor.server_address[0], DIRECCION)


if __name__ == "__main__":
    unittest.main()
