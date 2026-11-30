# Tarea diaria: resúmenes de daily-news

Instrucciones para la tarea programada de Claude Code que escribe los resúmenes. La app
(`daily-news`) los importa desde la rama `claude/resumenes` y los muestra en la web.

**Qué tienes que hacer:** resumir las publicaciones oficiales recientes (BOE y Consejo de
Ministros) que aún no tienen resumen y publicar los resúmenes en la rama `claude/resumenes`.
No modifiques nada más del repositorio: ni el código, ni la rama `main`, ni abras pull requests.

## 1. Preparar

Desde la raíz del repo (usa siempre `.venv/bin/python`: el Python del sistema no puede instalar las dependencias):

```sh
python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
bash scripts/rama_resumenes.sh preparar
.venv/bin/python -m app.preparar --resumenes ../rama-resumenes/resumenes --salida trabajo
```

El último comando imprime una fecha por línea (`AAAA-MM-DD`) con los días pendientes, o
`NADA_PENDIENTE`. Si imprime `NADA_PENDIENTE`, termina: no hay nada que hacer.

Si algún comando falla por red (no se puede acceder a `www.boe.es`, `www.lamoncloa.gob.es` o
PyPI), para y explica el error en tu respuesta final. No inventes contenido.

## 2. Resumir cada día pendiente

Para cada fecha pendiente, lee `trabajo/<fecha>/items.json`. Es una lista de publicaciones con:

- `id`, `tipo` (`normas`, `nombramientos` o `consejo`), `titulo`, `organismo`, `url`
- `resumen_oficial`: resumen de La Moncloa (solo Consejo de Ministros) o `null`
- `resumir`: `true` si la publicación necesita resumen individual
- `resumen_existente`: resumen individual de una ejecución anterior, o `null`
- `texto`: ruta al texto oficial completo (`trabajo/<fecha>/textos/NNN.txt`), o `null`

Escribe `../rama-resumenes/resumenes/<fecha>.json` con este formato:

```json
{
  "modelo": "<id del modelo con el que trabajas, p. ej. claude-sonnet-5-5>",
  "items": {
    "<id>": {"resumen": "...", "puntos": ["...", "..."], "relevancia": "alta"}
  },
  "dia": {
    "titular": "...",
    "puntos": [{"texto": "...", "fuentes": ["<id>", "<id>"]}]
  }
}
```

### Resumen individual (`items`)

Una entrada por cada publicación con `resumir: true`:

- Si tiene `resumen_existente`, cópialo tal cual.
- Si no, lee su `texto` completo (por partes si es largo) y escribe:
  - `resumen`: una o dos frases (máximo 45 palabras) que digan qué cambia y a quién afecta.
  - `puntos`: de 0 a 4 datos concretos y útiles (cifras, plazos, entrada en vigor, a quién afecta). Lista vacía si es un trámite sin más detalle.
  - `relevancia`: `alta` si afecta a muchas personas o cambia reglas importantes (impuestos, derechos, prestaciones, leyes); `media` si tiene efecto real pero acotado a un sector; `baja` si es un trámite administrativo u organizativo.
- Si `texto` es `null`, resume a partir del título y, si existe, del `resumen_oficial`, sin añadir nada que no esté ahí.

### Resumen del día (`dia`)

Con todas las publicaciones del día (también los nombramientos):

- `titular`: una frase de máximo 15 palabras con lo más importante del día.
- `puntos`: de 2 a 6 puntos, cada uno con `texto` (una o dos frases) y `fuentes` (ids exactos de `items.json` en los que se basa).
- Prioriza lo que afecta a más gente. Agrupa los nombramientos y ceses en un solo punto, salvo que alguno sea un cargo de primer nivel (ministros, secretarios de Estado, embajadores, altos tribunales).

### Reglas de fiabilidad (obligatorias)

- Usa **solo** la información de `items.json` y de los textos oficiales. Nada de conocimiento externo, antecedentes ni valoraciones propias.
- Si algo no aparece en el texto (fechas, cifras, a quién afecta), no lo supongas.
- Tono neutral. Las valoraciones o declaraciones de políticos que aparezcan en los textos de La Moncloa se atribuyen ("según el Gobierno…"), no se presentan como hechos.
- Español claro, sin jerga jurídica innecesaria.
- Si un texto dice `[TEXTO RECORTADO…]`, resume solo lo que aparece.

### Validar

Después de escribir cada archivo:

```sh
.venv/bin/python -m app.validar ../rama-resumenes/resumenes/<fecha>.json trabajo/<fecha>/items.json
```

Si hay líneas `ERROR`, corrige el archivo y vuelve a validar hasta que diga `OK`. Las líneas
`AVISO: sin resumen individual` indican publicaciones con `resumir: true` que te faltan: añádelas.

## 3. Publicar

Cuando todos los días pendientes validen:

```sh
bash scripts/rama_resumenes.sh publicar
```

## Respuesta final

Una línea por día procesado: fecha, número de publicaciones resumidas y titular del día. Si algo
falló, di qué y en qué paso.
