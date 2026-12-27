"""Servidor local de la demostración. Solo escucha en 127.0.0.1."""

from __future__ import annotations

from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import secrets
import sys
import threading
import time
from typing import Callable
import urllib.parse

from demo_clinica.estado import Demo
from demo_clinica.pantallas import MENU, leer_fecha, pantalla_hueco, pantalla_presupuestos, pantalla_resenas

DIRECCION = "127.0.0.1"
MAX_CUERPO = 8192
# Con «--sitio», cada visitante tiene sus propios datos inventados. Los más antiguos se olvidan.
MAX_VISITANTES = 200
SEGUNDOS_VISITANTE = 2 * 60 * 60
CSP = (
    "default-src 'none'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)

CARPETA = Path(__file__).parent
PERSONAJES = CARPETA / "personajes"
IMAGENES = (
    "grano", "luz", "marco", "objeto-calendario", "objeto-campanilla", "objeto-muela", "objeto-sello", "objeto-telefono", "pared-cami",
)
FUENTES = ("bricolage-grotesque", "inter")
IMAGENES_PERSONAJES = ("escena-tiro", "escena-tiro-movil", "figura-cami", "figura-cami-celebra")


def rutas_estaticas(personajes: Path) -> dict[str, tuple[Path, str]]:
    """Lista cerrada: la ruta pedida solo se busca aquí, nunca se une a una carpeta."""
    return {
        "/estilos.css": (CARPETA / "estilos.css", "text/css; charset=utf-8"),
        **{f"/fuentes/{n}.woff2": (CARPETA / "fuentes" / f"{n}.woff2", "font/woff2") for n in FUENTES},
        **{f"/img/{n}.webp": (CARPETA / "img" / f"{n}.webp", "image/webp") for n in IMAGENES},
        **{f"/personajes/{n}.webp": (personajes / f"{n}.webp", "image/webp") for n in IMAGENES_PERSONAJES},
    }


def _entero(texto: str) -> int:
    return int(texto) if texto.isascii() and texto.isdigit() and len(texto) < 10 else 0


class Visitantes:
    """Una demostración por visitante, en memoria y con un tope."""

    def __init__(self, reloj: Callable[[], float] = time.monotonic, tope: int = MAX_VISITANTES):
        self.reloj, self.tope = reloj, tope
        self.cerrojo = threading.Lock()
        self.demos: OrderedDict[str, tuple[float, Demo]] = OrderedDict()

    def buscar(self, clave: str) -> tuple[str, Demo]:
        """Devuelve la demostración de esa clave. Si no existe, crea otra con una clave nueva al azar."""
        with self.cerrojo:
            ahora = self.reloj()
            while self.demos and ahora - next(iter(self.demos.values()))[0] > SEGUNDOS_VISITANTE:
                self.demos.popitem(last=False)
            demo = self.demos.pop(clave)[1] if clave in self.demos else None
            if demo is None:
                clave, demo = secrets.token_urlsafe(16), Demo()
                while len(self.demos) >= self.tope:
                    # Primero salen las que nadie ha tocado: un robot que solo mira no borra lo que hace una persona.
                    sin_tocar = (c for c, (_, d) in self.demos.items() if d.sin_cambios)
                    self.demos.pop(next(sin_tocar, None) or next(iter(self.demos)))
            self.demos[clave] = (ahora, demo)
            return clave, demo


def crear_manejador(demo: Demo, personajes: Path = PERSONAJES, sitio: str = "") -> type[BaseHTTPRequestHandler]:
    """Con «sitio», atiende solo a ese nombre por HTTPS, detrás de un servidor web de este mismo ordenador."""
    comun, visitantes = demo, Visitantes()
    estaticos = rutas_estaticas(personajes)

    if sitio:
        estaticos["/visita.js"] = (CARPETA / "visita.js", "text/javascript; charset=utf-8")

    def hay_personajes() -> bool:
        """O están las cuatro imágenes o se dibujan los objetos genéricos."""
        return all((personajes / f"{n}.webp").is_file() for n in IMAGENES_PERSONAJES)

    class Manejador(BaseHTTPRequestHandler):
        galleta = ""

        def _demo(self) -> Demo:
            """Los datos de quien pide la página. En este ordenador son siempre los mismos."""
            if not sitio:
                return comun
            trozos = (t.strip().partition("=") for t in self.headers.get("Cookie", "").split(";"))
            clave = next((valor for nombre, _, valor in trozos if nombre == "visita"), "")
            clave = self.headers.get("X-Demo-Visita", clave)
            # Se manda siempre: así caduca a las dos horas de la última visita, igual que los datos.
            self.galleta, suya = visitantes.buscar(clave)
            return suya

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _responder(
            self, codigo: int, cuerpo: str | bytes = b"", tipo: str = "text/html; charset=utf-8", destino: str = "", cache: str = "no-store"
        ) -> None:
            if sitio and self.galleta and codigo == 200 and isinstance(cuerpo, str):
                marca = f'<meta name="demo-visita" content="{self.galleta}">'
                cuerpo = cuerpo.replace("</head>", marca + '<script src="/visita.js" defer></script></head>')
            datos = cuerpo.encode("utf-8") if isinstance(cuerpo, str) else cuerpo
            self.send_response(codigo)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Security-Policy", CSP + ("; script-src 'self'; connect-src 'self'" if sitio else ""))
            if sitio:
                self.send_header("X-Robots-Tag", "noindex, nofollow")
            if self.galleta:
                self.send_header("Set-Cookie", f"visita={self.galleta}; Path=/; Max-Age={SEGUNDOS_VISITANTE}; HttpOnly; Secure; SameSite=Lax")
            if self.command == "POST":
                # Con una cookie nueva, el navegador olvida las páginas anteriores: «Atrás» enseña lo que hay ahora.
                self.send_header("Set-Cookie", f"envio={secrets.token_hex(4)}; Path=/; HttpOnly; SameSite=Strict" + ("; Secure" if sitio else ""))
            if destino:
                self.send_header("Location", destino)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(datos)))
            try:
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(datos)
            except ConnectionError:
                # El navegador ya se ha ido a otra página, por ejemplo tras un doble clic.
                self.close_connection = True

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            """Los errores de la biblioteca de Python salen con las mismas cabeceras y sin repetir lo recibido."""
            self.close_connection = True
            self._responder(int(code), "Esta petición no vale.", "text/plain; charset=utf-8")

        def _no_existe(self) -> None:
            self._responder(404, "Esta página no existe.", "text/plain; charset=utf-8")

        def _estatico(self, ruta: str) -> None:
            fichero, tipo = estaticos[ruta]
            try:
                datos = fichero.read_bytes()
            except FileNotFoundError:
                self._no_existe()
                return
            self._responder(200, datos, tipo, cache="no-cache" if ruta.endswith(".css") else "private, max-age=3600")

        def _es_local(self) -> bool:
            """Rechaza lo que llega con otro nombre de servidor o desde una web ajena."""
            self.galleta = ""
            puerto = self.server.server_address[1]
            nombres = {nombre if puerto == 80 else f"{nombre}:{puerto}" for nombre in (DIRECCION, "localhost")}
            origenes = {f"http://{n}" for n in nombres}
            if sitio:
                nombres, origenes = {sitio}, {f"https://{sitio}"}
            origen = self.headers.get("Origin")
            if self.headers.get("Host", "").lower() in nombres and (origen is None or origen.lower() in origenes):
                return True
            self._responder(403, "Esta demostración no se abre desde aquí." if sitio else "Esta demostración solo se usa desde este ordenador.", "text/plain; charset=utf-8")
            return False

        def do_GET(self) -> None:
            if not self._es_local():
                return
            try:
                url = urllib.parse.urlsplit(self.path)
            except ValueError:
                self._no_existe()
                return
            consulta = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            mensaje = consulta.get("mensaje", "")

            def numero(nombre: str) -> int:
                return _entero(consulta.get(nombre, ""))

            if url.path == "/":
                self._responder(303, destino="/hueco" if sitio else "/presupuestos")
            elif url.path == "/presupuestos":
                pagina = pantalla_presupuestos(
                    self._demo(), numero("ver"), numero("anotar"), mensaje, numero("de"), numero("corregir"), consulta.get("fecha", ""), hay_personajes()
                )
                self._responder(200, pagina)
            elif url.path == "/hueco":
                self._responder(200, pantalla_hueco(self._demo(), mensaje, personajes=hay_personajes()))
            elif url.path == "/resenas":
                self._responder(200, pantalla_resenas(self._demo(), numero("ver"), mensaje, hay_personajes()))
            elif url.path in estaticos:
                self._estatico(url.path)
            else:
                self._no_existe()

        def do_POST(self) -> None:
            largo = min(_entero(self.headers.get("Content-Length") or ""), MAX_CUERPO)
            campos = urllib.parse.parse_qs(self.rfile.read(largo).decode("utf-8", "replace"))
            if not self._es_local():
                return

            def campo(nombre: str) -> str:
                return campos.get(nombre, [""])[0]

            if self.path not in ("/presupuestos/anotar", "/hueco", "/resenas", "/reiniciar"):
                self._no_existe()
                return
            demo = self._demo()
            if self.path == "/presupuestos/anotar":
                self._anotar(demo, _entero(campo("id")), campo("resultado"), campo("dia"), campo("otro"), campo("version"), campo("corrige") == "1")
            elif self.path == "/hueco":
                accion, persona = campo("accion"), _entero(campo("persona"))
                hecho = demo.pulsar(accion, persona, campo("version"))
                # Tras tocar un permiso, la pantalla vuelve a esa misma casilla y conserva el foco.
                ancla = f"#permiso-{persona}" if accion.endswith("-permiso") else ""
                # Si el clic no cuenta, la pantalla va al mensaje que lo dice.
                self._responder(303, destino=f"/hueco{ancla}" if hecho else "/hueco?mensaje=cambio#mensaje")
            elif self.path == "/resenas":
                persona = _entero(campo("persona"))
                hecho = demo.pulsar_visita(campo("accion"), persona, campo("version"))
                self._responder(303, destino=f"/resenas?ver={persona}" + ("" if hecho else "&mensaje=cambio#mensaje"))
            else:
                demo.reiniciar()
                volver = campo("volver") if campo("volver") in dict(MENU) else "/presupuestos"
                self._responder(303, destino=f"{volver}?mensaje=reinicio")

        def _anotar(self, demo: Demo, numero: int, resultado: str, dia: str, otro: str, version: str, corrige: bool) -> None:
            es_otro = dia == "otro"
            try:
                clave, de = demo.enviar_llamada(numero, resultado, otro if es_otro else dia, version, corrige)
            except ValueError as error:
                # Sin una fecha que valga, la pantalla vuelve a elegir el día.
                clave = "fecha" if es_otro else str(error)
                pagina = "ver" if clave == "resultado" else "anotar"
                destino = f"/presupuestos?{pagina}={numero}&mensaje={clave}" + (f"&corregir={numero}" if corrige else "")
                if clave == "fecha":
                    # Vuelve con la fecha escrita, si lo es, para que se vea qué hay que cambiar.
                    destino += f"&fecha={leer_fecha(otro)}"
                self._responder(303, destino=destino + ("#mensaje" if clave == "dia" else ""))
                return
            if clave == "cambio":
                self._responder(303, destino=f"/presupuestos?corregir={de}&mensaje=cambio")
            else:
                self._responder(303, destino=f"/presupuestos?mensaje={clave}&de={de}")

    return Manejador


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la dirección deja que dos programas compartan el mismo puerto sin avisar.
    allow_reuse_address = os.name != "nt"
    demo: Demo | None = None

    def handle_error(self, request, client_address) -> None:
        """Calla cuando el navegador corta la conexión. Lo demás sí sale en la terminal."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def server_close(self) -> None:
        super().server_close()
        if self.demo:
            self.demo.cerrar()


def crear_servidor(puerto: int, demo: Demo | None = None, personajes: Path = PERSONAJES, sitio: str = "") -> Servidor:
    """Prepara el servidor. La dirección no se puede cambiar: la demostración no sale de este ordenador."""
    demo = demo or Demo()
    try:
        servidor = Servidor((DIRECCION, puerto), crear_manejador(demo, personajes, sitio.lower()))
    except (OSError, OverflowError):
        demo.cerrar()
        raise
    servidor.demo = demo
    return servidor
