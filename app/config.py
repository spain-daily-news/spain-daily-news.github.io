import os
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", "data/daily-news.db"))

# Secciones del sumario del BOE que se consideran "cambios políticos".
#   1  = Disposiciones generales (leyes, reales decretos, órdenes)
#   2A = Nombramientos, situaciones e incidencias
# El resto (oposiciones, subvenciones, anuncios) es ruido para este uso.
BOE_SECCIONES = [s.strip() for s in os.getenv("BOE_SECCIONES", "1,2A").split(",") if s.strip()]

# Días hacia atrás que se revisan en cada ejecución (rellena huecos si una ejecución falla).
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
