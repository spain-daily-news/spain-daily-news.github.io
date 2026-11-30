"""Resúmenes con la API de Claude: uno por noticia y uno por día.

Reglas para que sean fiables:
  - El modelo solo ve el texto oficial descargado; se le pide no añadir nada externo.
  - La salida es JSON con esquema fijo (structured outputs).
  - Cada punto del resumen del día debe citar ids de noticias de ese día; los puntos
    sin una cita válida se descartan antes de guardarlos.

Uso manual: python -m app.resumen
"""

import json
import logging
from datetime import timedelta

import anthropic
import httpx

from . import config, db, textos

log = logging.getLogger("resumen")

MAX_INTENTOS = 3
# Modelos que aceptan el reintento automático en otro modelo si el primero rechaza la petición
MODELOS_CON_FALLBACK = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}

SISTEMA_ITEM = """Eres un analista que explica a un ciudadano informado los cambios políticos y normativos de España.

Recibirás el texto oficial de una disposición del BOE o de un resumen del Consejo de Ministros. Tu tarea es resumirlo.

Reglas:
- Usa solo la información del texto proporcionado. No añadas contexto externo, antecedentes ni valoraciones propias.
- Si algo no aparece en el texto (fechas, cifras, a quién afecta), no lo supongas.
- Tono neutral. Si el texto incluye valoraciones o declaraciones de políticos, atribúyelas ("según el Gobierno…") en lugar de presentarlas como hechos.
- Español claro, sin jerga jurídica innecesaria.

Campos:
- resumen: una o dos frases (máximo 45 palabras) que digan qué cambia y a quién afecta.
- puntos: de 0 a 4 datos concretos y útiles (cifras, plazos, entrada en vigor, quién queda afectado). Lista vacía si el texto es un trámite sin más detalle.
- relevancia: "alta" si afecta a muchas personas o cambia reglas importantes (impuestos, derechos, prestaciones, leyes); "media" si tiene efecto real pero acotado a un sector; "baja" si es un trámite administrativo u organizativo."""

ESQUEMA_ITEM = {
    "type": "object",
    "properties": {
        "resumen": {"type": "string"},
        "puntos": {"type": "array", "items": {"type": "string"}},
        "relevancia": {"type": "string", "enum": ["alta", "media", "baja"]},
    },
    "required": ["resumen", "puntos", "relevancia"],
    "additionalProperties": False,
}

SISTEMA_DIA = """Eres un analista que prepara el resumen diario de cambios políticos y normativos de España para un ciudadano informado.

Recibirás la lista de publicaciones oficiales de un día (BOE y Consejo de Ministros), cada una con su id, tipo, título y, si existe, un resumen.

Reglas:
- Usa solo la información de la lista. No añadas contexto externo ni valoraciones.
- Tono neutral; atribuye las valoraciones a quien las hace.
- Prioriza lo que afecta a más gente (relevancia alta). Agrupa los nombramientos y ceses en un solo punto salvo que alguno sea un cargo de primer nivel (ministros, secretarios de Estado, embajadores, altos tribunales).
- Cada punto debe citar en "fuentes" los ids exactos de las publicaciones en las que se basa, copiados tal cual de la lista.

Campos:
- titular: una frase de máximo 15 palabras con lo más importante del día.
- puntos: de 2 a 6 puntos, cada uno con "texto" (una o dos frases) y "fuentes" (lista de ids)."""

ESQUEMA_DIA = {
    "type": "object",
    "properties": {
        "titular": {"type": "string"},
        "puntos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "fuentes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["texto", "fuentes"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["titular", "puntos"],
    "additionalProperties": False,
}


class ErrorResumen(Exception):
    pass


def _llamar(client: anthropic.Anthropic, modelo: str, effort: str, sistema: str,
            contenido: str, esquema: dict, max_tokens: int) -> tuple[dict, str]:
    """Devuelve (json validado por el esquema, modelo que respondió)."""
    kwargs = {
        "model": modelo,
        "max_tokens": max_tokens,
        "system": sistema,
        "messages": [{"role": "user", "content": contenido}],
        "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": esquema}},
    }
    if modelo in MODELOS_CON_FALLBACK:
        # Si el modelo rechaza la petición, la API la repite en un modelo alternativo
        kwargs["betas"] = ["server-side-fallback-2026-07-01"]
        kwargs["fallbacks"] = "default"
    resp = client.beta.messages.create(**kwargs)
    if resp.stop_reason == "refusal":
        raise ErrorResumen(f"rechazado ({getattr(resp.stop_details, 'category', None)})")
    if resp.stop_reason == "max_tokens":
        raise ErrorResumen("respuesta cortada por max_tokens")
    texto = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(texto), resp.model
    except json.JSONDecodeError as e:
        raise ErrorResumen(f"JSON inválido: {e}") from e


def _recortar(texto: str) -> str:
    if len(texto) <= config.RESUMEN_MAX_CARACTERES:
        return texto
    log.warning("Texto de %d caracteres recortado a %d", len(texto), config.RESUMEN_MAX_CARACTERES)
    return (
        texto[: config.RESUMEN_MAX_CARACTERES]
        + f"\n\n[Texto recortado: se incluyen los primeros {config.RESUMEN_MAX_CARACTERES} "
        f"caracteres de {len(texto)}. Resume solo lo que aparece arriba.]"
    )


