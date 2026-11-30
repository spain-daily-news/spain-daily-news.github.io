import json
from datetime import date
from types import SimpleNamespace

import pytest

from app import config, db, resumen
from app.models import Item


def test_validar_resumen_dia_descarta_citas_inventadas():
    datos = {
        "titular": " Sube el SMI ",
        "puntos": [
            {"texto": "Punto con fuente buena y otra inventada", "fuentes": ["boe:A", "boe:INVENTADA", "boe:A"]},
            {"texto": "Punto sin ninguna fuente real", "fuentes": ["boe:X"]},
            {"texto": "Punto sin fuentes", "fuentes": []},
        ],
    }
    r = resumen.validar_resumen_dia(datos, {"boe:A", "boe:B"})
    assert r["titular"] == "Sube el SMI"
    assert r["puntos"] == [{"texto": "Punto con fuente buena y otra inventada", "fuentes": ["boe:A"]}]


class FakeClaude:
    """Imita client.beta.messages.create devolviendo JSON según el esquema pedido."""

    def __init__(self, *_, **__):
        self.llamadas = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.llamadas.append(kw)
        props = kw["output_config"]["format"]["schema"]["properties"]
        if "relevancia" in props:
            datos = {"resumen": "Cambia X.", "puntos": ["Dato 1", " "], "relevancia": "alta"}
        else:
            ids = [l.split("id: ")[1].split(" |")[0] for l in kw["messages"][0]["content"].splitlines() if "id: " in l]
            datos = {"titular": "Titular", "puntos": [{"texto": "Algo", "fuentes": ids[:1]},
                                                      {"texto": "Inventado", "fuentes": ["boe:NO"]}]}
        return SimpleNamespace(stop_reason="end_turn", stop_details=None, model=kw["model"],
                               content=[SimpleNamespace(type="text", text=json.dumps(datos))])


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "RESUMENES", "on")
    monkeypatch.setattr(config, "hoy", lambda: date(2026, 11, 30))
    fake = FakeClaude()
    monkeypatch.setattr(resumen.anthropic, "Anthropic", lambda **_: fake)
    monkeypatch.setattr(resumen.textos, "obtener", lambda http, item: "Texto oficial completo")
    db.init()
    hoy = date(2026, 11, 30)
    with db.connect() as conn:
        db.guardar(conn, [
            Item("boe:N1", "boe", 1, hoy, "Real Decreto 1/2026, de 1 de noviembre, por el que se regula X.", "u1",
                 seccion="I. Disposiciones generales"),
            Item("boe:C1", "boe", 1, hoy, "Orden de cese.", "u2", seccion="II. Autoridades y personal. - A."),
            Item("moncloa:M1", "moncloa", 2, hoy, "El Gobierno aprueba Y", "u3", seccion="Consejo de Ministros"),
        ])
    return fake


def test_procesar_resume_normas_y_consejo_y_el_dia(entorno):
    resumen.procesar(http=None)
    with db.connect() as conn:
        filas = {r["id"]: r for r in conn.execute("SELECT * FROM items")}
        dia = conn.execute("SELECT * FROM resumenes_dia").fetchone()
    # Los nombramientos no se resumen uno a uno
    assert filas["boe:C1"]["ia_resumen"] == ""
    assert filas["boe:N1"]["ia_resumen"] == "Cambia X."
    assert json.loads(filas["boe:N1"]["ia_puntos"]) == ["Dato 1"]
    assert filas["moncloa:M1"]["ia_relevancia"] == "alta"
    # Resumen del día con solo la cita válida
    assert dia["n_items"] == 3
    assert json.loads(dia["puntos"]) == [{"texto": "Algo", "fuentes": ["moncloa:M1"]}]
    # Noticias con Haiku (sin fallback de servidor); resumen del día con Opus (con fallback)
    item_call = next(c for c in entorno.llamadas if "relevancia" in c["output_config"]["format"]["schema"]["properties"])
    dia_call = next(c for c in entorno.llamadas if "titular" in c["output_config"]["format"]["schema"]["properties"])
    assert item_call["model"] == "claude-haiku-5-5" and "fallbacks" not in item_call
    assert dia_call["model"] == "claude-opus-5-5"
    assert dia_call["fallbacks"] == "default"
    assert dia_call["betas"] == ["server-side-fallback-2026-07-01"]


def test_procesar_no_repite_trabajo(entorno):
    resumen.procesar(http=None)
    n = len(entorno.llamadas)
    resumen.procesar(http=None)
    assert len(entorno.llamadas) == n  # nada nuevo -> ninguna llamada


def test_sin_credenciales_no_hace_nada(monkeypatch):
    monkeypatch.setattr(config, "RESUMENES", "auto")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert config.resumenes_activos() is False
    assert config.modo_resumenes() == "repo"  # sin API key, se importan del repo
