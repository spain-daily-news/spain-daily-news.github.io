"""Valida un archivo de resúmenes antes de publicarlo.

  python -m app.validar ../rama-resumenes/resumenes/2026-11-30.json trabajo/2026-11-30/items.json

Además de validar, rellena "fecha" e "ids" a partir de items.json, para que el
agente no tenga que copiarlos a mano. Sale con código 1 si hay errores.
"""

import json
import sys
from pathlib import Path

from .formato import validar


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    archivo, ruta_items = Path(argv[0]), Path(argv[1])
    items = json.loads(ruta_items.read_text(encoding="utf-8"))
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: no se puede leer {archivo}: {e}")
        return 1
    ids_dia = {i["id"] for i in items}
    errores, avisos = validar(datos, ids_dia, {i["id"] for i in items if i["resumir"]})
    for a in avisos:
        print(f"AVISO: {a}")
    for e in errores:
        print(f"ERROR: {e}")
    if errores:
        return 1
    datos["fecha"] = ruta_items.parent.name
    datos["ids"] = sorted(ids_dia)
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"OK: {archivo}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
