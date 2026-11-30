"""Importa en la base de datos los resúmenes publicados por la tarea programada de Claude Code.

Los lee de la rama claude/resumenes del repo (raw.githubusercontent.com), los vuelve a
validar contra las publicaciones que hay en la base de datos y los guarda.
"""

import logging
from datetime import timedelta

import httpx

from . import config, db
from .formato import validar

log = logging.getLogger("importar")


def importar_dia(conn, fecha: str, datos: dict) -> bool:
    items_db = db.items_del_dia(conn, fecha)
    ids_dia = {r["id"] for r in items_db}
    if not ids_dia:
        return False
    a_resumir = {r["id"] for r in items_db if db.tipo_de(r["fuente"], r["seccion"]) in config.RESUMEN_TIPOS}
    errores, _ = validar(datos, ids_dia, a_resumir)
    if errores:
        # Lo más habitual: la app aún no tiene alguna publicación que el resumen cita.
        # Se importa lo que sí cuadra y el resto se reintenta en la próxima ejecución.
        log.warning("%s: el archivo no cuadra del todo con la base de datos (%s)", fecha, errores[0])
    modelo = datos.get("modelo", "claude-code")
    for item_id, r in (datos.get("items") or {}).items():
        if item_id in ids_dia and isinstance(r, dict) and r.get("relevancia") in {"alta", "media", "baja"}:
            db.guardar_resumen_item(conn, item_id, str(r.get("resumen", "")).strip(),
                                    [p for p in r.get("puntos", []) if isinstance(p, str)][:4],
                                    r["relevancia"], modelo)
    dia = datos.get("dia") or {}
    puntos = []
    for p in dia.get("puntos") or []:
        fuentes = [f for f in p.get("fuentes", []) if f in ids_dia]
        if fuentes and str(p.get("texto", "")).strip():
            puntos.append({"texto": p["texto"].strip(), "fuentes": fuentes})
    if puntos and str(dia.get("titular", "")).strip():
        db.guardar_resumen_dia(conn, fecha, dia["titular"].strip(), puntos, len(ids_dia), modelo)
    return True


def procesar(http: httpx.Client) -> None:
    hoy = config.hoy()
    importados = 0
    for d in range(config.RESUMEN_DIAS):
        fecha = (hoy - timedelta(days=d)).isoformat()
        try:
            r = http.get(config.RESUMENES_REPO_URL.format(fecha=fecha))
        except httpx.HTTPError as e:
            log.warning("No se pudo descargar el resumen del %s: %s", fecha, e)
            continue
        if r.status_code == 404:
            continue
        if r.is_error:
            log.warning("Resumen del %s: HTTP %s", fecha, r.status_code)
            continue
        try:
            datos = r.json()
        except ValueError:
            log.warning("Resumen del %s: JSON inválido", fecha)
            continue
        with db.connect() as conn:
            if importar_dia(conn, fecha, datos):
                importados += 1
    log.info("Resúmenes importados desde el repo: %d días", importados)
