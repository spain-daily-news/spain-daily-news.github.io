"""Descarga las publicaciones recientes y las añade al historial (lo ejecuta la GitHub Action).

  python -m app.recoger --datos ../rama-datos/datos              # últimos BOE_DIAS_ATRAS días
  python -m app.recoger --datos ../rama-datos/datos --dias 30    # carga inicial
"""

import argparse
import logging
import sys
from pathlib import Path

import httpx

from . import almacen, config
from .sources import boe, moncloa, senado

log = logging.getLogger("recoger")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.recoger")
    parser.add_argument("--datos", type=Path, required=True)
    parser.add_argument("--dias", type=int, default=config.BOE_DIAS_ATRAS)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    fallos = 0
    with httpx.Client(timeout=config.HTTP_TIMEOUT, headers={"User-Agent": config.USER_AGENT},
                      follow_redirects=True) as client:
        estado_senado = args.datos.parent / "estado" / "senado.json"
        fuentes = [("boe", lambda: boe.ingest(client, dias=args.dias)),
                   ("moncloa", lambda: moncloa.ingest(client))]
        if config.SENADO_ACTIVO:
            fuentes.append(("senado", lambda: senado.ingest(client, estado_senado)))
        for nombre, obtener in fuentes:
            try:
                items = obtener()
            except Exception:  # una fuente caída no debe tumbar la otra
                fallos += 1
                log.exception("%s: error", nombre)
                continue
            log.info("%s: %d leídos, %d nuevos", nombre, len(items), almacen.guardar(args.datos, items))
    return 1 if fallos == len(fuentes) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
