import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.sources import senado

FIX = Path(__file__).parent / "fixtures"
DETALLE = (FIX / "senado_detalle.xml").read_bytes()  # 621/000010, último trámite 10/01/2025
LISTA = (FIX / "senado_lista.xml").read_bytes()      # 3 iniciativas
HOY = date(2026, 11, 30)


def test_parsear_detalle():
    det = senado.parsear_detalle(DETALLE)
    assert det["tipo"] == "Proyecto de Ley" and det["organo"] == "Comisión de Hacienda"
    assert det["ultimo"]["fecha"] == date(2025, 1, 10) and det["ultimo"]["camara"] == "Congreso"
    assert det["ultimo"]["descripcion"] == "Aprobación definitiva por el Congreso"


def test_detalle_null_del_senado():
    assert senado.parsear_detalle(b"null") is None


def test_parsear_lista_incluye_votaciones_y_huella():
    lista = senado.parsear_lista(LISTA)
    assert len(lista) == 3
    con_votos = [i for i in lista if i["votaciones"]]
    assert con_votos and all(len(i["huella"]) == 10 for i in lista)


def test_a_item_con_y_sin_detalle():
    ini = senado.parsear_lista(LISTA)[0]
    con = senado.a_item(ini, senado.parsear_detalle(DETALLE), "x", HOY)
    assert con.fuente == "senado" and con.nivel == 3 and con.fecha == HOY
    assert not con.titulo.endswith(")")  # sin el "(621/000010)" final
    assert "Último trámite: Aprobación definitiva por el Congreso (Congreso, 10/01/2025)." in con.resumen
    sin = senado.a_item(ini, None, "Nueva iniciativa en las Cortes.", HOY)
    assert sin.resumen == "Nueva iniciativa en las Cortes." and sin.seccion == "Iniciativa legislativa"


class FakeClient:
    def __init__(self, lista=LISTA, detalle=DETALLE, legis=15):
        self.lista, self.detalle, self.legis, self.pedidas = lista, detalle, legis, []

    def get(self, url):
        self.pedidas.append(url)
        if "catalogodatos" in url:
            contenido = f'<option value="{self.legis}"></option><option value="14"></option>'.encode()
        elif "tipoFich=9" in url:
            contenido = self.lista
        else:
            contenido = self.detalle
        return SimpleNamespace(content=contenido, text=contenido.decode(), raise_for_status=lambda: None)

    def detalles(self):
        return [u for u in self.pedidas if "tipoFich=3" in u]


@pytest.fixture(autouse=True)
def sin_pausa(monkeypatch):
    monkeypatch.setattr(senado, "PAUSA", 0)


def test_primera_vez_solo_foto_sin_detalles(tmp_path):
    cliente = FakeClient()
    assert senado.ingest(cliente, tmp_path / "s.json", hoy=HOY) == []
    assert cliente.detalles() == []
    assert len(json.loads((tmp_path / "s.json").read_text())["15"]) == 3


def test_sin_cambios_no_hay_peticiones_de_detalle(tmp_path):
    senado.ingest(FakeClient(), tmp_path / "s.json", hoy=HOY)
    cliente = FakeClient()
    assert senado.ingest(cliente, tmp_path / "s.json", hoy=HOY) == []
    assert cliente.detalles() == [] and len(cliente.pedidas) == 2  # catálogo + lista


def test_votacion_nueva_genera_entrada(tmp_path):
    sin_votos = LISTA
    for titulo in {v for i in senado.parsear_lista(LISTA) for v in i["votaciones"]}:
        sin_votos = sin_votos.replace(titulo.encode(), b"Votacion previa")
    senado.ingest(FakeClient(lista=sin_votos), tmp_path / "s.json", hoy=HOY)
    items = senado.ingest(FakeClient(detalle=b"null"), tmp_path / "s.json", hoy=HOY)
    assert items and all(it.resumen.startswith("Nueva votación en el Senado") for it in items)


def test_nueva_legislatura_todo_es_novedad_con_tope_de_detalles(tmp_path, monkeypatch):
    monkeypatch.setattr(senado, "MAX_DETALLES", 1)
    senado.ingest(FakeClient(legis=15), tmp_path / "s.json", hoy=HOY)
    cliente = FakeClient(legis=16)
    items = senado.ingest(cliente, tmp_path / "s.json", hoy=HOY)
    assert len(items) == 3 and len(cliente.detalles()) == 1
    assert sum("Último trámite" in it.resumen for it in items) == 1
    assert sum(it.resumen == "Nueva iniciativa en las Cortes." for it in items) == 2
