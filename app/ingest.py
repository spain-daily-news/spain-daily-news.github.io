"""Punto de entrada del CronJob.

  python -m app.ingest                 # todas las fuentes + resúmenes IA
  python -m app.ingest boe             # solo una fuente
  python -m app.ingest --dias 30       # carga inicial: revisa 30 días de BOE
  python -m app.ingest --sin-resumenes
"""

import argparse
import logging
import sys
from datetime import datetime, timezone

import httpx

from . import config, db, importar, notify, resumen
from .sources import FUENTES, boe

log = logging.getLogger("ingest")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingest")
    parser.add_argument("fuentes", nargs="*", help=f"por defecto todas: {', '.join(FUENTES)}")
    parser.add_argument("--dias", type=int, help="días hacia atrás que se revisan en el BOE")
    parser.add_argument("--sin-resumenes", action="store_true")
    args = parser.parse_args(argv)
    if desconocidas := set(args.fuentes) - set(FUENTES):
        parser.error(f"fuentes desconocidas: {', '.join(sorted(desconocidas))}")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init()
    nombres = args.fuentes or list(FUENTES)
    fallos = 0
    todos_nuevos = []
    with httpx.Client(
        timeout=config.HTTP_TIMEOUT,
        headers={"User-Agent": config.USER_AGENT},
        follow_redirects=True,
    ) as client:
        for nombre in nombres:
            inicio = datetime.now(timezone.utc).isoformat(timespec="seconds")
            try:
                if nombre == "boe" and args.dias:
                    items = boe.ingest(client, dias=args.dias)
                else:
                    items = FUENTES[nombre](client)
                with db.connect() as conn:
                    nuevos = db.guardar(conn, items)
                    db.registrar_ejecucion(conn, nombre, inicio, True, len(nuevos))
                log.info("%s: %d leídos, %d nuevos", nombre, len(items), len(nuevos))
                todos_nuevos += nuevos
            except Exception as e:  # una fuente caída no debe tumbar las demás
                fallos += 1
                log.exception("%s: error", nombre)
                with db.connect() as conn:
                    db.registrar_ejecucion(conn, nombre, inicio, False, 0, repr(e))
        if not args.sin_resumenes:
            try:
                modo = config.modo_resumenes()
                if modo == "api":
                    resumen.procesar(client)
                elif modo == "repo":
                    importar.procesar(client)
            except Exception:
                log.exception("Error con los resúmenes")
        try:
            notify.telegram(client, todos_nuevos)
        except Exception:
            log.exception("Error enviando a Telegram")
    # Código de salida != 0 solo si fallan todas, para que el Job quede marcado como fallido
    return 1 if fallos == len(nombres) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
