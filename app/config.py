import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DB_PATH = Path(os.getenv("DB_PATH", "data/daily-news.db"))

# Zona horaria para decidir qué es "hoy" (independiente de la del contenedor)
ZONA = ZoneInfo(os.getenv("ZONA_HORARIA", "Europe/Madrid"))


def hoy() -> date:
    return datetime.now(ZONA).date()


# Secciones del sumario del BOE que se consideran "cambios políticos".
#   1  = Disposiciones generales (leyes, reales decretos, órdenes)
#   2A = Nombramientos, situaciones e incidencias
# El resto (oposiciones, subvenciones, anuncios) es ruido para este uso.
BOE_SECCIONES = [s.strip() for s in os.getenv("BOE_SECCIONES", "1,2A").split(",") if s.strip()]

# Días hacia atrás que se revisan en cada ejecución (rellena huecos si una ejecución falla).
# Para cargar historial: python -m app.ingest --dias 30
BOE_DIAS_ATRAS = int(os.getenv("BOE_DIAS_ATRAS", "3"))

MONCLOA_RSS = os.getenv(
    "MONCLOA_RSS", "https://www.lamoncloa.gob.es/Paginas/rss.aspx?tipo=15"
)

HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "30"))
USER_AGENT = os.getenv("USER_AGENT", "daily-news/0.1 (lector personal)")

# Notificaciones opcionales por Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
# Solo se notifican elementos con nivel <= este valor
TELEGRAM_NIVEL_MAX = int(os.getenv("TELEGRAM_NIVEL_MAX", "2"))

# ---------- Resúmenes con IA (se activan si hay credenciales de la API de Claude) ----------
RESUMENES = os.getenv("RESUMENES", "auto")  # auto | on | off
RESUMEN_MODELO = os.getenv("RESUMEN_MODELO", "claude-haiku-5-5")  # resumen de cada noticia
RESUMEN_DIA_MODELO = os.getenv("RESUMEN_DIA_MODELO", "claude-opus-5-5")  # resumen del día
# Qué tipos se resumen uno a uno (los nombramientos se entienden con el título)
RESUMEN_TIPOS = [t.strip() for t in os.getenv("RESUMEN_TIPOS", "normas,consejo").split(",") if t.strip()]
RESUMEN_DIAS = int(os.getenv("RESUMEN_DIAS", "3"))  # solo se resume lo de los últimos N días
RESUMEN_MAX_POR_EJECUCION = int(os.getenv("RESUMEN_MAX_POR_EJECUCION", "50"))  # tope de coste por ejecución
RESUMEN_MAX_CARACTERES = int(os.getenv("RESUMEN_MAX_CARACTERES", "300000"))  # ~75k tokens por documento


def resumenes_activos() -> bool:
    if RESUMENES == "off":
        return False
    if RESUMENES == "on":
        return True
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
