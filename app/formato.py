"""Formato de los archivos de resúmenes que escribe la tarea programada de Claude Code.

resumenes/<AAAA-MM-DD>.json
{
  "fecha": "2026-11-30",
  "ids": ["boe:BOE-A-...", ...],            # todas las publicaciones del día cuando se generó
  "items": {                                 # solo normas y Consejo de Ministros
    "boe:BOE-A-...": {"resumen": "...", "puntos": ["..."], "relevancia": "alta|media|baja"}
  },
  "dia": {"titular": "...", "puntos": [{"texto": "...", "fuentes": ["boe:BOE-A-..."]}]}
}

La misma validación se usa al escribirlos (python -m app.validar) y al importarlos en la app.
"""

RELEVANCIAS = {"alta", "media", "baja"}
MAX_PUNTOS_ITEM = 4
MAX_PALABRAS_RESUMEN = 60
MAX_PALABRAS_TITULAR = 20


def aplicar(datos: dict, ids_dia: set[str]) -> tuple[dict, dict | None]:
    """Se queda solo con lo que cuadra con las publicaciones del día.

    Devuelve ({id: {resumen, puntos, relevancia}}, {titular, puntos} | None). Las citas a ids
    desconocidos se quitan y los puntos sin ninguna cita válida se descartan.
    """
    items = {}
    for item_id, r in (datos.get("items") or {}).items():
        if (item_id in ids_dia and isinstance(r, dict) and r.get("relevancia") in RELEVANCIAS
                and isinstance(r.get("resumen"), str) and r["resumen"].strip()):
            puntos = [p.strip() for p in r.get("puntos") or [] if isinstance(p, str) and p.strip()]
            items[item_id] = {"resumen": r["resumen"].strip(), "puntos": puntos[:MAX_PUNTOS_ITEM],
                              "relevancia": r["relevancia"]}
    dia = datos.get("dia") or {}
    puntos = []
    for p in dia.get("puntos") or []:
        if not isinstance(p, dict):
            continue
        fuentes = [f for f in dict.fromkeys(p.get("fuentes") or []) if f in ids_dia]
        if fuentes and isinstance(p.get("texto"), str) and p["texto"].strip():
            puntos.append({"texto": p["texto"].strip(), "fuentes": fuentes})
    titular = dia.get("titular")
    if puntos and isinstance(titular, str) and titular.strip():
        return items, {"titular": titular.strip(), "puntos": puntos}
    return items, None


def _palabras(s: str) -> int:
    return len(s.split())


def validar(datos: dict, ids_dia: set[str], ids_a_resumir: set[str]) -> tuple[list[str], list[str]]:
    """Devuelve (errores, avisos). Con errores el archivo no se acepta."""
    errores, avisos = [], []
    if not isinstance(datos, dict):
        return ["el archivo no es un objeto JSON"], avisos

    items = datos.get("items")
    if not isinstance(items, dict):
        errores.append('falta "items" (objeto id -> resumen)')
        items = {}
    for item_id, r in items.items():
        p = f'items["{item_id}"]'
        if item_id not in ids_dia:
            errores.append(f"{p}: id que no está entre las publicaciones del día")
            continue
        if not isinstance(r, dict):
            errores.append(f"{p}: debe ser un objeto")
            continue
        resumen = r.get("resumen")
        if not isinstance(resumen, str) or not resumen.strip():
            errores.append(f"{p}.resumen: vacío o no es texto")
        elif _palabras(resumen) > MAX_PALABRAS_RESUMEN:
            errores.append(f"{p}.resumen: {_palabras(resumen)} palabras (máximo {MAX_PALABRAS_RESUMEN})")
        puntos = r.get("puntos")
        if not isinstance(puntos, list) or not all(isinstance(x, str) and x.strip() for x in puntos):
            errores.append(f"{p}.puntos: debe ser una lista de textos no vacíos")
        elif len(puntos) > MAX_PUNTOS_ITEM:
            errores.append(f"{p}.puntos: {len(puntos)} puntos (máximo {MAX_PUNTOS_ITEM})")
        if r.get("relevancia") not in RELEVANCIAS:
            errores.append(f"{p}.relevancia: debe ser alta, media o baja")
    for faltante in sorted(ids_a_resumir - set(items)):
        avisos.append(f"sin resumen individual: {faltante}")

    dia = datos.get("dia")
    if not isinstance(dia, dict):
        errores.append('falta "dia" (titular y puntos del resumen del día)')
        return errores, avisos
    titular = dia.get("titular")
    if not isinstance(titular, str) or not titular.strip():
        errores.append("dia.titular: vacío o no es texto")
    elif _palabras(titular) > MAX_PALABRAS_TITULAR:
        errores.append(f"dia.titular: {_palabras(titular)} palabras (máximo {MAX_PALABRAS_TITULAR})")
    puntos = dia.get("puntos")
    if not isinstance(puntos, list) or not puntos:
        errores.append("dia.puntos: debe ser una lista con al menos un punto")
        return errores, avisos
    if len(puntos) > 6:
        errores.append(f"dia.puntos: {len(puntos)} puntos (máximo 6)")
    for i, punto in enumerate(puntos):
        p = f"dia.puntos[{i}]"
        if not isinstance(punto, dict) or not isinstance(punto.get("texto"), str) or not punto["texto"].strip():
            errores.append(f"{p}.texto: vacío o no es texto")
            continue
        fuentes = punto.get("fuentes")
        if not isinstance(fuentes, list) or not fuentes:
            errores.append(f"{p}.fuentes: debe citar al menos una publicación")
            continue
        for f in fuentes:
            if f not in ids_dia:
                errores.append(f'{p}.fuentes: "{f}" no es un id de las publicaciones del día')
    return errores, avisos
