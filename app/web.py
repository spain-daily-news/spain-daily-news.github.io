import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import config, db
from .db import ORDENES
from .models import NIVELES
from .presentacion import partir_titulo

BASE = Path(__file__).parent
STATIC = BASE / "static"
PAGINA = 30

# tipo -> (etiqueta, etiqueta corta para los chips)
TIPOS = {
    "normas": ("Normas", "Normas"),
    "nombramientos": ("Nombramientos", "Cargos"),
    "consejo": ("Consejo de Ministros", "Consejo"),
}
# Texto corto de cada nivel para la etiqueta de la tarjeta
NIVEL_CORTO = {1: "En vigor", 2: "Aprobado", 3: "En tramitación", 4: "Anunciado", 5: "Prensa"}
PERIODOS = [(1, "Hoy"), (7, "7 días"), (30, "30 días"), (0, "Todo")]
ORDEN_ETIQUETAS = {"recientes": "↓ Recientes", "antiguas": "↑ Antiguas"}
FUENTES = {"boe": "BOE", "moncloa": "La Moncloa"}

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MINUSCULAS = {"de", "del", "la", "las", "el", "los", "y", "e", "a", "en", "para", "con", "por"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    yield


app = FastAPI(title="daily-news", docs_url=None, redoc_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


# ---------- filtros de plantilla ----------

def fecha_humana(iso: str) -> str:
    d = date.fromisoformat(iso)
    hoy = config.hoy()
    if d == hoy:
        return "Hoy"
    if d == hoy - timedelta(days=1):
        return "Ayer"
    texto = f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"
    if d.year != hoy.year:
        texto += f" de {d.year}"
    return texto.capitalize()


def capitalizar(texto: str) -> str:
    """'MINISTERIO DE HACIENDA' -> 'Ministerio de Hacienda' (solo si viene en mayúsculas)."""
    palabras = texto.split(" ")
    for i, w in enumerate(palabras):
        if w.isupper():
            low = w.lower()
            palabras[i] = low if i and low in MINUSCULAS else low.capitalize()
    return " ".join(palabras)


def hace(iso: str) -> str:
    try:
        t = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    s = (datetime.now(timezone.utc) - t).total_seconds()
    if s < 90:
        return "hace un momento"
    if s < 3600:
        return f"hace {int(s // 60)} min"
    if s < 86400:
        return f"hace {int(s // 3600)} h"
    return f"hace {int(s // 86400)} días"


templates.env.filters.update(json=json.loads, fecha_humana=fecha_humana, capitalizar=capitalizar, hace=hace)
templates.env.globals.update(
    NIVELES=NIVELES, TIPOS=TIPOS, PERIODOS=PERIODOS, FUENTES=FUENTES, tipo_de=db.tipo_de,
    partir_titulo=partir_titulo, NIVEL_CORTO=NIVEL_CORTO, ORDEN_ETIQUETAS=ORDEN_ETIQUETAS,
)


# ---------- páginas ----------

def _filtros(tipo: str, q: str, dias: int, orden: str, offset: int, ultima: str = "") -> dict:
    return {"tipo": tipo if tipo in TIPOS else "", "q": q.strip(), "dias": dias,
            "orden": orden if orden in ORDENES else "recientes", "offset": offset, "ultima": ultima}


def _contexto(f: dict) -> dict:
    """Items de la página y, para cada día que aparece, su resumen IA (si existe)."""
    desde = config.hoy() - timedelta(days=f["dias"] - 1) if f["dias"] else None
    with db.connect() as conn:
        items = db.buscar(conn, tipo=f["tipo"], q=f["q"], desde=desde, orden=f["orden"],
                          limit=PAGINA, offset=f["offset"])
        resumenes = db.resumenes_dias(conn, sorted({it["fecha"] for it in items}))
    # Para enlazar cada punto del resumen del día con su noticia
    titulos = {}
    if resumenes:
        ids = {i for r in resumenes.values() for p in json.loads(r["puntos"]) for i in p["fuentes"]}
        with db.connect() as conn:
            marcas = ",".join("?" * len(ids))
            titulos = {r["id"]: r for r in conn.execute(
                f"SELECT id, titulo, url, fuente FROM items WHERE id IN ({marcas})", list(ids))}
    return {"items": items, "f": f, "pagina": PAGINA, "resumenes": resumenes, "fuentes_resumen": titulos}


def _estado() -> dict:
    with db.connect() as conn:
        ejecuciones = db.ultimas_ejecuciones(conn)
    ultima = max((e["inicio"] for e in ejecuciones), default="")
    return {"ejecuciones": ejecuciones, "ultima": ultima, "ok": all(e["ok"] for e in ejecuciones)}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, tipo: str = "", q: str = "", dias: int = Query(7, ge=0), orden: str = "recientes"):
    f = _filtros(tipo, q, dias, orden, 0)
    ctx = _contexto(f)
    # Los filtros piden "/" con htmx (para que la URL quede compartible) y solo necesitan el feed
    if request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request"):
        return templates.TemplateResponse(request, "_feed.html", ctx, headers={"Vary": "HX-Request"})
    return templates.TemplateResponse(request, "index.html", {**ctx, "estado": _estado()},
                                      headers={"Vary": "HX-Request"})


@app.get("/feed", response_class=HTMLResponse)
def feed(
    request: Request,
    tipo: str = "",
    q: str = "",
    dias: int = Query(7, ge=0),
    orden: str = "recientes",
    offset: int = Query(0, ge=0),
    ultima: str = "",  # última fecha ya pintada, para no repetir la cabecera del día al paginar
):
    """Fragmento HTML para HTMX ('cargar más')."""
    f = _filtros(tipo, q, dias, orden, offset, ultima)
    return templates.TemplateResponse(request, "_feed.html", _contexto(f))


# ---------- PWA ----------

@app.get("/manifest.webmanifest")
def manifest() -> JSONResponse:
    return JSONResponse(
        {
            "name": "Cambios políticos en España",
            "short_name": "Política",
            "description": "Cambios políticos en España desde fuentes oficiales",
            "lang": "es",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f4f5f7",
            "theme_color": "#1f3a5f",
            "icons": [
                {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png"},
                {"src": "/static/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            ],
        },
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
def service_worker() -> FileResponse:
    # Servido desde la raíz para que su scope cubra toda la app
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    with db.connect() as conn:
        conn.execute("SELECT 1")
    return "ok"
