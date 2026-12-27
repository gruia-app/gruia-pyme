"""Arranca la demostración con: python3 -m demo_clinica"""

from __future__ import annotations

import argparse
import os
import sys

from demo_clinica.servidor import DIRECCION, crear_servidor


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="demo_clinica", description="Demostración para clínicas con datos inventados")
    parser.add_argument("--puerto", type=int, default=8791, help="puerto local (8791 si no dices otro)")
    parser.add_argument("--sitio", default="", help="nombre del sitio HTTPS que la enseña desde este mismo ordenador; cada visitante ve sus datos")
    opciones = parser.parse_args(argv)
    puerto = opciones.puerto
    try:
        servidor = crear_servidor(puerto, sitio=opciones.sitio)
    except (OSError, OverflowError):
        orden, otro = "python" if os.name == "nt" else "python3", 8793 if puerto == 8792 else 8792
        print(f"No se puede usar el puerto {puerto}. Prueba con otro: {orden} -m demo_clinica --puerto {otro}", file=sys.stderr)
        return 1
    direccion = f"https://{opciones.sitio}/" if opciones.sitio else f"http://{DIRECCION}:{servidor.server_address[1]}/"
    print(f"Abre {direccion} en el navegador. Para cerrar, pulsa Ctrl+C.", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
