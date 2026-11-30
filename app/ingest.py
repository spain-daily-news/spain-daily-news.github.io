"""Punto de entrada del CronJob: python -m app.ingest [fuente ...]"""

import logging
import sys
from datetime import datetime, timezone

import httpx

from . import config, db, notify
from .sources import FUENTES

log = logging.getLogger("ingest")


def main(nombres: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init()
    nombres = nombres or list(FUENTES)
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
        try:
            notify.telegram(client, todos_nuevos)
        except Exception:
            log.exception("Error enviando a Telegram")
    # Código de salida != 0 solo si fallan todas, para que el Job quede marcado como fallido
    return 1 if fallos == len(nombres) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
