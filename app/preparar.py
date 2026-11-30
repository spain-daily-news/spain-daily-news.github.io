"""Prepara el trabajo de la tarea programada de Claude Code (no usa la base de datos).

  python -m app.preparar --resumenes ../rama-resumenes/resumenes --salida trabajo

Para cada uno de los últimos N días con publicaciones, si no hay resumen o han
aparecido publicaciones nuevas desde que se hizo, crea:

  trabajo/<fecha>/items.json      publicaciones del día (+ resúmenes ya existentes)
  trabajo/<fecha>/textos/<n>.txt  texto oficial de cada norma / Consejo de Ministros

y escribe en stdout la lista de fechas pendientes.
"""

import argparse
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx

from . import config, textos
from .models import tipo_de
from .sources import boe, moncloa

log = logging.getLogger("preparar")
MAX_CARACTERES_TEXTO = 60_000  # ~15k tokens; los textos más largos se recortan avisándolo
TIPOS_A_RESUMIR = {"normas", "consejo"}


def publicaciones(client: httpx.Client, fechas: list[date]) -> dict[date, list]:
    por_fecha = {f: boe.obtener(client, f) for f in fechas}
    for it in moncloa.ingest(client):
        if it.fecha in por_fecha:
            por_fecha[it.fecha].append(it)
    return por_fecha


def preparar_dia(client: httpx.Client, fecha: date, items: list, existente: dict | None, salida: Path) -> None:
    dir_dia = salida / fecha.isoformat()
    (dir_dia / "textos").mkdir(parents=True, exist_ok=True)
    previos = (existente or {}).get("items", {})
    lista = []
    for n, it in enumerate(items, 1):
        tipo = tipo_de(it.fuente, it.seccion)
        entrada = {
            "id": it.id, "tipo": tipo, "titulo": it.titulo, "organismo": it.organismo,
            "url": it.url, "resumen_oficial": it.resumen or None,
            "resumir": tipo in TIPOS_A_RESUMIR,
            "resumen_existente": previos.get(it.id),
            "texto": None,
        }
        if entrada["resumir"] and not entrada["resumen_existente"]:
            try:
                texto = textos.obtener(client, {"fuente": it.fuente, "id": it.id, "url": it.url})
            except httpx.HTTPError as e:
                log.warning("Sin texto para %s: %s", it.id, e)
                texto = ""
            if len(texto) > MAX_CARACTERES_TEXTO:
                texto = (texto[:MAX_CARACTERES_TEXTO] + f"\n\n[TEXTO RECORTADO: se incluyen los primeros "
                         f"{MAX_CARACTERES_TEXTO} caracteres de {len(texto)}. Resume solo lo que aparece.]")
            if texto:
                ruta = dir_dia / "textos" / f"{n:03d}.txt"
                ruta.write_text(texto, encoding="utf-8")
                entrada["texto"] = str(ruta)
        lista.append(entrada)
    (dir_dia / "items.json").write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.preparar")
    parser.add_argument("--resumenes", type=Path, required=True, help="carpeta con los <fecha>.json ya publicados")
    parser.add_argument("--salida", type=Path, default=Path("trabajo"))
    parser.add_argument("--dias", type=int, default=3)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)

    hoy = config.hoy()
    fechas = [hoy - timedelta(days=d) for d in range(args.dias)]
    pendientes = []
    with httpx.Client(timeout=config.HTTP_TIMEOUT, headers={"User-Agent": config.USER_AGENT},
                      follow_redirects=True) as client:
        for fecha, items in sorted(publicaciones(client, fechas).items()):
            if not items:
                continue
            archivo = args.resumenes / f"{fecha.isoformat()}.json"
            existente = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else None
            if existente and set(existente.get("ids", [])) == {it.id for it in items}:
                log.info("%s: ya resumido", fecha)
                continue
            preparar_dia(client, fecha, items, existente, args.salida)
            pendientes.append(fecha.isoformat())
            log.info("%s: %d publicaciones preparadas", fecha, len(items))
    print("\n".join(pendientes) if pendientes else "NADA_PENDIENTE")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
