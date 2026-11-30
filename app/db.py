import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone

from . import config
from .models import Item

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id          TEXT PRIMARY KEY,
    fuente      TEXT NOT NULL,
    nivel       INTEGER NOT NULL,
    fecha       TEXT NOT NULL,
    titulo      TEXT NOT NULL,
    url         TEXT NOT NULL,
    seccion     TEXT NOT NULL DEFAULT '',
    organismo   TEXT NOT NULL DEFAULT '',
    resumen     TEXT NOT NULL DEFAULT '',
    url_extra   TEXT NOT NULL DEFAULT '{}',
    creado      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_fecha ON items (fecha DESC);

CREATE TABLE IF NOT EXISTS ejecuciones (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    fuente   TEXT NOT NULL,
    inicio   TEXT NOT NULL,
    ok       INTEGER NOT NULL,
    nuevos   INTEGER NOT NULL,
    error    TEXT NOT NULL DEFAULT ''
);

-- Resumen generado por IA de cada día
CREATE TABLE IF NOT EXISTS resumenes_dia (
    fecha    TEXT PRIMARY KEY,
    titular  TEXT NOT NULL,
    puntos   TEXT NOT NULL,          -- JSON: [{"texto": ..., "fuentes": [item_id, ...]}]
    n_items  INTEGER NOT NULL,       -- items del día cuando se generó (para regenerar si llegan más)
    modelo   TEXT NOT NULL,
    creado   TEXT NOT NULL
);
"""

# Columnas añadidas después de la primera versión: (nombre, definición)
MIGRACIONES_ITEMS = [
    ("ia_resumen", "TEXT NOT NULL DEFAULT ''"),
    ("ia_puntos", "TEXT NOT NULL DEFAULT '[]'"),
    ("ia_relevancia", "TEXT NOT NULL DEFAULT ''"),
    ("ia_modelo", "TEXT NOT NULL DEFAULT ''"),
    ("ia_intentos", "INTEGER NOT NULL DEFAULT 0"),
]

# Tipo de cambio visible en la web -> condición SQL
TIPOS_SQL = {
    "normas": "fuente = 'boe' AND seccion LIKE 'I.%'",
    "nombramientos": "fuente = 'boe' AND seccion LIKE 'II.%'",
    "consejo": "fuente = 'moncloa'",
}
# Dentro de un mismo día: Consejo de Ministros, normas y por último nombramientos
_ORDEN_TIPO = "CASE WHEN fuente = 'moncloa' THEN 0 WHEN seccion LIKE 'II.%' THEN 2 ELSE 1 END"
ORDENES = {
    "recientes": f"fecha DESC, {_ORDEN_TIPO}, id",
    "antiguas": f"fecha ASC, {_ORDEN_TIPO}, id",
}


@contextmanager
def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    # WAL permite que la web lea mientras el CronJob escribe
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        existentes = {r["name"] for r in conn.execute("PRAGMA table_info(items)")}
        for nombre, definicion in MIGRACIONES_ITEMS:
            if nombre not in existentes:
                conn.execute(f"ALTER TABLE items ADD COLUMN {nombre} {definicion}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def tipo_de(fuente: str, seccion: str) -> str:
    if fuente == "moncloa":
        return "consejo"
    if fuente == "boe":
        return "nombramientos" if seccion.startswith("II.") else "normas"
    return fuente


def guardar(conn: sqlite3.Connection, items: list[Item]) -> list[Item]:
    """Inserta los items nuevos y devuelve solo los que no existían."""
    nuevos = []
    for it in items:
        cur = conn.execute(
            """INSERT OR IGNORE INTO items
               (id, fuente, nivel, fecha, titulo, url, seccion, organismo, resumen, url_extra, creado)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                it.id, it.fuente, it.nivel, it.fecha.isoformat(), it.titulo, it.url,
                it.seccion, it.organismo, it.resumen,
                json.dumps(it.url_extra, ensure_ascii=False), _now(),
            ),
        )
        if cur.rowcount:
            nuevos.append(it)
    return nuevos


