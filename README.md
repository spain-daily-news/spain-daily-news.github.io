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

## Configuración (variables de entorno)

| Variable | Por defecto | |
|---|---|---|
| `DB_PATH` | `data/daily-news.db` | |
| `BOE_SECCIONES` | `1,2A` | Códigos de sección del sumario |
| `BOE_DIAS_ATRAS` | `3` | Días revisados en cada ejecución |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | vacío | Si se definen, avisa de novedades |
| `TELEGRAM_NIVEL_MAX` | `2` | Solo avisa de niveles ≤ este |

## Añadir una fuente

Crear `app/sources/<fuente>.py` con `ingest(client) -> list[Item]` y registrarlo en `app/sources/__init__.py`.
