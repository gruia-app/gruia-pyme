"""Servidor local de la demostración. Solo escucha en 127.0.0.1."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import urllib.parse

from demo_clinica.estado import Demo
from demo_clinica.pantallas import MENU, pantalla_hueco, pantalla_presupuestos

DIRECCION = "127.0.0.1"
MAX_CUERPO = 8192


def _entero(texto: str) -> int:
    return int(texto) if texto.isascii() and texto.isdigit() and len(texto) < 10 else 0


def crear_manejador(demo: Demo) -> type[BaseHTTPRequestHandler]:
    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _responder(self, codigo: int, cuerpo: str = "", tipo: str = "text/html", destino: str = "") -> None:
            datos = cuerpo.encode("utf-8")
            self.send_response(codigo)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'self'; img-src data:; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
            if destino:
                self.send_header("Location", destino)
            self.send_header("Content-Type", f"{tipo}; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def _es_local(self) -> bool:
            """Rechaza lo que llega con otro nombre de servidor o desde una web ajena."""
            puerto = self.server.server_address[1]
            nombres = {nombre if puerto == 80 else f"{nombre}:{puerto}" for nombre in (DIRECCION, "localhost")}
            origen = self.headers.get("Origin")
            if self.headers.get("Host", "").lower() in nombres and (origen is None or origen.lower() in {f"http://{n}" for n in nombres}):
                return True
            self._responder(403, "Esta demostración solo se usa desde este ordenador.", "text/plain")
            return False

        def do_GET(self) -> None:
            if not self._es_local():
                return
            url = urllib.parse.urlsplit(self.path)
            consulta = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            mensaje = consulta.get("mensaje", "")
            if url.path == "/":
                self._responder(303, destino="/presupuestos")
            elif url.path == "/presupuestos":
                self._responder(200, pantalla_presupuestos(demo, _entero(consulta.get("anotar", "")), mensaje))
            elif url.path == "/hueco":
                self._responder(200, pantalla_hueco(demo, mensaje))
            elif url.path == "/estilos.css":
                self._responder(200, Path(__file__).with_name("estilos.css").read_text(encoding="utf-8"), "text/css")
            else:
                self._responder(404, "Esta página no existe.", "text/plain")

        def do_POST(self) -> None:
            largo = min(_entero(self.headers.get("Content-Length") or ""), MAX_CUERPO)
            campos = urllib.parse.parse_qs(self.rfile.read(largo).decode("utf-8", "replace"))
            if not self._es_local():
                return

            def campo(nombre: str) -> str:
                return campos.get(nombre, [""])[0]

            if self.path == "/presupuestos/anotar":
                numero = _entero(campo("id"))
                try:
                    demo.anotar_llamada(numero, campo("resultado"), campo("proxima"))
                    self._responder(303, destino="/presupuestos?mensaje=guardada")
                except ValueError:
                    self._responder(303, destino=f"/presupuestos?mensaje=revisa&anotar={numero}")
            elif self.path == "/hueco":
                accion, persona = campo("accion"), _entero(campo("persona"))
                if not demo.pulsar(accion, persona, campo("version")):
                    self._responder(303, destino="/hueco?mensaje=cambio")
                else:
                    # Tras tocar un permiso, la pantalla vuelve a esa misma casilla y conserva el foco.
                    self._responder(303, destino=f"/hueco#permiso-{persona}" if accion.endswith("-permiso") else "/hueco")
            elif self.path == "/reiniciar":
                demo.reiniciar()
                volver = campo("volver") if campo("volver") in dict(MENU) else "/presupuestos"
                self._responder(303, destino=f"{volver}?mensaje=reinicio")
            else:
                self._responder(404, "Esta página no existe.", "text/plain")

    return Manejador


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, reutilizar la dirección deja que dos programas compartan el mismo puerto sin avisar.
    allow_reuse_address = os.name != "nt"


def crear_servidor(puerto: int, demo: Demo | None = None) -> Servidor:
    """Prepara el servidor. La dirección no se puede cambiar: la demostración no sale de este ordenador."""
    return Servidor((DIRECCION, puerto), crear_manejador(demo or Demo()))
