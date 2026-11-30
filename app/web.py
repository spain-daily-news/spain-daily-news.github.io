import json
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from . import db
from .models import NIVELES

PAGINA = 50
FUENTES = {"boe": "BOE", "moncloa": "Consejo de Ministros"}

@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    yield


app = FastAPI(title="daily-news", docs_url=None, redoc_url=None, lifespan=lifespan)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["json"] = json.loads


def _filtros(fuente: str, nivel: int, q: str, dias: int, offset: int) -> dict:
    return {"fuente": fuente, "nivel": nivel, "q": q.strip(), "dias": dias, "offset": offset}


def _items(f: dict):
    desde = date.today() - timedelta(days=f["dias"]) if f["dias"] else None
    with db.connect() as conn:
        return db.buscar(
            conn, fuente=f["fuente"], nivel_max=f["nivel"], q=f["q"],
            desde=desde, limit=PAGINA, offset=f["offset"],
        )


@app.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    fuente: str = "",
    nivel: int = Query(5, ge=1, le=5),
    q: str = "",
    dias: int = Query(7, ge=0),
):
    f = _filtros(fuente, nivel, q, dias, 0)
    with db.connect() as conn:
        ejecuciones = db.ultimas_ejecuciones(conn)
    return templates.TemplateResponse(request, "index.html", {
        "items": _items(f), "f": f, "pagina": PAGINA,
        "niveles": NIVELES, "fuentes": FUENTES, "ejecuciones": ejecuciones,
    })


@app.get("/feed", response_class=HTMLResponse)
def feed(
    request: Request,
    fuente: str = "",
    nivel: int = Query(5, ge=1, le=5),
    q: str = "",
    dias: int = Query(7, ge=0),
    offset: int = Query(0, ge=0),
):
    """Fragmento HTML para HTMX (filtros y 'cargar más')."""
    f = _filtros(fuente, nivel, q, dias, offset)
    return templates.TemplateResponse(request, "_feed.html", {
        "items": _items(f), "f": f, "pagina": PAGINA,
        "niveles": NIVELES, "fuentes": FUENTES,
    })


@app.get("/healthz", response_class=PlainTextResponse)
def healthz() -> str:
    with db.connect() as conn:
        conn.execute("SELECT 1")
    return "ok"
