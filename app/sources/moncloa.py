"""Resúmenes del Consejo de Ministros (RSS de La Moncloa).

Se usa el feed de resúmenes (tipo=15) porque trae un título descriptivo y un
enlace a la referencia oficial; el de referencias (tipo=16) solo trae
"Referencia del Consejo de Ministros" como título.
"""

import html
import re
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit, urlunsplit

import feedparser
import httpx

from .. import config
from ..models import Item

BASE = "https://www.lamoncloa.gob.es"
ENLACE = re.compile(r"""<a\s[^>]*href=["']([^"']+)["'][^>]*>(.*?)</a>""", re.S | re.I)


def _limpiar_url(url: str) -> str:
    """Quita el ?qfr=N que añade el RSS para que el id sea estable."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def _texto(html_str: str) -> str:
    t = re.sub(r"<br\s*/?>", "\n", html_str or "")
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"[ \t]+", " ", html.unescape(t)).strip()


def _fecha(entry) -> date:
    try:
        return parsedate_to_datetime(entry.get("published", "")).date()
    except (TypeError, ValueError):
        return datetime.now().date()


def parsear_feed(contenido: bytes) -> list[Item]:
    feed = feedparser.parse(contenido)
    items = []
    for e in feed.entries:
        url = _limpiar_url(e.get("link", ""))
        if not url:
            continue
        desc = e.get("description", "")
        # Los enlaces de la descripción apuntan a la referencia oficial y a veces a PDFs de acuerdos
        extra = {}
        for href, texto in ENLACE.findall(desc):
            nombre = _texto(texto)
            if "referencias" in href:
                nombre = "Referencia oficial"
            elif len(nombre) > 60:
                nombre = nombre[:57] + "…"
            extra.setdefault(nombre, urljoin(BASE, html.unescape(href)))
        lineas = [l for l in _texto(ENLACE.sub("", desc)).splitlines() if l.strip()]
        # La primera línea es "La Moncloa, Madrid, <fecha>"
        resumen = " ".join(l for l in lineas if not l.startswith("La Moncloa"))
        resumen = re.sub(r"\s+", " ", resumen).strip(" |")
        items.append(
            Item(
                id=f"moncloa:{url}",
                fuente="moncloa",
                nivel=2,
                fecha=_fecha(e),
                titulo=e.get("title", "").strip(),
                url=url,
                seccion="Consejo de Ministros",
                organismo="Gobierno de España",
                resumen=resumen,
                url_extra=extra,
            )
        )
    return items


def ingest(client: httpx.Client) -> list[Item]:
    r = client.get(config.MONCLOA_RSS)
    r.raise_for_status()
    return parsear_feed(r.content)
