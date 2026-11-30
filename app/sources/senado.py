"""Tramitación parlamentaria desde los datos abiertos del Senado.

Diseñado para hacer muy pocas peticiones (el Senado limita las ráfagas):

  - La lista de iniciativas (1 petición) trae, para cada una, sus votaciones y enmiendas.
    Con eso se detectan iniciativas nuevas y avances sin pedir nada más.
  - Solo de las que han cambiado se pide el detalle (como mucho MAX_DETALLES por ejecución,
    con PAUSA entre peticiones). El detalle trae la situación y los boletines de ambas cámaras
    (bolCamara C = Congreso, S = Senado). Si no llega, se usa lo que dice la lista.
  - La primera vez solo se guarda la foto inicial, sin publicar ni pedir detalles.

Doc: https://www.senado.es/web/relacionesciudadanos/datosabiertos/catalogodatos/index.html
"""

import hashlib
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import httpx

from .. import config
from ..models import Item

log = logging.getLogger("senado")

BASE = "https://www.senado.es"
CATALOGO = BASE + "/web/relacionesciudadanos/datosabiertos/catalogodatos/iniciativas/index.html"
LISTA = BASE + "/web/ficopendataservlet?tipoFich=9&legis={legis}"
MAX_DETALLES = 10
PAUSA = 2.0  # segundos entre peticiones de detalle
MESES = {"ENE": 1, "FEB": 2, "MAR": 3, "ABR": 4, "MAY": 5, "JUN": 6,
         "JUL": 7, "AGO": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DIC": 12}
CAMARAS = {"C": "Congreso", "S": "Senado"}


def _fecha(texto: str | None) -> date | None:
    """'28-NOV-2024' -> date(2024, 11, 28)"""
    m = re.match(r"\s*(\d{1,2})-([A-Z]{3})-(\d{4})", texto or "")
    if not m or m[2] not in MESES:
        return None
    return date(int(m[3]), MESES[m[2]], int(m[1]))


def _txt(nodo, ruta: str) -> str:
    return (nodo.findtext(ruta) or "").strip()


def _limpiar_titulo(titulo: str) -> str:
    return re.sub(r"\s*\(\d{3}/\d{6}\)\s*$", "", titulo).strip()


def legislatura_actual(client: httpx.Client) -> int:
    """La legislatura más alta del desplegable del catálogo (cambia sola al empezar una nueva)."""
    try:
        r = client.get(CATALOGO)
        r.raise_for_status()
        valores = [int(v) for v in re.findall(r'<option value="(\d+)"', r.text)]
        if valores:
            return max(valores)
    except httpx.HTTPError as e:
        log.warning("No se pudo leer el catálogo del Senado (%s); se usa la legislatura configurada", e)
    return config.SENADO_LEGISLATURA


def parsear_lista(xml: bytes) -> list[dict]:
    raiz = ET.fromstring(xml)
    lista = []
    for ini in raiz.iter("iniciativa"):
        url_detalle = _txt(ini, "fichero/fichUrl")
        votaciones = [_txt(v, "tituloVotacion") for v in ini.iter("votacion")]
        enmiendas = ini.find("listaEnmiendas") is not None
        titulo = _txt(ini, "titulo")
        lista.append({
            "numero": f"{_txt(ini, 'tipoExpediente')}/{_txt(ini, 'numeroExpediente')}",
            "titulo": titulo,
            "url": BASE + _txt(ini, "urlPagina"),
            "detalle": (url_detalle if url_detalle.startswith("http") else BASE + url_detalle) if url_detalle else "",
            "votaciones": votaciones,
            "enmiendas": enmiendas,
            "huella": hashlib.sha1(json.dumps([titulo, votaciones, enmiendas]).encode()).hexdigest()[:10],
        })
    return lista


def parsear_detalle(xml: bytes) -> dict | None:
    """None si el Senado no tiene detalle (responde 'null' o algo que no es XML)."""
    try:
        raiz = ET.fromstring(xml)
    except ET.ParseError:
        return None
    cab = raiz.find("datosCabecera")
    if cab is None:
        return None
    boletines = []
    for b in raiz.iter("boletin"):
        f = _fecha(b.findtext("bolFecha"))
        if f:
            boletines.append({
                "fecha": f, "camara": CAMARAS.get(_txt(b, "bolCamara"), _txt(b, "bolCamara")),
                "numero": _txt(b, "bolNumero"), "descripcion": _txt(b, "bolDescripcion"),
                "url": _txt(b, "bolURL"),
            })
    boletines.sort(key=lambda b: b["fecha"])
    return {
        "titulo": _txt(cab, "titulo"),
        "situacion": _txt(cab, "situacion"),
        "tipo": _txt(cab, "tipo").rstrip("."),
        "organo": _txt(cab, "organosCompetentes/organoCompetente"),
        "autor": _txt(cab, "autores/autor/autorTratam").capitalize(),
        "ultimo": boletines[-1] if boletines else None,
    }


def novedad_segun_lista(ini: dict, previa: dict | None) -> str:
    """Qué ha cambiado, mirando solo la lista."""
    if previa is None:
        return "Nueva iniciativa en las Cortes."
    nuevas = [v for v in ini["votaciones"] if v not in previa.get("votaciones", [])]
    if nuevas:
        return f"Nueva votación en el Senado: {nuevas[-1]}."
    if ini["enmiendas"] and not previa.get("enmiendas"):
        return "Se han presentado enmiendas o propuestas de veto en el Senado."
    return "Ha cambiado su tramitación en el Senado."


def a_item(ini: dict, det: dict | None, novedad: str, hoy: date) -> Item:
    u = (det or {}).get("ultimo")
    partes = []
    if det and det["situacion"]:
        partes.append(det["situacion"] + ".")
    if u:
        partes.append(f"Último trámite: {u['descripcion']} ({u['camara']}, {u['fecha']:%d/%m/%Y}).")
    else:
        partes.append(novedad)
    return Item(
        id=f"senado:{ini['numero']}:{ini['huella']}",
        fuente="senado",
        nivel=3,
        # La fecha es la del día en que se detecta el cambio: es cuando aparece en los datos
        fecha=hoy,
        titulo=_limpiar_titulo((det or {}).get("titulo") or ini["titulo"]),
        url=ini["url"],
        seccion=(det or {}).get("tipo") or "Iniciativa legislativa",
        organismo=(det or {}).get("organo") or (det or {}).get("autor") or "",
        resumen=" ".join(partes),
        url_extra={"Boletín": u["url"]} if u and u["url"] else {},
    )


def ingest(client: httpx.Client, ruta_estado: Path, hoy: date | None = None) -> list[Item]:
    hoy = hoy or config.hoy()
    legis = legislatura_actual(client)
    estado = json.loads(ruta_estado.read_text(encoding="utf-8")) if ruta_estado.exists() else {}
    primera_vez = not estado
    conocidas = estado.get(str(legis), {})

    r = client.get(LISTA.format(legis=legis))
    r.raise_for_status()
    iniciativas = parsear_lista(r.content)

    items, detalles_pedidos = [], 0
    for ini in iniciativas:
        previa = conocidas.get(ini["numero"])
        conocidas[ini["numero"]] = {k: ini[k] for k in ("huella", "votaciones", "enmiendas")}
        if primera_vez or (previa and previa.get("huella") == ini["huella"]):
            continue
        det = None
        if ini["detalle"] and detalles_pedidos < MAX_DETALLES:
            if detalles_pedidos:
                time.sleep(PAUSA)
            detalles_pedidos += 1
            try:
                rd = client.get(ini["detalle"])
                rd.raise_for_status()
                det = parsear_detalle(rd.content)
            except httpx.HTTPError as e:
                log.warning("Detalle de %s no disponible: %s", ini["numero"], e)
        items.append(a_item(ini, det, novedad_segun_lista(ini, previa), hoy))

    estado[str(legis)] = conocidas
    ruta_estado.parent.mkdir(parents=True, exist_ok=True)
    ruta_estado.write_text(json.dumps(estado, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    log.info("Senado (legislatura %s): %d iniciativas, %d novedades, %d detalles pedidos%s",
             legis, len(iniciativas), len(items), detalles_pedidos, " (foto inicial)" if primera_vez else "")
    return items
