# daily-news

Web personal con los cambios políticos en España, solo de fuentes oficiales, resumidos con IA.
Es una web estática en GitHub Pages: sin servidor y sin coste.

| Fuente | Qué recoge | Nivel |
|---|---|---|
| BOE (API de datos abiertos) | Secciones 1 (disposiciones generales) y 2A (nombramientos) | ✓ En vigor |
| La Moncloa (RSS de resúmenes del Consejo de Ministros) | Lo aprobado cada semana, con enlace a la referencia oficial | Aprobado |

**Cortes Generales (desactivado):** el Congreso y el Senado rechazan (403) las descargas
automatizadas desde GitHub Actions. El código del Senado está listo en `app/sources/senado.py`
(pocas peticiones al día, ver su docstring) y se activa con `SENADO_ACTIVO=true` si algún día
hay una forma permitida de acceder. Para mostrarlo en la web, volver a añadir el chip «Cortes»
(`value="parlamento"`) en `app/templates/index.html`.

## Cómo funciona

```
08:00 Madrid  Tarea programada de Claude Code (incluida en la suscripción)
                └─ sigue TAREA_RESUMENES.md: prepara lo pendiente, lo resume, valida y
                   publica resumenes/<fecha>.json en la rama claude/resumenes
      ↓ el push a claude/resumenes lanza su workflow «Publicar web», que lanza «Pages» en main
      GitHub Action "Pages" (.github/workflows/pages.yml)
                ├─ app.recoger: descarga BOE y Moncloa → datos/<fecha>.json en la rama datos
                ├─ app.sitio: junta datos y resúmenes (validando las citas) → _site
                └─ publica _site en GitHub Pages
08:17 y 10:17 UTC  Respaldo por cron (el cron de GitHub no es fiable: a veces no se lanza)
```

| Rama | Contenido | La escribe |
|---|---|---|
| `main` | Código | Tú |
| `datos` | Historial: un JSON por día con las publicaciones | La Action |
| `claude/resumenes` | Un JSON por día con los resúmenes, y el workflow «Publicar web» | La tarea de Claude Code |

Si la tarea de Claude falla un día, la web se publica igual, sin resúmenes, y la tarea recupera
los días pendientes (últimos 3) en la siguiente ejecución.

## Fiabilidad de los resúmenes

- El agente solo usa el texto oficial descargado (XML del BOE, página de La Moncloa).
- `app.validar` rechaza el archivo si cita publicaciones que no existen o no cumple el formato.
- Al generar la web se vuelve a validar: las citas desconocidas se quitan y los puntos sin
  ninguna fuente real se descartan.
- En la web todo lo generado por IA va marcado como tal y enlaza a la fuente.

## Desarrollo

```sh
make venv
make test
make recoger     # descarga a ../rama-datos/datos
make servir      # genera _site y lo sirve en http://localhost:8000
```

Cargar historial en producción: Actions → Pages → Run workflow → `dias: 30`.

## Estructura

```
app/
  sources/       un módulo por fuente → list[Item]
  recoger.py     Action: descarga y guarda el historial
  almacen.py     historial en JSON por día
  sitio.py       genera la web estática
  preparar.py    tarea de Claude: prepara lo pendiente y los textos oficiales
  validar.py     tarea de Claude: valida un archivo de resúmenes
  formato.py     formato y validación de los resúmenes
  templates/     index.html
  static/        app.js (filtros, búsqueda, orden), estilos, service worker, iconos
```
