"""Descarga el texto completo de una noticia para poder resumirla."""

import html
import re
import xml.etree.ElementTree as ET

import httpx

BOE_XML = "https://www.boe.es/diario_boe/xml.php?id={ident}"
# Contenido principal de las páginas de La Moncloa (SharePoint)
_MONCLOA_INICIO = re.compile(r'<div[^>]+id="[^"]*_MainContent"', re.I)
_MONCLOA_FIN = re.compile(r'<div[^>]+id="[^"]*_div_column_right"', re.I)


def limpiar_html(fragmento: str) -> str:
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", fragmento, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>|</(p|li|h\d|div|tr)>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\xa0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def texto_boe(xml: bytes) -> str:
    raiz = ET.fromstring(xml)
    nodo = raiz.find("texto")
    if nodo is None:
        return ""
    return limpiar_html(ET.tostring(nodo, encoding="unicode"))


def texto_moncloa(pagina: str) -> str:
    ini = _MONCLOA_INICIO.search(pagina)
    if not ini:
        return ""
    fin = _MONCLOA_FIN.search(pagina, ini.end())
    return limpiar_html(pagina[ini.start(): fin.start() if fin else None])


def obtener(client: httpx.Client, item) -> str:
    """Texto completo de un item de la base de datos ("" si no se puede obtener)."""
    if item["fuente"] == "boe":
        ident = item["id"].removeprefix("boe:")
        r = client.get(BOE_XML.format(ident=ident))
        r.raise_for_status()
        return texto_boe(r.content)
    if item["fuente"] == "moncloa":
        r = client.get(item["url"])
        r.raise_for_status()
        return texto_moncloa(r.text)
    return ""
