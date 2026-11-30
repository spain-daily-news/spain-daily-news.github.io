"""Historial de publicaciones: un JSON por día (datos/<AAAA-MM-DD>.json en la rama `datos`)."""

import json
from pathlib import Path

from .models import Item


def leer_dia(directorio: Path, fecha: str) -> list[Item]:
    ruta = directorio / f"{fecha}.json"
    if not ruta.exists():
        return []
    return [Item.de_dict(d) for d in json.loads(ruta.read_text(encoding="utf-8"))["items"]]


def guardar(directorio: Path, items: list[Item]) -> int:
    """Añade los items a su día (sin duplicar por id). Devuelve cuántos son nuevos."""
    directorio.mkdir(parents=True, exist_ok=True)
    por_fecha: dict[str, list[Item]] = {}
    for it in items:
        por_fecha.setdefault(it.fecha.isoformat(), []).append(it)
    nuevos = 0
    for fecha, del_dia in por_fecha.items():
        existentes = leer_dia(directorio, fecha)
        ids = {it.id for it in existentes}
        anadir = [it for it in del_dia if it.id not in ids and not ids.add(it.id)]
        if not anadir:
            continue
        nuevos += len(anadir)
        todos = sorted(existentes + anadir, key=lambda it: it.id)
        (directorio / f"{fecha}.json").write_text(
            json.dumps({"fecha": fecha, "items": [it.a_dict() for it in todos]}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
    return nuevos


def todos(directorio: Path) -> dict[str, list[Item]]:
    return {r.stem: leer_dia(directorio, r.stem) for r in sorted(directorio.glob("*.json"))}
