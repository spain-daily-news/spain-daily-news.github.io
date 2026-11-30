import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

# Zona horaria para decidir qué es "hoy" (independiente de la del sistema)
ZONA = ZoneInfo(os.getenv("ZONA_HORARIA", "Europe/Madrid"))


def hoy() -> date:
    return datetime.now(ZONA).date()


# Secciones del sumario del BOE que se consideran "cambios políticos".
#   1  = Disposiciones generales (leyes, reales decretos, órdenes)
#   2A = Nombramientos, situaciones e incidencias
# El resto (oposiciones, subvenciones, anuncios) es ruido para este uso.
BOE_SECCIONES = [s.strip() for s in os.getenv("BOE_SECCIONES", "1,2A").split(",") if s.strip()]

# Días hacia atrás que se revisan en cada ejecución (rellena huecos si una ejecución falla).
BOE_DIAS_ATRAS = int(os.getenv("BOE_DIAS_ATRAS", "3"))

MONCLOA_RSS = os.getenv("MONCLOA_RSS", "https://www.lamoncloa.gob.es/Paginas/rss.aspx?tipo=15")

HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "30"))
USER_AGENT = os.getenv("USER_AGENT", "daily-news/0.1 (lector personal)")

# Senado: desactivado porque su web rechaza (403) las peticiones desde GitHub Actions.
# Activarlo solo si se ejecuta desde un sitio al que el Senado responda.
SENADO_ACTIVO = os.getenv("SENADO_ACTIVO", "false").lower() == "true"

# Legislatura del Senado si no se puede detectar la actual desde su catálogo
SENADO_LEGISLATURA = int(os.getenv("SENADO_LEGISLATURA", "15"))
