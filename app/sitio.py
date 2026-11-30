"""Genera la web estática para GitHub Pages.

  python -m app.sitio --datos ../rama-datos/datos --resumenes ../rama-resumenes/resumenes --salida _site

Produce index.html, noticias.json (lo que pinta app.js), manifest, service worker y estáticos.
Todas las rutas son relativas para que funcione tanto en usuario.github.io/daily-news/ como
en un dominio propio.
"""

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import almacen, config, formato
from .models import NIVELES, tipo_de
from .presentacion import capitalizar, partir_titulo

log = logging.getLogger("sitio")
BASE = Path(__file__).parent
DIAS_PUBLICADOS = 365  # historial que se incluye en noticias.json
FUENTES = {"boe": "BOE", "moncloa": "La Moncloa", "senado": "Senado"}

MANIFEST = {
    "name": "Noticias",
    "short_name": "Noticias",
    "description": "Cambios políticos en España desde fuentes oficiales",
    "lang": "es",
    "start_url": "./",
    "scope": "./",
    "display": "standalone",
    "background_color": "#f4f5f7",
    "theme_color": "#1f3a5f",
    "icons": [
        {"src": "static/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "static/icon-512.png", "sizes": "512x512", "type": "image/png"},
        {"src": "static/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


def _leer_resumen(directorio: Path | None, fecha: str) -> dict:
    if not directorio:
        return {}
    ruta = directorio / f"{fecha}.json"
    if not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        log.warning("Resumen del %s con JSON inválido; se ignora", fecha)
        return {}


def construir_datos(datos_dir: Path, resumenes_dir: Path | None, hoy: str) -> dict:
    limite = (datetime.fromisoformat(hoy) - timedelta(days=DIAS_PUBLICADOS)).date().isoformat()
    items, dias = [], {}
    for fecha, del_dia in almacen.todos(datos_dir).items():
        if fecha < limite or not del_dia:
            continue
        por_id = {it.id: it for it in del_dia}
        ia_items, ia_dia = formato.aplicar(_leer_resumen(resumenes_dir, fecha), set(por_id))
        for it in del_dia:
            titular, ref = partir_titulo(it.titulo) if it.fuente == "boe" else (it.titulo, "")
            items.append({
                "id": it.id, "fecha": fecha, "tipo": tipo_de(it.fuente, it.seccion), "fuente": it.fuente,
                "nivel": it.nivel, "titular": titular, "ref": ref, "titulo": it.titulo,
                "org": capitalizar(it.organismo) if it.fuente != "moncloa" else "",
                "url": it.url, "extra": it.url_extra, "resumen": it.resumen, "ia": ia_items.get(it.id),
            })
        if ia_dia:
            dias[fecha] = {
                "titular": ia_dia["titular"],
                "puntos": [{"texto": p["texto"], "fuentes": [
                    {"url": por_id[f].url, "titulo": por_id[f].titulo, "fuente": FUENTES.get(por_id[f].fuente, "")}
                    for f in p["fuentes"]]} for p in ia_dia["puntos"]],
            }
    return {
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "niveles": NIVELES,
        "items": items,
        "dias": dias,
    }


def generar(datos_dir: Path, resumenes_dir: Path | None, salida: Path) -> dict:
    if salida.exists():
        shutil.rmtree(salida)
    shutil.copytree(BASE / "static", salida / "static")
    shutil.move(salida / "static" / "sw.js", salida / "sw.js")  # en la raíz para cubrir todo el sitio
    datos = construir_datos(datos_dir, resumenes_dir, config.hoy().isoformat())
    (salida / "noticias.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (salida / "manifest.webmanifest").write_text(json.dumps(MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
    env = Environment(loader=FileSystemLoader(BASE / "templates"), autoescape=select_autoescape())
    (salida / "index.html").write_text(env.get_template("index.html").render(), encoding="utf-8")
    (salida / ".nojekyll").write_text("")
    log.info("Sitio generado en %s: %d publicaciones, %d resúmenes del día",
             salida, len(datos["items"]), len(datos["dias"]))
    return datos


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.sitio")
    parser.add_argument("--datos", type=Path, required=True)
    parser.add_argument("--resumenes", type=Path)
    parser.add_argument("--salida", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    generar(args.datos, args.resumenes, args.salida)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
