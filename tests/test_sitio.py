import json
from datetime import date

from app import almacen, config, sitio
from app.models import Item

HOY = date(2026, 11, 30)


def _items():
    return [
        Item("boe:N1", "boe", 1, HOY, "Real Decreto 1/2026, de 25 de noviembre, por el que se regula X.", "u1",
             seccion="I. Disposiciones generales", organismo="MINISTERIO DE HACIENDA", url_extra={"PDF": "p.pdf"}),
        Item("boe:C1", "boe", 1, HOY, "Orden de cese.", "u2", seccion="II. Autoridades y personal"),
        Item("moncloa:M1", "moncloa", 2, date(2026, 11, 24), "El Gobierno aprueba Y", "u3",
             seccion="Consejo de Ministros", organismo="Gobierno de España", resumen="Oficial"),
    ]


def test_almacen_no_duplica(tmp_path):
    assert almacen.guardar(tmp_path, _items()) == 3
    assert almacen.guardar(tmp_path, _items()) == 0
    assert [it.id for it in almacen.leer_dia(tmp_path, "2026-11-30")] == ["boe:C1", "boe:N1"]
    assert almacen.leer_dia(tmp_path, "2026-11-30")[1] == _items()[0]


def test_generar_sitio(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "hoy", lambda: HOY)
    datos_dir, res_dir, salida = tmp_path / "datos", tmp_path / "res", tmp_path / "_site"
    almacen.guardar(datos_dir, _items())
    res_dir.mkdir()
    (res_dir / "2026-11-30.json").write_text(json.dumps({
        "modelo": "claude-sonnet-5-5",
        "items": {"boe:N1": {"resumen": "Regula X.", "puntos": ["Dato"], "relevancia": "alta"}},
        "dia": {"titular": "Se regula X", "puntos": [
            {"texto": "Nueva norma", "fuentes": ["boe:N1"]},
            {"texto": "Inventado", "fuentes": ["boe:NO"]}]},
    }))

    datos = sitio.generar(datos_dir, res_dir, salida)

    for f in ("index.html", "noticias.json", "manifest.webmanifest", "sw.js", "static/app.js", "static/style.css"):
        assert (salida / f).exists(), f
    por_id = {it["id"]: it for it in datos["items"]}
    n1 = por_id["boe:N1"]
    assert n1["titular"] == "Se regula X." and n1["ref"] == "Real Decreto 1/2026 · con fecha 25 nov"
    assert n1["org"] == "Ministerio de Hacienda" and n1["tipo"] == "normas"
    assert n1["ia"] == {"resumen": "Regula X.", "puntos": ["Dato"], "relevancia": "alta"}
    assert por_id["boe:C1"]["ia"] is None and por_id["boe:C1"]["tipo"] == "nombramientos"
    assert por_id["moncloa:M1"]["org"] == "" and por_id["moncloa:M1"]["tipo"] == "consejo"
    assert datos["dias"]["2026-11-30"]["puntos"] == [
        {"texto": "Nueva norma", "fuentes": [{"url": "u1", "titulo": _items()[0].titulo, "fuente": "BOE"}]}]
    manifest = json.loads((salida / "manifest.webmanifest").read_text())
    assert manifest["start_url"] == "./" and manifest["name"] == "Noticias"
    assert 'href="/' not in (salida / "index.html").read_text()  # rutas relativas para Pages


def test_sitio_sin_resumenes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "hoy", lambda: HOY)
    almacen.guardar(tmp_path / "datos", _items())
    datos = sitio.generar(tmp_path / "datos", None, tmp_path / "_site")
    assert len(datos["items"]) == 3 and datos["dias"] == {}
