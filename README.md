# daily-news

Feed personal de cambios políticos en España, solo de fuentes oficiales. Cada entrada enlaza a su documento original.

| Fuente | Qué recoge | Nivel |
|---|---|---|
| BOE (API datos abiertos) | Secciones 1 (disposiciones generales) y 2A (nombramientos) | ✅ 1 · Publicado |
| La Moncloa (RSS resúmenes Consejo de Ministros) | Lo aprobado cada semana, con enlace a la referencia oficial | 🟢 2 · Aprobado |

## Estructura

```
app/
  sources/      un módulo por fuente → list[Item]
  ingest.py     CronJob: python -m app.ingest [fuente ...]
  web.py        FastAPI + Jinja2 + HTMX
  notify.py     aviso opcional por Telegram
  db.py         SQLite (WAL)
```

El chart de Helm está en `homelab-charts/charts/daily-news`.

## Desarrollo

```sh
make venv      # crea .venv con dependencias
make test
make ingest    # descarga a data/daily-news.db
make web       # http://localhost:8000
```

## Despliegue

Cada push a `main` pasa los tests y publica `ghcr.io/r-dvl/daily-news:latest` y `:sha-<commit>`
(workflow `.github/workflows/docker-publish.yml`). Para publicar a mano: `docker login ghcr.io && make push`.

```sh
helm upgrade --install daily-news my-homelab-charts/daily-news -n daily-news --create-namespace
kubectl -n daily-news create job --from=cronjob/daily-news-ingest primera-carga
```

Para cargar historial del BOE (por ejemplo, 30 días):

```sh
kubectl -n daily-news exec deploy/daily-news -- python -m app.ingest boe --dias 30 --sin-resumenes
```

## Configuración (variables de entorno)

| Variable | Por defecto | |
|---|---|---|
| `DB_PATH` | `data/daily-news.db` | |
| `BOE_SECCIONES` | `1,2A` | Códigos de sección del sumario |
| `BOE_DIAS_ATRAS` | `3` | Días revisados en cada ejecución |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | vacío | Si se definen, avisa de novedades |
| `TELEGRAM_NIVEL_MAX` | `2` | Solo avisa de niveles ≤ este |

## Resúmenes con IA

Hay dos formas de generarlos (variable `RESUMENES`):

- **`repo` (por defecto sin API key, sin coste extra):** una tarea programada de Claude Code
  (incluida en la suscripción) sigue [TAREA_RESUMENES.md](TAREA_RESUMENES.md) cada mañana:
  `app.preparar` descarga lo pendiente, Claude escribe los resúmenes, `app.validar` los comprueba
  y `scripts/rama_resumenes.sh` los publica en la rama `claude/resumenes`. La ingesta de la app
  los importa desde ahí (`app.importar`) y vuelve a validar las citas.
- **`api`:** la propia app llama a la API de Claude (de pago, requiere `ANTHROPIC_API_KEY`):

Con `RESUMENES=api`, cada ejecución de la ingesta:

1. Resume una a una las **normas** del BOE y los **resúmenes del Consejo de Ministros** a partir del texto oficial completo (XML del BOE / página de La Moncloa). Los nombramientos no se resumen: el título ya lo dice.
2. Genera el **resumen del día** con todas las publicaciones de ese día. Cada punto cita las publicaciones en las que se basa; los puntos sin una cita válida se descartan. Se regenera si llegan publicaciones nuevas ese día.

| Variable | Por defecto | |
|---|---|---|
| `RESUMENES` | `auto` | `repo`, `api`, `off`; `auto` = `api` si hay API key, si no `repo` |
| `RESUMEN_MODELO` | `claude-haiku-5-5` | Modelo para cada noticia |
| `RESUMEN_DIA_MODELO` | `claude-opus-5-5` | Modelo para el resumen del día |
| `RESUMEN_TIPOS` | `normas,consejo` | Tipos que se resumen uno a uno |
| `RESUMEN_DIAS` | `3` | Solo se resume lo de los últimos N días |
| `RESUMEN_MAX_POR_EJECUCION` | `50` | Tope de noticias resumidas por ejecución |

Generar los resúmenes a mano: `python -m app.resumen`.

## Añadir una fuente

Crear `app/sources/<fuente>.py` con `ingest(client) -> list[Item]` y registrarlo en `app/sources/__init__.py`.
