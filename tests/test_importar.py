import json
from datetime import date
from types import SimpleNamespace

import pytest

from app import config, db, importar
from app.formato import validar
from app.models import Item

HOY = date(2026, 11, 30)


def _archivo(**cambios):
    datos = {
        "items": {"boe:N1": {"resumen": "Regula X.", "puntos": ["Entra en vigor mañana"], "relevancia": "alta"}},
        "dia": {"titular": "Se regula X", "puntos": [{"texto": "Nueva norma sobre X.", "fuentes": ["boe:N1"]}]},
    }
    datos.update(cambios)
    return datos


def test_validar_ok_y_avisa_de_faltantes():
    errores, avisos = validar(_archivo(), {"boe:N1", "moncloa:M1"}, {"boe:N1", "moncloa:M1"})
    assert errores == []
    assert avisos == ["sin resumen individual: moncloa:M1"]


@pytest.mark.parametrize("cambio, error", [
    ({"items": {"boe:OTRO": {"resumen": "a", "puntos": [], "relevancia": "alta"}}}, "no está entre las publicaciones"),
    ({"items": {"boe:N1": {"resumen": "a", "puntos": [], "relevancia": "enorme"}}}, "relevancia"),
    ({"items": {"boe:N1": {"resumen": "palabra " * 70, "puntos": [], "relevancia": "baja"}}}, "palabras"),
    ({"dia": {"titular": "T", "puntos": [{"texto": "x", "fuentes": ["boe:INVENTADO"]}]}}, "no es un id"),
    ({"dia": {"titular": "T", "puntos": [{"texto": "x", "fuentes": []}]}}, "al menos una"),
    ({"dia": None}, 'falta "dia"'),
])
def test_validar_errores(cambio, error):
    errores, _ = validar(_archivo(**cambio), {"boe:N1"}, {"boe:N1"})
    assert any(error in e for e in errores), errores


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "hoy", lambda: HOY)
    db.init()
    with db.connect() as conn:
        db.guardar(conn, [Item("boe:N1", "boe", 1, HOY, "Real Decreto X.", "u1", seccion="I. Disposiciones generales"),
                          Item("boe:C1", "boe", 1, HOY, "Cese.", "u2", seccion="II. Autoridades")])


class FakeHttp:
    def __init__(self, archivos):
        self.archivos = archivos

    def get(self, url):
        for fecha, datos in self.archivos.items():
            if fecha in url:
                return SimpleNamespace(status_code=200, is_error=False, json=lambda d=datos: d)
        return SimpleNamespace(status_code=404, is_error=True)


def test_importar_guarda_resumenes(base):
    importar.procesar(FakeHttp({"2026-11-30": _archivo(modelo="claude-sonnet-5-5")}))
    with db.connect() as conn:
        n1 = conn.execute("SELECT * FROM items WHERE id = 'boe:N1'").fetchone()
        dia = conn.execute("SELECT * FROM resumenes_dia").fetchone()
    assert n1["ia_resumen"] == "Regula X." and n1["ia_relevancia"] == "alta"
    assert json.loads(n1["ia_puntos"]) == ["Entra en vigor mañana"]
    assert dia["titular"] == "Se regula X" and dia["modelo"] == "claude-sonnet-5-5"


def test_importar_descarta_citas_que_no_estan_en_la_base(base):
    archivo = _archivo(dia={"titular": "T", "puntos": [
        {"texto": "Bueno", "fuentes": ["boe:N1"]},
        {"texto": "Cita algo que la app no tiene", "fuentes": ["boe:NO-EXISTE"]},
    ]})
    importar.procesar(FakeHttp({"2026-11-30": archivo}))
    with db.connect() as conn:
        dia = conn.execute("SELECT * FROM resumenes_dia").fetchone()
    assert json.loads(dia["puntos"]) == [{"texto": "Bueno", "fuentes": ["boe:N1"]}]


def test_importar_sin_archivo_no_falla(base):
    importar.procesar(FakeHttp({}))
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM resumenes_dia").fetchone()[0] == 0
