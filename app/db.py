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
"""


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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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


# Tipo de cambio visible en la web -> condición SQL
TIPOS_SQL = {
    "normas": "fuente = 'boe' AND seccion LIKE 'I.%'",
    "nombramientos": "fuente = 'boe' AND seccion LIKE 'II.%'",
    "consejo": "fuente = 'moncloa'",
}


def tipo_de(fuente: str, seccion: str) -> str:
    if fuente == "moncloa":
        return "consejo"
    if fuente == "boe":
        return "nombramientos" if seccion.startswith("II.") else "normas"
    return fuente


def buscar(
    conn,
    *,
    tipo: str = "",
    nivel_max: int = 5,
    q: str = "",
    desde: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM items WHERE nivel <= ?"
    args: list = [nivel_max]
    if tipo in TIPOS_SQL:
        sql += f" AND {TIPOS_SQL[tipo]}"
    if q:
        sql += " AND (titulo LIKE ? OR organismo LIKE ? OR resumen LIKE ?)"
        args += [f"%{q}%"] * 3
    if desde:
        sql += " AND fecha >= ?"
        args.append(desde.isoformat())
    sql += " ORDER BY fecha DESC, nivel ASC, id ASC LIMIT ? OFFSET ?"
    args += [limit, offset]
    return conn.execute(sql, args).fetchall()


def ultimas_ejecuciones(conn) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT e.* FROM ejecuciones e
           JOIN (SELECT fuente, MAX(id) AS id FROM ejecuciones GROUP BY fuente) u ON u.id = e.id
           ORDER BY e.fuente"""
    ).fetchall()