def registrar_ejecucion(conn, fuente: str, inicio: str, ok: bool, nuevos: int, error: str = "") -> None:
    conn.execute(
        "INSERT INTO ejecuciones (fuente, inicio, ok, nuevos, error) VALUES (?, ?, ?, ?, ?)",
        (fuente, inicio, int(ok), nuevos, error[:2000]),
    )


def buscar(
    conn,
    *,
    tipo: str = "",
    nivel_max: int = 5,
    q: str = "",
    desde: date | None = None,
    orden: str = "recientes",
    limit: int = 50,
    offset: int = 0,
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM items WHERE nivel <= ?"
    args: list = [nivel_max]
    if tipo in TIPOS_SQL:
        sql += f" AND {TIPOS_SQL[tipo]}"
    if q:
        sql += " AND (titulo LIKE ? OR organismo LIKE ? OR resumen LIKE ? OR ia_resumen LIKE ?)"
        args += [f"%{q}%"] * 4
    if desde:
        sql += " AND fecha >= ?"
        args.append(desde.isoformat())
    sql += f" ORDER BY {ORDENES.get(orden, ORDENES['recientes'])} LIMIT ? OFFSET ?"
    args += [limit, offset]
    return conn.execute(sql, args).fetchall()


def ultimas_ejecuciones(conn) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT e.* FROM ejecuciones e
           JOIN (SELECT fuente, MAX(id) AS id FROM ejecuciones GROUP BY fuente) u ON u.id = e.id
           ORDER BY e.fuente"""
    ).fetchall()


# ---------- resúmenes IA ----------

def pendientes_de_resumir(conn, desde: date, condicion_tipos: str, max_intentos: int, limit: int):
    return conn.execute(
        f"""SELECT * FROM items
            WHERE ia_resumen = '' AND ia_intentos < ? AND fecha >= ? AND ({condicion_tipos})
            ORDER BY fecha DESC, id LIMIT ?""",
        (max_intentos, desde.isoformat(), limit),
    ).fetchall()


def guardar_resumen_item(conn, item_id: str, resumen: str, puntos: list[str], relevancia: str, modelo: str) -> None:
    conn.execute(
        """UPDATE items SET ia_resumen = ?, ia_puntos = ?, ia_relevancia = ?, ia_modelo = ?,
           ia_intentos = ia_intentos + 1 WHERE id = ?""",
        (resumen, json.dumps(puntos, ensure_ascii=False), relevancia, modelo, item_id),
    )


def fallo_resumen_item(conn, item_id: str) -> None:
    conn.execute("UPDATE items SET ia_intentos = ia_intentos + 1 WHERE id = ?", (item_id,))


def items_del_dia(conn, fecha: str) -> list[sqlite3.Row]:
    return conn.execute(f"SELECT * FROM items WHERE fecha = ? ORDER BY {ORDENES['recientes']}", (fecha,)).fetchall()


def dias_con_items(conn, desde: date) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT i.fecha, COUNT(*) AS n, r.n_items AS n_resumen
           FROM items i LEFT JOIN resumenes_dia r ON r.fecha = i.fecha
           WHERE i.fecha >= ? GROUP BY i.fecha ORDER BY i.fecha DESC""",
        (desde.isoformat(),),
    ).fetchall()


def guardar_resumen_dia(conn, fecha: str, titular: str, puntos: list[dict], n_items: int, modelo: str) -> None:
    conn.execute(
        """INSERT INTO resumenes_dia (fecha, titular, puntos, n_items, modelo, creado)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(fecha) DO UPDATE SET titular = excluded.titular, puntos = excluded.puntos,
             n_items = excluded.n_items, modelo = excluded.modelo, creado = excluded.creado""",
        (fecha, titular, json.dumps(puntos, ensure_ascii=False), n_items, modelo, _now()),
    )


def resumenes_dias(conn, fechas: list[str]) -> dict[str, sqlite3.Row]:
    if not fechas:
        return {}
    marcas = ",".join("?" * len(fechas))
    rows = conn.execute(f"SELECT * FROM resumenes_dia WHERE fecha IN ({marcas})", fechas).fetchall()
    return {r["fecha"]: r for r in rows}