def resumir_item(client: anthropic.Anthropic, item, texto: str) -> tuple[dict, str]:
    contenido = (
        f"Título oficial: {item['titulo']}\n"
        f"Organismo: {item['organismo']}\n"
        f"Fecha de publicación: {item['fecha']}\n\n"
        f"<texto_oficial>\n{_recortar(texto)}\n</texto_oficial>"
    )
    datos, modelo = _llamar(client, config.RESUMEN_MODELO, "low", SISTEMA_ITEM, contenido, ESQUEMA_ITEM, 8000)
    datos["puntos"] = [p.strip() for p in datos["puntos"] if p.strip()][:4]
    return datos, modelo


def resumir_dia(client: anthropic.Anthropic, fecha: str, items) -> tuple[dict, str]:
    lineas = []
    for it in items:
        tipo = db.tipo_de(it["fuente"], it["seccion"])
        linea = f"- id: {it['id']} | tipo: {tipo} | título: {it['titulo']}"
        if it["organismo"]:
            linea += f" | organismo: {it['organismo']}"
        resumen = it["ia_resumen"] or it["resumen"]
        if resumen:
            linea += f" | resumen: {resumen}"
        if it["ia_relevancia"]:
            linea += f" | relevancia: {it['ia_relevancia']}"
        lineas.append(linea)
    contenido = f"Publicaciones del {fecha}:\n\n" + "\n".join(lineas)
    datos, modelo = _llamar(client, config.RESUMEN_DIA_MODELO, "medium", SISTEMA_DIA, contenido, ESQUEMA_DIA, 16000)
    return validar_resumen_dia(datos, {it["id"] for it in items}), modelo


def validar_resumen_dia(datos: dict, ids_validos: set[str]) -> dict:
    """Quita citas inventadas y descarta los puntos que se quedan sin ninguna fuente real."""
    puntos = []
    for p in datos.get("puntos", []):
        fuentes = [f for f in dict.fromkeys(p.get("fuentes", [])) if f in ids_validos]
        if fuentes and p.get("texto", "").strip():
            puntos.append({"texto": p["texto"].strip(), "fuentes": fuentes})
        else:
            log.warning("Punto descartado por no citar fuentes válidas: %s", p)
    return {"titular": datos.get("titular", "").strip(), "puntos": puntos}


def procesar(http: httpx.Client) -> None:
    if not config.resumenes_activos():
        log.info("Resúmenes desactivados (sin credenciales de la API de Claude o RESUMENES=off)")
        return
    client = anthropic.Anthropic(max_retries=3)
    desde = config.hoy() - timedelta(days=config.RESUMEN_DIAS - 1)
    condicion = " OR ".join(f"({db.TIPOS_SQL[t]})" for t in config.RESUMEN_TIPOS if t in db.TIPOS_SQL) or "0"

    # 1) Resumen de cada noticia
    with db.connect() as conn:
        pendientes = db.pendientes_de_resumir(conn, desde, condicion, MAX_INTENTOS, config.RESUMEN_MAX_POR_EJECUCION)
    hechos = 0
    for item in pendientes:
        try:
            texto = textos.obtener(http, item)
            if not texto:
                raise ErrorResumen("no se encontró el texto oficial")
            datos, modelo = resumir_item(client, item, texto)
        except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
            log.warning("API no disponible (%s); se reintenta en la próxima ejecución", type(e).__name__)
            return
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            log.error("Credenciales de la API de Claude no válidas: %s", e)
            return
        except (ErrorResumen, anthropic.APIStatusError, httpx.HTTPError, ValueError) as e:
            log.warning("No se pudo resumir %s: %s", item["id"], e)
            with db.connect() as conn:
                db.fallo_resumen_item(conn, item["id"])
            continue
        with db.connect() as conn:
            db.guardar_resumen_item(conn, item["id"], datos["resumen"], datos["puntos"], datos["relevancia"], modelo)
        hechos += 1
    log.info("Resúmenes de noticias: %d hechos, %d pendientes al empezar", hechos, len(pendientes))

    # 2) Resumen del día: solo si no existe o han llegado noticias nuevas, y cuando ya no
    #    quedan noticias de ese día esperando su propio resumen
    with db.connect() as conn:
        dias = db.dias_con_items(conn, desde)
        quedan = {r["fecha"] for r in db.pendientes_de_resumir(conn, desde, condicion, MAX_INTENTOS, 10_000)}
    for d in dias:
        if d["n"] == d["n_resumen"] or d["fecha"] in quedan:
            continue
        with db.connect() as conn:
            items = db.items_del_dia(conn, d["fecha"])
        try:
            datos, modelo = resumir_dia(client, d["fecha"], items)
        except (anthropic.APIError, ErrorResumen) as e:
            log.warning("No se pudo generar el resumen del %s: %s", d["fecha"], e)
            continue
        if not datos["puntos"]:
            log.warning("Resumen del %s sin puntos válidos; no se guarda", d["fecha"])
            continue
        with db.connect() as conn:
            db.guardar_resumen_dia(conn, d["fecha"], datos["titular"], datos["puntos"], len(items), modelo)
        log.info("Resumen del día %s generado (%d puntos)", d["fecha"], len(datos["puntos"]))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init()
    with httpx.Client(timeout=config.HTTP_TIMEOUT, headers={"User-Agent": config.USER_AGENT},
                      follow_redirects=True) as http:
        procesar(http)
