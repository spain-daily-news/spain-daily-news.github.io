from . import boe, moncloa

# nombre -> función ingest(client) que devuelve list[Item]
FUENTES = {
    "boe": boe.ingest,
    "moncloa": moncloa.ingest,
}
