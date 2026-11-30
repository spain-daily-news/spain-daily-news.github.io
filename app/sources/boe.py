"""Sumario diario del BOE vía la API de datos abiertos.

Doc: https://www.boe.es/datosabiertos/api/api.php
La API devuelve a veces un objeto y a veces una lista para el mismo campo,
por eso todo pasa por `_lista()`.
"""

from datetime import date, timedelta

import httpx

from .. import config
from ..models import Item

API = "https://www.boe.es/datosabiertos/api/boe/sumario/{fecha}"


def _lista(x) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _items_departamento(dep: dict):
    """Un departamento tiene items directos o agrupados en epígrafes."""
    for it in _lista(dep.get("item")):
        yield "", it
    for ep in _lista(dep.get("epigrafe")):
        for it in _lista(ep.get("item")):
            yield ep.get("nombre", ""), it


def parsear_sumario(data: dict, fecha: date, secciones: list[str]) -> list[Item]:
    items = []
    for diario in _lista(data.get("data", {}).get("sumario", {}).get("diario")):
        for sec in _lista(diario.get("seccion")):
            if sec.get("codigo") not in secciones:
                continue
            for dep in _lista(sec.get("departamento")):
                for epigrafe, it in _items_departamento(dep):
                    ident = it.get("identificador")
                    if not ident:
                        continue
                    extra = {}
                    if pdf := (it.get("url_pdf") or {}).get("texto"):
                        extra["PDF"] = pdf
                    items.append(
                        Item(
                            id=f"boe:{ident}",
                            fuente="boe",
                            nivel=1,
                            fecha=fecha,
                            titulo=it.get("titulo", "").strip(),
                            url=it.get("url_html") or f"https://www.boe.es/diario_boe/txt.php?id={ident}",
                            seccion=sec.get("nombre", ""),
                            organismo=" · ".join(p for p in (dep.get("nombre", ""), epigrafe) if p),
                            url_extra=extra,
                        )
                    )
    return items


def obtener(client: httpx.Client, fecha: date) -> list[Item]:
    r = client.get(API.format(fecha=fecha.strftime("%Y%m%d")), headers={"Accept": "application/json"})
    if r.status_code == 404:  # no hay BOE ese día (domingos y algunos festivos)
        return []
    r.raise_for_status()
    return parsear_sumario(r.json(), fecha, config.BOE_SECCIONES)


def ingest(client: httpx.Client, hoy: date | None = None, dias: int | None = None) -> list[Item]:
    hoy = hoy or config.hoy()
    items = []
    for d in range(dias or config.BOE_DIAS_ATRAS):
        items += obtener(client, hoy - timedelta(days=d))
    return items
